#!/usr/bin/env python3
"""Verify the resilience harness using synthetic packets and mocked owned namespaces."""

from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
from functools import partial
import ipaddress
import json
import re
from pathlib import Path
import signal
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from convergence_metrics import (changes, percentile, probe_metrics, probe_samples,
                                 stable_sequence, transition_bounds)
from fault_injection import FaultJournal, Interrupted, checked_deployment, handle_signals, read_catalog
from resilience_evidence import Evidence, command
from resilience_reports import write_campaign, write_comparison
from test_resilience import close_window, configured, matchers, run_trial
from traffic_probe import checksum, flows_for, reply, request
from validate_l3vpn import read_services
from validate_topology import ROOT, load, read_design


DEVICES, LINKS, SETTINGS, _, _ = read_design()
SCENARIOS, DEFAULTS = read_catalog(DEVICES, LINKS)
TENANTS, SITES = read_services(DEVICES, LINKS, SETTINGS)
PARAMS = configured(DEFAULTS, {})
STATE = {"token": "a" * 32, "daemon": "test-daemon", "profile": "sr-mpls",
         "nodes": [d["runtime_name"] for d in DEVICES.values()]}


class CatalogTests(unittest.TestCase):
    def variant(self):
        return load(ROOT / "inventory/failure-scenarios.yml")

    def test_inventory_and_targets(self):
        self.assertEqual(set(SCENARIOS), {f"F{i:02d}" for i in range(1, 13)})
        self.assertEqual(SCENARIOS["F02"].endpoints, (("P1", "eth2"), ("P2", "eth1")))
        self.assertEqual(SCENARIOS["F07"].endpoints, (("P1", "eth1"), ("P1", "eth2")))
        self.assertEqual(SCENARIOS["F05"].fault_path, "primary")
        self.assertEqual(SCENARIOS["F11"].fault_path, "disconnected")
        self.assertEqual((SCENARIOS["F12"].fault_path, SCENARIOS["F12"].expected_path),
                         ("disconnected", "primary"))

    def test_diagram_matches_the_six_inventory_links_and_metrics(self):
        diagram = (ROOT / "diagrams/failover-topology.mmd").read_text()
        rows = re.findall(r"^    (\w+) ---\|(F\d+) · metric (\d+)\| (\w+)$", diagram, re.M)
        self.assertEqual(len(rows), 6)
        for left, scenario, metric, right in rows:
            link, = [link for link in LINKS if link["id"] in SCENARIOS[scenario].targets]
            self.assertEqual({left, right}, {end["device"] for end in link["endpoints"]})
            self.assertEqual(int(metric), link["isis_metric"])

    def test_duplicate_scenario(self):
        data = self.variant()
        data["scenarios"][1]["id"] = "F01"
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_catalog(DEVICES, LINKS, data)

    def test_unknown_device_or_noncore(self):
        for target in ("host-server", "PE1"):
            data = self.variant()
            data["scenarios"][6]["targets"] = [target]
            with self.assertRaisesRegex(ValueError, "core router"):
                read_catalog(DEVICES, LINKS, data)

    def test_nonbackbone_link_and_host_port(self):
        for target in ("missing", "lan-host-a1", "eth0", "docker0"):
            data = self.variant()
            data["scenarios"][0]["targets"] = [target]
            with self.assertRaisesRegex(ValueError, "invalid backbone link"):
                read_catalog(DEVICES, LINKS, data)

    def test_tampered_interface(self):
        links = deepcopy(LINKS)
        links[0]["endpoints"][0]["interface"] = "eth0"
        with self.assertRaisesRegex(ValueError, "invalid data-plane endpoint"):
            read_catalog(DEVICES, links)

    def test_dual_fault_must_cut_both_paths(self):
        data = self.variant()
        data["scenarios"][10]["targets"] = ["bb-pe1-p1", "bb-p1-p2"]
        with self.assertRaisesRegex(ValueError, "both paths"):
            read_catalog(DEVICES, LINKS, data)

    def test_invalid_parameters_and_timing(self):
        for field, value in (("interval", 0), ("poll_interval", float("nan")), ("stable_probes", 3.5),
                             ("repetitions", True), ("recovery_window", 1), ("warmup", 0.1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                configured(DEFAULTS, {field: value})


def fake_nodes():
    return {name: {"Id": f"container-{name}", "State": {"Running": True, "StartedAt": "original"},
                   "NetworkSettings": {"SandboxKey": f"/owned-test/{name}"}} for name in DEVICES}


class FaultTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix="resilience-synthetic-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.nodes = fake_nodes()
        self.named = {node["Id"]: name for name, node in self.nodes.items()}
        self.ports = {(e["device"], e["interface"]): {"flags": ["UP"], "ifindex": i * 2 + j + 10,
                      "ifname": e["interface"], "linkinfo": {"info_kind": "veth"},
                      "addr_info": [{"family": "inet", "local": e["ipv4"].split("/")[0], "prefixlen": 31}]}
                      for i, link in enumerate(LINKS) if link["role"] == "backbone"
                      for j, e in enumerate(link["endpoints"])}
        self.routes = {}
        self.mutated = []
        self.fault = None
        mock = patch("fault_injection.topology_path", return_value=self.path / "topology.clab.yml")
        mock.start()
        self.addCleanup(mock.stop)
        self.journal = self.open_journal()

    def open_journal(self):
        return FaultJournal(STATE, self.nodes, LINKS, SITES, self.execute)

    def execute(self, node, *args, decode=True, data=None):
        name = self.named[node["Id"]]
        if args[1:4] == ("-d", "-j", "address"):
            return [deepcopy(self.ports[name, args[-1]])]
        if args[1:5] == ("-4", "-j", "route", "show"):
            return self.routes.get((name, args[-1]), [])
        self.mutated.append((name, args, data))
        self.assertFalse(decode)
        self.assertTrue(self.journal.path.is_file())
        if args[1:4] == ("link", "set", "dev"):
            port, state = args[-2:]
            self.ports[name, port]["flags"] = ["UP"] if state == "up" else []
            if self.fault is not None:
                failure, self.fault = self.fault, None
                raise failure
        elif args[1] == "-batch":
            for line in data.splitlines():
                port = line.split()[-2]
                self.ports[name, port]["flags"] = []
        elif args[1:3] == ("-4", "route"):
            op, destination, _, gateway, _, protocol = args[3:]
            if op == "add":
                self.routes[name, destination] = [{"gateway": gateway, "protocol": protocol}]
            else:
                self.routes.pop((name, destination))
        else:
            self.fail(f"Unexpected mock command: {args}")
        return ""

    def test_owned_link_commands_and_persistent_recovery(self):
        self.journal.inject(SCENARIOS["F02"])
        calls = [(name, args) for name, args, _ in self.mutated]
        self.assertEqual(calls, [("P1", ("ip", "link", "set", "dev", "eth2", "down")),
                                 ("P2", ("ip", "link", "set", "dev", "eth1", "down"))])
        reopened = self.open_journal()
        self.assertEqual(len(reopened.entries), 2)
        reopened.restore()
        self.assertFalse(reopened.path.exists())
        self.assertEqual(self.ports["P1", "eth2"]["flags"], ["UP"])

    def test_batch_core_isolation(self):
        self.journal.inject(SCENARIOS["F07"])
        self.assertEqual(self.mutated, [("P1", ("ip", "-batch", "-"), "link set dev eth1 down\nlink set dev eth2 down\n")])
        self.journal.restore()
        self.assertTrue(all("UP" in row["flags"] for row in self.ports.values()))

    def test_host_interface_rejected_before_mutation(self):
        altered = replace(SCENARIOS["F02"], endpoints=(("P1", "eth2"), ("P1", "docker0")))
        with self.assertRaisesRegex(ValueError, "Unauthorized"):
            self.journal.inject(altered)
        self.assertFalse(self.mutated)
        self.assertFalse(self.journal.path.exists())

    def test_previously_down_is_preserved(self):
        self.ports["P1", "eth2"]["flags"] = []
        self.journal.inject(SCENARIOS["F02"])
        self.journal.restore()
        self.assertEqual(self.ports["P1", "eth2"]["flags"], [])
        self.assertNotIn("P1", [name for name, _, _ in self.mutated])

    def test_partial_injection_recovers_after_command_error_or_timeout(self):
        for failure in (subprocess.CalledProcessError(1, "ip"), subprocess.TimeoutExpired("ip", 1)):
            with self.subTest(failure=failure), self.assertRaises(type(failure)):
                self.fault = failure
                try:
                    self.journal.inject(SCENARIOS["F02"])
                finally:
                    self.journal.restore()
            self.assertFalse(self.journal.entries)
            self.assertTrue(all("UP" in row["flags"] for row in self.ports.values()))

    def test_term_or_exception_restores_temporary_ce_route(self):
        site, other = SITES["PE1", "tenant-a"], SITES["PE2", "tenant-b"]
        for triggered in (partial(signal.raise_signal, signal.SIGTERM),
                          partial(self.raise_error, RuntimeError("exception"))):
            with self.assertRaises((Interrupted, RuntimeError)):
                with handle_signals(), self.journal.isolation_route(site, other):
                    self.assertTrue(self.journal.path.exists())
                    triggered()
            self.assertFalse(self.routes)
            self.assertFalse(self.journal.path.exists())

    @staticmethod
    def raise_error(error):
        raise error

    def test_wrong_journal_deployment_or_recreated_endpoint(self):
        self.journal.inject(SCENARIOS["F02"])
        record = json.loads(self.journal.path.read_text())
        self.journal.path.write_text(json.dumps({**record, "token": "b" * 32}))
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.open_journal()
        self.journal.path.write_text(json.dumps(record))
        self.ports["P1", "eth2"]["ifindex"] += 1
        with self.assertRaisesRegex(ValueError, "P1:eth2.*recreated"):
            self.journal.restore()
        self.assertEqual([entry["device"] for entry in self.open_journal().entries], ["P1"])
        self.assertEqual(self.ports["P2", "eth1"]["flags"], ["UP"])

    def test_recovery_refuses_to_delete_foreign_route(self):
        site, other = SITES["PE1", "tenant-a"], SITES["PE2", "tenant-b"]
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            with self.journal.isolation_route(site, other):
                self.routes[site.ce, other.probe][0]["protocol"] = "static"
        self.assertTrue(self.journal.path.exists())
        self.assertIn((site.ce, other.probe), self.routes)

    @patch("fault_injection.owned")
    @patch("fault_injection.active")
    def test_owned_active_profile_required(self, active_mock, owned_mock):
        active_mock.return_value = {**STATE, "profile": "base"}
        with self.assertRaisesRegex(ValueError, "eligible"):
            checked_deployment(None, DEVICES)
        active_mock.return_value = STATE
        owned_mock.side_effect = ValueError("unrelated Docker container")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            checked_deployment("sr-mpls", DEVICES)
        with self.assertRaisesRegex(ValueError, "VPN profile"):
            checked_deployment("ldp", DEVICES)

    @patch("resilience_evidence.subprocess.run")
    def test_mutations_use_owned_namespace_and_bounded_process(self, run):
        run.return_value.stdout = ""
        command(self.nodes["P1"], "ip", "link", "set", "dev", "eth1", "down", decode=False)
        calls = run.call_args
        self.assertEqual(calls.args[0][:4], ["nsenter", "--net=/owned-test/P1", "--", "ip"])
        self.assertGreater(calls.kwargs["timeout"], 0)


def events_for(replies, *, interval=100, rtt=20):
    events = []
    for i, received in enumerate(replies, 1):
        sent = i * interval * 1_000_000
        events.append({"event": "sent", "ordinal": i, "mono_ns": sent, "wall_ns": 100 - i})
        if received:
            events.append({"event": "reply", "ordinal": i, "mono_ns": sent + rtt * 1_000_000, "wall_ns": -i})
    return sorted(events, key=lambda event: event["mono_ns"])


class MeasurementTests(unittest.TestCase):
    def report(self, received, *, rtt=20):
        events = events_for(received, rtt=rtt)
        through = (len(received) + 1) * 100_000_000
        return probe_metrics(events, 0, through, through + 1_000_000_000, PARAMS)

    def test_flow_identity_covers_overlapping_tenants_and_unique_probes(self):
        flows = list(flows_for(SITES))
        self.assertEqual(len(flows), 8)
        a, b = [flow for flow in flows if flow.kind == "lan" and flow.host in ("HOST-A1", "HOST-B1")]
        self.assertEqual((a.source, a.target), (b.source, b.target))
        self.assertNotEqual((a.name, a.tenant), (b.name, b.tenant))
        self.assertEqual(len({f.source for f in flows if f.kind == "unique"}), 4)

    def test_packet_echo_and_mismatch(self):
        nonce = bytes(range(16))
        packet = request(20000, 65537, nonce)
        self.assertEqual(checksum(packet), 0)
        ip = bytearray(20)
        ip[0], ip[9] = 0x45, 1
        ip[12:16], ip[16:20] = (ipaddress.ip_address(s).packed for s in ("192.0.2.2", "192.0.2.1"))
        returned = bytes(ip) + b"\0" + packet[1:]
        valid = ("192.0.2.1", "192.0.2.2", 20000, nonce)
        self.assertEqual(reply(returned, *valid), 65537)
        self.assertIsNone(reply(returned, *valid[:-1], b"x" * 16))
        self.assertIsNone(reply(returned, *valid[:2], 20001, nonce))
        self.assertIsNone(reply(returned, valid[1], valid[0], *valid[2:]))
        tampered = bytearray(returned)
        struct.pack_into("!H", tampered, 26, 0)
        self.assertIsNone(reply(bytes(tampered), *valid))

    def test_duplicate_late_or_negative_elapsed_reply(self):
        events = events_for([True, False])
        events += [{"event": "reply", "ordinal": 1, "mono_ns": 140_000_000},
                   {"event": "reply", "ordinal": 2, "mono_ns": 199_000_000},
                   {"event": "reply", "ordinal": 2, "mono_ns": 1_400_000_000}]
        result, duplicates = probe_samples(events, 1.0)
        self.assertEqual(result, [(1, 100_000_000, 120_000_000), (2, 200_000_000, None)])
        self.assertEqual(duplicates, 1)

    def test_loss_first_and_stable_recovery(self):
        result = self.report([True, False, True, False] + [True] * 5)
        self.assertEqual((result["sent"], result["lost"]), (9, 2))
        self.assertAlmostEqual(result["loss_percent"], 200 / 9)
        self.assertEqual((result["first_success_ms"], result["stable_recovery_ms"]), (320, 920))
        self.assertEqual(result["bracketing_send_window_ms"], 400)
        self.assertEqual(result["rtt_ms"]["p95"], 20)

    def test_no_loss_has_resolution_and_no_interruption_duration(self):
        result = self.report([True] * 5)
        self.assertEqual(result["interruption"], "no-loss-observed")
        self.assertEqual(result["max_observed_probe_gap_ms"], 100)
        self.assertIsNone(result["bracketing_send_window_ms"])

    def test_never_recovered_and_missing(self):
        result = self.report([False] * 10)
        self.assertEqual(result["interruption"], "recovery-not-observed")
        self.assertIsNone(result["stable_recovery_ms"])
        absent = self.report([])
        self.assertEqual(absent["interruption"], "missing")
        self.assertIsNone(absent["lost"])
        self.assertIsNone(absent["rtt_ms"]["mean"])

    def test_late_second_outage_invalidates_initial_stability(self):
        result = self.report([False] + [True] * 5 + [False, True])
        self.assertEqual(result["first_success_ms"], 220)
        self.assertIsNone(result["stable_recovery_ms"])

    def test_percentile_and_outstanding_samples(self):
        self.assertEqual(percentile(range(1, 101), 0.95), 95)
        self.assertEqual(percentile(range(1, 101), 0.99), 99)
        self.assertEqual(self.report([True] * 100)["rtt_ms"]["p99"], 20)
        self.assertIsNone(self.report([True] * 99)["rtt_ms"]["p99"])
        result = probe_metrics(events_for([True, True]), 0, 200_000_000, 1_099_999_999, PARAMS)
        self.assertEqual(result["sent"], 0)

    def test_monotonic_bounds_and_missing_poll(self):
        def sample(lo, hi, **state):
            return dict(started=dict(mono_ns=lo, wall_ns=100 - lo),
                        finished=dict(mono_ns=hi, wall_ns=100 - hi), state=state)
        frames = [sample(1, 2, route="primary"), sample(3, 4), sample(5, 9, route="alternate")]
        self.assertEqual(transition_bounds(frames, "route", lambda route: route == "alternate", 3),
                         {"lower_ms": -0.000002, "upper_ms": 0.000006})
        self.assertEqual([row["state"] for row in changes(frames, "route", 3)], ["primary", "alternate"])
        self.assertIsNone(transition_bounds(frames, "fib", bool, 3))
        self.assertIsNone(stable_sequence([(1, 0, 1), (3, 1, 2)], 2)[0])

    def test_matchers_detect_wrong_kernel_labels_and_dual_path(self):
        evidence = Evidence("sr-mpls", fake_nodes(), DEVICES, LINKS, SETTINGS, {})
        want, metric = evidence.expected("alternate")
        self.assertEqual(metric, 60)
        self.assertEqual(want["PE1", "PE2"], ("eth2", "10.0.0.7", "P3"))
        checks = matchers(evidence, "alternate", SCENARIOS["F02"].cut)
        row = {"label": 16002, "frr": {"installed": True, "nexthops": [
            {"installed": True, "nexthop": "10.0.0.7"}]}, "linux": [{"dev": "eth1", "via": {"host": "10.0.0.7"}}]}
        self.assertFalse(checks["PE1", "lfib"]({"PE2": row}))
        row["linux"][0]["dev"] = "eth2"
        self.assertTrue(checks["PE1", "lfib"]({"PE2": row}))
        checks = matchers(evidence, "disconnected", SCENARIOS["F11"].cut)
        self.assertFalse(checks["PE1", "fib"]({"PE2": [{"dev": "eth2"}]}))

    @patch("test_resilience.stamp", return_value={"mono_ns": 3_000_000_000})
    @patch("test_resilience.time.monotonic_ns", return_value=3_000_000_000)
    def test_late_partition_reply_fails(self, _clock, _stamp):
        stream = SimpleNamespace(events=lambda: events_for([False] * 6 + [True]), process=SimpleNamespace(poll=lambda: None))
        params = replace(PARAMS, recovery_window=2)
        with self.assertRaisesRegex(ValueError, "crossed"):
            close_window(None, {"host": stream}, params, {"mono_ns": 0}, {"mono_ns": 600_000_000}, "disconnected")


class TrialTests(unittest.TestCase):
    def run_synthetic(self, scenario, failure=None):
        with TemporaryDirectory(prefix="resilience-synthetic-") as directory:
            evidence = Mock(profile="sr-mpls", sites=SITES, nodes=fake_nodes())
            evidence.guard_access.return_value = nullcontext()
            journal = Mock(entries=[])
            journal.inject.side_effect = failure
            with (patch("test_resilience.verify_kernel_scope"), patch("test_resilience.verify_steady_state"),
                  patch("test_resilience.continuous", return_value=nullcontext({})),
                  patch("test_resilience.Poller", return_value=nullcontext()),
                  patch("test_resilience.phase_ready", return_value=dict(mono_ns=1)),
                  patch("test_resilience.close_window", return_value=({"mono_ns": 4}, {"mono_ns": 5})),
                  patch("test_resilience.phase_metrics", side_effect=lambda _, __, path, *args: {"path": path})):
                result = run_trial(evidence, journal, SCENARIOS[scenario], 1, PARAMS, Path(directory), {})
            saved = json.loads((Path(directory) / f"{scenario}-01" / "trial.json").read_text())
            self.assertEqual(saved["status"], result["status"])
        return result, journal

    def test_partition_is_expected_and_restoration_returns_to_primary(self):
        for scenario in ("F11", "F12"):
            with self.subTest(scenario=scenario):
                result, journal = self.run_synthetic(scenario)
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["phases"], {"fault": {"path": "disconnected"}, "restore": {"path": "primary"}})
                self.assertEqual(set(result["isolation"].values()), {"PASS"})
                self.assertEqual(journal.restore.call_count, 2)

    def test_trial_timeout_runs_rollback_and_persists_failure(self):
        result, journal = self.run_synthetic("F02", subprocess.TimeoutExpired("ip", 10))
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["cleanup"]["status"], "PASS")
        self.assertIsNone(result["operations"]["fault"]["completed"])
        self.assertIsNotNone(result["operations"]["restore"]["completed"])
        self.assertEqual(journal.restore.call_count, 2)


class ReportTests(unittest.TestCase):
    def test_reports_and_synthetic_separation(self):
        unavailable = {"profile": "sr-mpls", "scenario": {"id": "F02"}, "repetition": 1,
                       "status": "BLOCKED", "cleanup": {"status": "NOT RUN"}, "phases": {}, "error": "fixture"}
        probes = probe_metrics(events_for([True] * 5), 0, 700_000_000, 2_000_000_000, PARAMS)
        sample = {"path": "alternate", "flows": {f"HOST-{i}-lan": probes for i in range(4)},
                  "control": {"nodes": {"PE1": {"bgp_observations": [{"state": "Established"}]}}}}
        passing = {**unavailable, "profile": "ldp-vpn", "status": "PASS", "error": None,
                   "isolation": {"fault": "PASS"}, "phases": {"fault": sample, "restore": sample}}
        with TemporaryDirectory(prefix="resilience-synthetic-") as directory:
            root = Path(directory)
            self.assertNotIn(ROOT / "runtime", root.parents)
            write_campaign(root, [passing, unavailable])
            write_comparison(root, ["F02"], ["ldp-vpn", "sr-mpls"], {"ldp-vpn": [passing], "sr-mpls": [unavailable]},
                             replace(PARAMS, repetitions=1), {"ldp-vpn": {"status": "PASS"},
                                                             "sr-mpls": {"status": "BLOCKED"}})
            report = json.loads((root / "comparison.json").read_text())
            phase = report["groups"][0]["trials"][0]["phases"]["fault"]
            self.assertEqual((phase["lost_packets"], phase["sent_packets"]), (0, 20))
            self.assertIsNone(phase["max_interruption_bracket_ms"])
            self.assertEqual(phase["bgp_observations"]["PE1"][0]["state"], "Established")
            self.assertIn("BLOCKED", (root / "comparison.md").read_text())
            self.assertIn("bracketing_send_window_ms", (root / "report.csv").read_text())
            self.assertIn("BLOCKED", (root / "comparison.csv").read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
