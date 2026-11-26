#!/usr/bin/env python3
"""In-memory unit tests for SR-MPLS policy, label correlation, and cleanup."""

from copy import deepcopy
from io import BytesIO
from ipaddress import IPv4Address
from pathlib import Path
import struct
import unittest
from unittest.mock import call, patch

import test_l3vpn
from test_sr_mpls import verify_label_reservations, verify_sr_lfib
from validate_isis import provider_devices
from validate_ldp import daemon_lines
from validate_sr_mpls import sr_config_lines, validate_plan, verify_daemons, verify_provider_config
from validate_topology import ROOT, load, read_design


SOURCE = "192.168.10.10"
TARGET = "192.168.20.10"


class PolicyTests(unittest.TestCase):
    def setUp(self):
        devices, *_ = read_design()
        self.providers = provider_devices(devices)
        self.plan = load(ROOT / "inventory/segment-routing.yml")
        self.config = sr_config_lines(self.providers["PE1"], self.plan)

    def test_duplicate_index(self):
        self.providers["P1"]["sr_prefix_sid_index"] = self.providers["P2"]["sr_prefix_sid_index"]
        with self.assertRaisesRegex(ValueError, "unique Prefix-SID"):
            validate_plan(self.plan, self.providers)

    def test_outside_srgb(self):
        self.providers["P1"]["sr_prefix_sid_index"] = 8000
        with self.assertRaisesRegex(ValueError, "outside the SRGB"):
            validate_plan(self.plan, self.providers)

    def test_overlapping_ranges(self):
        self.plan["dynamic"]["lower"] = 23000
        with self.assertRaisesRegex(ValueError, "must be disjoint"):
            validate_plan(self.plan, self.providers)

    def test_overlapping_zebra_chunks(self):
        ledger = {"dynamicBlock": {"lowerBound": 24000, "upperBound": 65535}, "chunks": [
            {"protocol": "isis", "dynamic": False, "start": 15000, "end": 15999},
            {"protocol": "isis", "dynamic": False, "start": 16000, "end": 23999},
            {"protocol": "bgp", "dynamic": True, "start": 24000, "end": 24063},
        ]}
        verify_label_reservations(ledger, self.plan, {24000, 24001})
        changed = deepcopy(ledger)
        changed["chunks"][2]["start"] = 23999
        with self.assertRaisesRegex(ValueError, "Overlapping Zebra"):
            verify_label_reservations(changed, self.plan, {24000, 24001})
        with self.assertRaisesRegex(ValueError, "outside its BGP allocation"):
            verify_label_reservations(ledger, self.plan, {16001})

    def test_ldp_cannot_be_enabled(self):
        daemons = daemon_lines(ROOT / "configs/sr-mpls/daemons-pe")
        with self.assertRaisesRegex(ValueError, "ldpd must be disabled"):
            verify_daemons([line.replace("ldpd=no", "ldpd=yes") for line in daemons], daemons)
        with self.assertRaisesRegex(ValueError, "LDP configuration is forbidden"):
            verify_provider_config("PE1", [*self.config, "mpls ldp"], self.config)

    def test_wrong_vpn_rt(self):
        config = [line.replace("rt vpn import 65000:100", "rt vpn import 65000:200") for line in self.config]
        with self.assertRaisesRegex(ValueError, "VPN policy differs"):
            verify_provider_config("PE1", config, self.config)

    def test_same_numeric_swap_and_php(self):
        frr = {"16002": {"inLabel": 16002, "installed": True, "nexthops": [
            {"installed": True, "type": "SR (IS-IS)", "outLabelStack": [16002], "nexthop": "10.0.0.3"},
        ]}}
        linux = {16002: {"protocol": "isis", "dev": "eth2", "via": {"host": "10.0.0.3"}, "to": "16002"}}
        verify_sr_lfib(frr, linux, 16002, 16002, "eth2", "10.0.0.3")
        frr["16002"]["nexthops"][0]["outLabelStack"] = [3]
        del linux[16002]["to"]
        verify_sr_lfib(frr, linux, 16002, 3, "eth2", "10.0.0.3")

    def test_probe_route_is_removed_on_failure(self):
        with patch.object(test_l3vpn, "json_ip", return_value=[]), patch.object(test_l3vpn, "node_exec") as execute:
            with self.assertRaisesRegex(RuntimeError, "probe failed"):
                with test_l3vpn.temporary_ce_route("CE", "172.31.102.12/32", "172.16.0.1"):
                    raise RuntimeError("probe failed")
        route = ("172.31.102.12/32", "via", "172.16.0.1", "proto", "static")
        self.assertEqual(execute.call_args_list, [call("CE", "ip", "-4", "route", verb, *route)
                                                   for verb in ("add", "del")])


def pcap(labels=None, *, truncate_stack=False):
    header = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 160, 1)
    if labels is None:
        return header
    ethernet = bytes(12) + (b"\x88\x47" if labels else b"\x08\x00")
    stack = b"".join(struct.pack("!I", label << 12 | (0x100 if i == len(labels) - 1 else 0) | 63)
                     for i, label in enumerate(labels))
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 1500, 0, 0x4000, 63, 1, 0,
                     IPv4Address(SOURCE).packed, IPv4Address(TARGET).packed)
    icmp = struct.pack("!BBHHH", 8, 0, 0, 104, 1)
    frame = ethernet + (stack[:3] if truncate_stack else stack + ip + icmp)
    return header + struct.pack("<IIII", 0, 0, len(frame), len(frame)) + frame


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.path = [(Path(name), stack) for name, stack in [
            ("ingress", (16002, 24001)), ("transit", (16002, 24001)),
            ("php", (24001,)), ("tenant-access", ()),
        ]]
        self.pcaps = {path.name: pcap(stack) for path, stack in self.path}
        self.pcaps["other-access"] = pcap()
        opened = patch.object(Path, "open", lambda path, mode: BytesIO(self.pcaps[path.name]))
        opened.start()
        self.addCleanup(opened.stop)

    def check_trace(self):
        return test_l3vpn.verify_vpn_trace(self.path, Path("other-access"), SOURCE, TARGET, 1, df_size=1500)

    def test_expected_push_swap_php_and_egress(self):
        self.assertEqual(self.check_trace(), [(104, 1)])

    def test_incorrect_transport_label(self):
        self.pcaps["transit"] = pcap((16001, 24001))
        with self.assertRaisesRegex(ValueError, "expected.*stack"):
            self.check_trace()

    def test_incorrect_service_label(self):
        self.pcaps["php"] = pcap((24000,))
        with self.assertRaisesRegex(ValueError, "expected.*stack"):
            self.check_trace()

    def test_missing_label(self):
        self.pcaps["ingress"] = pcap((16002,))
        with self.assertRaisesRegex(ValueError, "expected.*stack"):
            self.check_trace()

    def test_malformed_stack(self):
        self.pcaps["ingress"] = pcap((16002, 24001), truncate_stack=True)
        with self.assertRaisesRegex(ValueError, "expected.*stack"):
            self.check_trace()

    def test_wrong_customer_egress(self):
        self.pcaps["other-access"] = pcap(())
        with self.assertRaisesRegex(ValueError, "wrong tenant access port"):
            self.check_trace()

    def test_unlabeled_backbone_forwarding(self):
        self.pcaps["ingress"] = pcap(())
        with self.assertRaisesRegex(ValueError, "expected.*stack"):
            self.check_trace()


if __name__ == "__main__":
    unittest.main(verbosity=2)
