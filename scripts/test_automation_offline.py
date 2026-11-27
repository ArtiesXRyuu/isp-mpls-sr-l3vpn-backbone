#!/usr/bin/env python3
"""Verify inventory validation, generation, publication, and mocked lab lifecycle."""

from copy import deepcopy
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from jinja2 import UndefinedError
import yaml

from automation.collect_state import collect_node
from automation.generate_configs import Generator, publish_generated, publish_tree, template_env
from automation.healthcheck import check_node, expected_node, inspect_deployment
from automation.inventory_model import read_inventory
from automation.manifest import (BUILD_MANIFEST, DEPLOYMENT_MANIFEST, TOPOLOGY, add_file, safe_path,
                                 tree_files, verify_build, verify_deployment)
from automation.render_topology import parse_topology
from automation.report import check_generated, check_references, sync_references
import lab
from validate_isis import PROFILES, apply_profile
from validate_topology import ROOT, read_design


class IsolatedInputs(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="automation-synthetic-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for directory in ("inventory", "templates", "configs"):
            shutil.copytree(ROOT / directory, self.root / directory, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("topology.clab.yml", "requirements.txt"):
            shutil.copyfile(ROOT / name, self.root / name)

    def edit(self, inventory, change):
        path = self.root / "inventory" / f"{inventory}.yml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


class InventoryTests(IsolatedInputs):
    def test_valid_inventory_and_expected_overlap(self):
        model = read_inventory(self.root)
        self.assertEqual((len(model.sources), len(model.devices), len(model.links)), (8, 14, 14))
        self.assertEqual(tuple(model.profiles), PROFILES)
        self.assertEqual(model.sites["PE1", "tenant-a"].lan, model.sites["PE1", "tenant-b"].lan)
        self.assertEqual(model.sites["PE1", "tenant-a"].ce_ip, model.sites["PE1", "tenant-b"].ce_ip)
        self.assertEqual(len(model.scenarios), 12)

    def test_duplicate_yaml_keys(self):
        path = self.root / "inventory/devices.yml"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\nprovider_asn: 65000\n")
        with self.assertRaisesRegex(ValueError, "Duplicate YAML key"):
            read_inventory(self.root)

    def test_malformed_and_unsafe_yaml(self):
        path = self.root / "inventory/devices.yml"
        for invalid in ("x: [", "x: !!python/object:os.Impossible {}", "x: {1: value}"):
            with self.subTest(invalid=invalid):
                path.write_text(invalid, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "inventory/devices.yml"):
                    read_inventory(self.root)

    def test_unknown_and_missing_fields(self):
        self.edit("devices", lambda doc: doc["devices"]["PE1"].update(extra="anything"))
        with self.assertRaisesRegex(ValueError, "unknown fields.*extra"):
            read_inventory(self.root)
        self.edit("devices", lambda doc: doc["devices"]["PE1"].pop("isis_net"))
        with self.assertRaisesRegex(ValueError, "missing fields.*isis_net"):
            read_inventory(self.root)

    def test_bad_field_type_including_boolean_metric(self):
        self.edit("links", lambda doc: doc["links"][0].update(isis_metric=True))
        with self.assertRaisesRegex(ValueError, "isis_metric.*int"):
            read_inventory(self.root)

    def test_unknown_device_and_invalid_interface(self):
        self.edit("links", lambda doc: doc["links"][0]["endpoints"][0].update(device="UNKNOWN"))
        with self.assertRaisesRegex(ValueError, "device/interface mapping"):
            read_inventory(self.root)
        self.edit("links", lambda doc: doc["links"][0]["endpoints"][0].update(device="PE1", interface="eth0"))
        with self.assertRaisesRegex(ValueError, "data interface"):
            read_inventory(self.root)

    def test_runtime_name_path_traversal(self):
        self.edit("devices", lambda doc: doc["devices"]["PE1"].update(runtime_name="../other"))
        with self.assertRaisesRegex(ValueError, "invalid runtime name"):
            read_inventory(self.root)

    def test_invalid_ip_and_subnet_membership(self):
        self.edit("links", lambda doc: doc["links"][0]["endpoints"][0].update(ipv4="10.999.0.0/31"))
        with self.assertRaises(ValueError):
            read_inventory(self.root)
        self.edit("links", lambda doc: doc["links"][0]["endpoints"][0].update(ipv4="10.0.1.0/31"))
        with self.assertRaisesRegex(ValueError, "endpoint addressing"):
            read_inventory(self.root)

    def test_unauthorized_provider_context_overlap(self):
        def overlap(doc):
            primary, other = doc["links"][:2]
            other["subnet_ipv4"] = primary["subnet_ipv4"]
            for actual, original in zip(other["endpoints"], primary["endpoints"]):
                actual["ipv4"] = original["ipv4"]
        self.edit("links", overlap)
        with self.assertRaisesRegex(ValueError, "conflicting subnet in provider"):
            read_inventory(self.root)

    def test_routing_context_and_vrf_collision(self):
        self.edit("addressing", lambda doc: doc["tenant_vrfs"].update({"tenant-b": 1001}))
        with self.assertRaisesRegex(ValueError, "Duplicate VRF table"):
            read_inventory(self.root)

    def test_duplicate_rd_and_rt(self):
        self.edit("vpn-services", lambda doc: doc["tenants"]["tenant-b"]["route_distinguishers"].update(PE1="65000:101"))
        with self.assertRaisesRegex(ValueError, "Duplicate VPN RD"):
            read_inventory(self.root)
        self.edit("vpn-services", lambda doc: doc["tenants"]["tenant-b"]["route_distinguishers"].update(PE1="65000:102"))
        self.edit("vpn-services", lambda doc: doc["tenants"]["tenant-b"].update(route_target="65000:100"))
        with self.assertRaisesRegex(ValueError, "Duplicate VPN RD or tenant RT"):
            read_inventory(self.root)

    def test_duplicate_sid_and_label_collision(self):
        self.edit("devices", lambda doc: doc["devices"]["PE1"].update(sr_prefix_sid_index=2))
        with self.assertRaisesRegex(ValueError, "unique Prefix-SID"):
            read_inventory(self.root)
        self.edit("devices", lambda doc: doc["devices"]["PE1"].update(sr_prefix_sid_index=1))
        self.edit("segment-routing", lambda doc: doc["srlb"].update(upper=16000))
        with self.assertRaisesRegex(ValueError, "must be disjoint"):
            read_inventory(self.root)

    def test_unknown_profile_and_unexpected_daemon(self):
        self.edit("profiles", lambda doc: doc["profiles"].update(other={}))
        with self.assertRaisesRegex(ValueError, "unknown lab profiles"):
            read_inventory(self.root)
        self.edit("profiles", lambda doc: doc["profiles"].pop("other"))
        self.edit("profiles", lambda doc: doc["variants"]["sr-pe"]["daemons"].append("ldpd"))
        with self.assertRaisesRegex(ValueError, "incompatible components"):
            read_inventory(self.root)

    def test_invalid_digest_and_scenario_reference(self):
        self.edit("runtime", lambda doc: doc["frrouting"].update(image="quay.io/frrouting/frr:latest"))
        with self.assertRaisesRegex(ValueError, "manifest digest"):
            read_inventory(self.root)
        shutil.copyfile(ROOT / "inventory/runtime.yml", self.root / "inventory/runtime.yml")
        self.edit("failure-scenarios", lambda doc: doc["scenarios"][0].update(targets=["host-eth0"]))
        with self.assertRaisesRegex(ValueError, "invalid backbone link target"):
            read_inventory(self.root)


class GenerationTests(IsolatedInputs):
    def test_undefined_template_variable(self):
        env = template_env({"bad.j2": b"{{ device.drained }}\n"})
        with self.assertRaises(UndefinedError):
            env.get_template("bad.j2").render(device={})

    def test_profile_daemons_topology_and_snapshots(self):
        generator = Generator(self.root)
        with generator.validated_references():
            self.assertEqual(check_references(generator), [])
            self.assertEqual(len(generator.references()), 33)
        devices, _, _, topology, _ = read_design()
        for profile, files in generator.builds.items():
            expected = deepcopy(topology)
            apply_profile(expected, devices, profile)
            self.assertEqual(parse_topology(files[TOPOLOGY]), expected)
            self.assertEqual(len(expected["topology"]["links"]), 14)
            self.assertEqual(verify_build(files, profile)["device_count"], 14)
        sr = generator.builds["sr-mpls"]
        self.assertNotIn(b"mpls ldp", sr["configs/sr-mpls/pe1.conf"])
        self.assertIn(b"bgpd=yes", sr["configs/sr-mpls/daemons-pe"])
        self.assertIn(b"bgpd=no", sr["configs/sr-mpls/daemons-core"])
        self.assertIn(b"ldpd=no", sr["configs/sr-mpls/daemons-pe"])
        self.assertNotIn("configs/sr-mpls/daemons-core", generator.builds["ldp-vpn"])

    def test_deterministic_across_independent_checkouts(self):
        first = Generator(self.root)
        with TemporaryDirectory(prefix="independent-automation-") as directory:
            second_root = Path(directory) / "checkout"
            shutil.copytree(self.root, second_root)
            second = Generator(second_root)
            publish_generated(first, list(first.builds))
            publish_generated(second, list(second.builds))
            self.assertEqual(tree_files(self.root / "generated"), tree_files(second_root / "generated"))
            self.assertEqual(first.builds, second.builds)
            self.assertNotIn(str(self.root).encode(), b"".join(tree_files(self.root / "generated").values()))

    def test_inventory_change_updates_both_link_ends_and_transport_profiles(self):
        before = Generator(self.root)
        self.edit("links", lambda doc: doc["links"][1].update(isis_metric=12))
        after = Generator(self.root)
        with after.validated_references():
            config = after.builds["sr-mpls"]["configs/sr-mpls/p1.conf"]
            self.assertIn(b"isis metric level-2 12", config)
            self.assertIn(b"isis metric level-2 12", after.builds["ldp-vpn"]["configs/ldp/p2.conf"])
            self.assertEqual(before.reference_configs["configs/sr-mpls/pe1.conf"],
                             after.reference_configs["configs/sr-mpls/pe1.conf"])
            self.assertNotEqual(before.builds["base"][BUILD_MANIFEST], after.builds["base"][BUILD_MANIFEST])
            self.assertTrue(check_references(after))

    def test_single_profile_and_drift_report(self):
        g = Generator(self.root)
        publish_generated(g, ["sr-mpls"])
        self.assertFalse((self.root / "generated/base").exists())
        self.assertEqual(check_generated(g, ["sr-mpls"]), [])
        target = self.root / "generated/sr-mpls"
        (target / "inventory/runtime.yml").unlink()
        (target / "unexpected.conf").write_text("!")
        (target / "configs/sr-mpls/p1.conf").write_text("manually edited\n")
        rows = check_generated(g, ["sr-mpls"])
        self.assertEqual({(row["file"], row["kind"]) for row in rows},
                         {("inventory/runtime.yml", "missing"), ("unexpected.conf", "unexpected"),
                          ("configs/sr-mpls/p1.conf", "modified")})
        self.assertTrue(any("-manually edited" in row["diff"] for row in rows))

    def test_template_hash_detects_change_with_no_output_change(self):
        before = Generator(self.root)
        publish_generated(before, list(before.builds))
        template = self.root / "templates/sr.conf.j2"
        template.write_bytes(template.read_bytes() + b"{# another comment #}")
        after = Generator(self.root)
        self.assertEqual(before.references(), after.references())
        self.assertTrue(any(row["file"] == BUILD_MANIFEST for row in check_generated(after, ["sr-mpls"])))

    def test_manifest_rejects_tampered_hash(self):
        g = Generator(self.root)
        files = dict(g.builds["base"])
        files["configs/base/frr.conf"] += b"! tamper\n"
        with self.assertRaisesRegex(ValueError, "Build snapshot hash mismatch.*frr.conf"):
            verify_build(files, "base")

    def test_reference_changes_require_explicit_allowlisted_sync(self):
        target = self.root / "configs/isis/p1.conf"
        g = Generator(self.root)
        target.write_text("drift\n")
        publish_generated(g, ["isis"])
        self.assertEqual(target.read_text(), "drift\n")
        self.assertEqual(sync_references(g), 1)
        self.assertEqual(target.read_bytes(), g.references()["configs/isis/p1.conf"])
        extra = target.with_name("extra.conf")
        extra.touch()
        with self.assertRaisesRegex(ValueError, "Unexpected reference paths"):
            sync_references(g)
        self.assertTrue(extra.is_file())

    def test_duplicate_unsafe_and_symlink_output_rejected(self):
        for name in ("../outside", "/dev/null", "configs/../../invalid", "configs\\oops", "./bad"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Unsafe output path"):
                safe_path(self.root, name)
        with self.assertRaisesRegex(ValueError, "Duplicate output path"):
            add_file({"file": b"old"}, "file", b"new")
        (self.root / "generated").symlink_to(self.root / "configs", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            publish_generated(Generator(self.root), ["base"])

    def test_invalid_candidate_and_publication_failure_preserve_previous_tree(self):
        g = Generator(self.root)
        publish_generated(g, ["sr-mpls"])
        path = self.root / "generated/sr-mpls"
        before = tree_files(path)
        with patch("automation.generate_configs.os.replace", side_effect=OSError("simulated publication failure")):
            with self.assertRaisesRegex(OSError, "simulated"):
                publish_tree(path.parent, path.name, {"other": b"new"}, replace=True)
        self.assertEqual(tree_files(path), before)
        template = self.root / "templates/router.conf.j2"
        template.write_bytes(template.read_bytes() + b"{{ unknown }}\n")
        with self.assertRaisesRegex(ValueError, "router.conf.j2.*unknown"):
            Generator(self.root)
        self.assertEqual(tree_files(path), before)


class LifecycleTests(IsolatedInputs):
    def mock_lab(self):
        g = Generator(self.root)
        runtime = self.root / "runtime"
        runtime.mkdir()
        initial = {}
        self.n = {}
        net = {"Id": "network-id", "Name": "owned", "Internal": True, "Driver": "bridge"}
        for device in g.model.devices.values():
            name = device["runtime_name"]
            self.n[name] = {"Id": f"id-{name}"}
        self.calls = []
        def run(*args, **kwargs):
            self.calls.append(("run", args, kwargs))
            if args[:3] == ("docker", "network", "create"):
                initial["network"] = net
            if args[:3] == ("docker", "network", "rm"):
                initial.pop("network")

        def clab(state, action, *args):
            self.calls.append(("clab", action, args))
            if action == "deploy":
                initial["nodes"] = self.n
            elif action == "destroy":
                initial.pop("nodes")

        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("lab.RUNTIME", runtime))
        stack.enter_context(patch("lab.ACTIVE", runtime / "active.json"))
        stack.enter_context(patch("lab.output", return_value="daemon-id"))
        stack.enter_context(patch("lab.containers", return_value=[]))
        stack.enter_context(patch("lab.checked_management", return_value="10.254.250.0/27"))
        stack.enter_context(patch("lab.owned", side_effect=lambda _: (initial.get("nodes", {}), initial.get("network"))))
        stack.enter_context(patch("lab.run", side_effect=run))
        stack.enter_context(patch("lab.clab", side_effect=clab))
        stack.enter_context(patch("lab.check_frr_parser", side_effect=lambda image, paths:
                                  self.calls.append(("parse", image, sorted(paths)))))
        stack.enter_context(patch("lab.ready_router", side_effect=lambda node, name, daemon, **kwargs:
                                  self.calls.append(("ready", name, daemon))))
        stack.enter_context(patch("lab.node_exec", side_effect=lambda node, *args, **kwargs:
                                  self.calls.append(("node", node["Id"], args, kwargs))))
        return g

    def test_all_profiles_deploy_and_destroy_immutable_snapshots(self):
        g = self.mock_lab()
        for profile in PROFILES:
            with self.subTest(profile=profile):
                self.calls.clear()
                lab.deploy(profile=profile, generator=g)
                state = lab.active(profile)
                directory = lab.topology_path(state).parent
                manifest = verify_deployment(directory, state)
                self.assertEqual(manifest["profile"], profile)
                self.assertEqual(manifest["runtime_validation"], "NOT RUN")
                self.assertEqual((manifest["device_count"], manifest["link_count"]), (14, 14))
                self.assertEqual(len(manifest["inventory_sha256"]), 8)
                self.assertEqual(manifest["build_manifest_sha256"],
                                 sha256((directory / "snapshot" / BUILD_MANIFEST).read_bytes()).hexdigest())
                self.assertEqual((directory / "snapshot" / BUILD_MANIFEST).stat().st_mode & 0o777, 0o444)
                topology = parse_topology(lab.topology_path(state).read_bytes())
                for node in topology["topology"]["nodes"].values():
                    for bind in node.get("binds", []):
                        self.assertTrue(bind.startswith(f"{directory}/snapshot/"))
                        self.assertTrue(bind.endswith(":ro"))
                creation = next(i for i, call in enumerate(self.calls)
                                if call[0] == "run" and call[1][:3] == ("docker", "network", "create"))
                self.assertLess(next(i for i, call in enumerate(self.calls) if call[0] == "parse"), creation)
                if profile in {"ldp", "ldp-vpn", "sr-mpls"}:
                    mpls = [i for i, call in enumerate(self.calls) if call[0] == "node" and "65536" in call[2]]
                    staged = [i for i, call in enumerate(self.calls) if call[0] == "node" and call[2][0] == "touch"]
                    self.assertEqual(len(mpls), 6)
                    self.assertLess(max(mpls), min(staged))
                lab.destroy(state)
                self.assertIsNone(lab.active())
                self.assertTrue((directory / DEPLOYMENT_MANIFEST).is_file())

    def test_snapshot_inputs_survive_edit_and_tampering_is_detected(self):
        g = self.mock_lab()
        lab.deploy(profile="sr-mpls", generator=g)
        state = lab.active()
        directory = lab.topology_path(state).parent
        self.edit("links", lambda doc: doc["links"][0].update(isis_metric=12))
        self.assertEqual(lab.deployment_inventory(state).links[0]["isis_metric"], 10)
        self.assertEqual(read_inventory(self.root).links[0]["isis_metric"], 12)
        tampered = directory / "snapshot/configs/sr-mpls/p1.conf"
        tampered.chmod(0o644)
        tampered.write_bytes(b"tampered\n")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            verify_deployment(directory, state)
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            lab.destroy(state)

    def test_preflight_failure_leaves_no_active_record_or_network(self):
        g = self.mock_lab()
        with patch("lab.run", side_effect=subprocess.CalledProcessError(1, "preflight")):
            with self.assertRaises(subprocess.CalledProcessError):
                lab.deploy(profile="sr-mpls", generator=g)
        self.assertIsNone(lab.active())
        self.assertFalse(any(lab.RUNTIME.glob("*/deployment.json")))

    def test_active_and_recovery_guards(self):
        g = self.mock_lab()
        lab.deploy(profile="base", generator=g)
        state = lab.active()
        with self.assertRaisesRegex(ValueError, "already recorded"):
            lab.deploy(profile="sr-mpls", generator=g)
        journal = lab.topology_path(state).with_name(lab.FAULT_JOURNAL)
        journal.write_text("{}")
        with self.assertRaisesRegex(ValueError, "recovery is pending"):
            lab.destroy(state)
        with self.assertRaisesRegex(ValueError, "recovery journal remains"):
            lab.require_no_pending_recovery()
        journal.unlink()
        lab.destroy(state)

    def test_container_ownership_does_not_accept_a_foreign_token(self):
        state = {"token": "a" * 32, "nodes": ["pe1"], "profile": "base"}
        foreign = {"Name": f"/clab-{lab.LAB}-pe1", "Config": {"Labels": {
            "clab-node-name": "pe1", "containerlab": lab.LAB, lab.OWNER: "b" * 32}}}
        with patch("lab.containers", return_value=[foreign]), self.assertRaisesRegex(ValueError, "does not belong"):
            lab.owned(state)


class HealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = read_inventory()
        cls.interfaces, _ = lab.plan_interfaces(cls.model.links, cls.model.settings)

    def test_collectors_respect_profile_and_role(self):
        image = self.model.runtime["frrouting"]["image"]
        node = {"State": {"Running": True}, "Config": {"Image": image},
                "NetworkSettings": {"Networks": {}}, "Mounts": []}
        commands = Mock(return_value={})
        with (patch("automation.collect_state.show", commands), patch("automation.collect_state.node_exec", return_value="{}"),
              patch("automation.collect_state.json_ip", return_value=[])):
            for profile, canonical in (("base", "PE1"), ("isis", "P1"), ("ldp", "P1"),
                                       ("ldp-vpn", "PE1"), ("sr-mpls", "PE1"), ("sr-mpls", "CE-A1")):
                commands.reset_mock()
                variant, expected = expected_node(self.model, profile, canonical, self.interfaces[canonical])
                collect_node(node, variant, self.model.settings)
                queried = [call.args[-1] for call in commands.call_args_list]
                self.assertEqual("show mpls ldp neighbor" in queried, "ldp" in expected["protocols"])
                self.assertEqual("show bgp summary" in queried, "vpn" in expected["protocols"])
                self.assertEqual("show isis neighbor" in queried, "isis" in expected["protocols"])
                self.assertEqual("show debugging label-table" in queried, "sr" in expected["protocols"])

    def test_unexpected_ldp_daemon_fails_sr_health(self):
        variant, expected = expected_node(self.model, "sr-mpls", "PE1", self.interfaces["PE1"])
        self.assertNotIn("ldpd", variant["daemons"])
        observed = {"running": True, "image": expected["image"], "networks": ["mgmt"],
                    "mounts": {}, "state": {"daemons": [*expected["daemons"], "ldpd"]}, "errors": {}}
        with patch("automation.healthcheck.collect_node", return_value=observed):
            result = check_node("PE1", "sr-mpls", self.model, self.interfaces["PE1"], {},
                                {"profile": "sr-mpls"}, Path("/tmp"), "mgmt")
        self.assertEqual(result["checks"]["daemons"]["status"], "FAIL")
        self.assertEqual(inspect_deployment(None)["runtime_acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
