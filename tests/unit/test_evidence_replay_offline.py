import json
import struct

import pytest

from automation.inventory_model import read_inventory
from convergence_metrics import probe_metrics
from release_evidence import check_protocol_evidence
from traffic_probe import Parameters

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression]


MODEL = read_inventory()


def events(*rows):
    return [{"event": kind, "ordinal": ordinal, "mono_ns": millis * 1_000_000}
            for kind, ordinal, millis in rows]


def test_protocol_evidence_rejects_truncated_raw_capture_despite_summary(tmp_path, monkeypatch):
    root = tmp_path / "ldp-tests-fixture" / "primary"
    root.mkdir(parents=True)
    paths = {("PE1", "PE2"): [("PE1", "eth1", 17), ("P1", "eth2", 18), ("P2", "eth2", 3)]}
    monkeypatch.setattr("release_evidence.observed_paths", lambda *a: paths)
    frame = b"\0" * 14
    header = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 160, 1)
    for router, port, _ in paths["PE1", "PE2"]:
        (root / f"PE1-PE2-{router}-{port}.pcap").write_bytes(header + struct.pack("<IIII", 0, 0, 14, 14) + frame[:1])
    (root / "capture-PE1-PE2.json").write_text('{"icmp_identifier_sequence":[[1,2]],"egress":[{},{},{}]}')
    with pytest.raises(ValueError, match="truncated Ethernet frame"):
        check_protocol_evidence(tmp_path, "ldp", MODEL)


def capture_bytes(source, target, stack=(), *, count=1, size=28):
    from ipaddress import IPv4Address
    header = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 160, 1)
    ethernet = bytes(12) + (b"\x88\x47" if stack else b"\x08\x00")
    labels = b"".join(struct.pack("!I", label << 12 | (0x100 if index == len(stack) - 1 else 0) | 63)
                      for index, label in enumerate(stack))
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, size, 0, 0x4000, 63, 1, 0,
                     IPv4Address(source).packed, IPv4Address(target).packed)
    records = []
    for index in range(1, count + 1):
        icmp = struct.pack("!BBHHH", 8, 0, 0, 104, index)
        frame = ethernet + labels + ip + icmp
        records.append(struct.pack("<IIII", 0, 0, len(frame), len(frame)) + frame)
    return header + b"".join(records)


@pytest.fixture
def vpn_packets(tmp_path):
    from acceptance_observations import vpn_hops
    from validate_l3vpn import address, opposite_pe
    paths = {("PE1", "PE2"): [("PE1", "eth1", 16002), ("P1", "eth2", 16002), ("P2", "eth2", 3)],
             ("PE2", "PE1"): [("PE2", "eth1", 16001), ("P2", "eth1", 16001), ("P1", "eth1", 3)]}
    labels = {site: index for index, site in enumerate(MODEL.sites, 24000)}
    for (pe, vrf), site in MODEL.sites.items():
        far = opposite_pe(pe)
        remote = MODEL.sites[far, vrf]
        wrong, = [row for (edge, tenant), row in MODEL.sites.items() if edge == far and tenant != vrf]
        hops = vpn_hops(paths[pe, far], remote, labels[far, vrf])
        directory = tmp_path / site.host
        directory.mkdir()
        for mode, count, size in (("lan", 20, 28), ("df", 2, 1500)):
            for router, port, stack in hops:
                (directory / f"{mode}-{router}-{port}.pcap").write_bytes(
                    capture_bytes(site.host_ip, remote.host_ip, stack, count=count, size=size))
            (directory / f"{mode}-other-access.pcap").write_bytes(
                capture_bytes(site.host_ip, remote.host_ip, count=0))
            (directory / f"{mode}-packets.json").write_text(json.dumps({
                "echoes": [[104, ordinal] for ordinal in range(1, count + 1)], "hops": hops}))
        source, target = address(site.probe), address(wrong.probe)
        for file, count in (("sent", 20), ("pe-ingress", 20), ("target", 0)):
            (directory / f"cross-tenant-{file}.pcap").write_bytes(capture_bytes(source, target, count=count))
        (directory / "cross-tenant-ingress-packets.json").write_text(json.dumps({
            "echoes": [[104, ordinal] for ordinal in range(1, 21)], "port": site.pe_port}))
    return paths, labels


@pytest.mark.parametrize("defect", ["wrong-label", "wrong-tenant", "missing-ingress", "broken-df"])
def test_vpn_capture_semantics_are_checked_even_with_success_summary(tmp_path, vpn_packets, defect):
    from acceptance_observations import check_vpn_packets
    paths, labels = vpn_packets
    check_vpn_packets(tmp_path, paths, labels, MODEL)
    root = tmp_path / "HOST-A1"
    site, remote = MODEL.sites["PE1", "tenant-a"], MODEL.sites["PE2", "tenant-a"]
    if defect == "wrong-label":
        (root / "lan-P1-eth2.pcap").write_bytes(capture_bytes(site.host_ip, remote.host_ip, (16002, 24999)))
    elif defect == "wrong-tenant":
        (root / "lan-other-access.pcap").write_bytes(capture_bytes(site.host_ip, remote.host_ip))
    elif defect == "missing-ingress":
        (root / "cross-tenant-pe-ingress.pcap").unlink()
    else:
        (root / "df-PE1-eth1.pcap").write_bytes(capture_bytes(site.host_ip, remote.host_ip, (16002, labels["PE2", "tenant-a"])))
    with pytest.raises(ValueError, match="stack|delivery|Missing capture|DF"):
        check_vpn_packets(tmp_path, paths, labels, MODEL)


def test_trial_metrics_are_recomputed_and_compared_to_raw_events():
    from dataclasses import asdict
    from acceptance_observations import validate_phase_metrics
    params = Parameters(.1, .1, .5, 1, .1, 2, 3)
    probes = events(("sent", 1, 100), ("sent", 2, 300), ("reply", 2, 340), ("sent", 3, 600), ("reply", 3, 620))
    start, end, observed = 0, 1_000_000_000, 1_500_000_000
    first = {"mono_ns": start}
    metrics = probe_metrics(probes, start, end, observed, params)
    raw = {"parameters": asdict(params), "started": first, "finished": {"mono_ns": 2_000_000_000},
           "phases": {"fault": {"path": "alternate", "start": first, "end": {"mono_ns": end},
                                "observed": {"mono_ns": observed}, "flows": {"probe": metrics}}},
           "operations": {"fault": {"initiated": first, "completed": {"mono_ns": 1}, "qualified": {"mono_ns": 800}}}}
    validate_phase_metrics(raw, "fault", {"probe": probes}, "alternate")
    metrics["lost"] = 0
    with pytest.raises(ValueError, match="metrics disagree"):
        validate_phase_metrics(raw, "fault", {"probe": probes}, "alternate")


def test_release_rejects_missing_trial_group_before_reading_raw_evidence(tmp_path):
    from datetime import datetime, timezone
    from automation.profiles import VPN_PROFILES
    from release_evidence import check_resilience
    (tmp_path / "comparison.json").write_text(json.dumps({"kind": "runtime", "parameters": MODEL.measurement,
                                                         "groups": [], "execution": {}}))
    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="Invalid resilience scope"):
        check_resilience(tmp_path, VPN_PROFILES, MODEL, "fixture", "img@digest", now, now)


def test_sr_transport_replay_checks_rib_and_both_forwarding_planes(tmp_path):
    from acceptance_observations import observed_paths
    from validate_l3vpn import address
    providers = {name: data for name, data in MODEL.devices.items() if "sr_prefix_sid_index" in data}
    evidence = {name: {"isisRib": {}, "linuxFib": [], "frrLfib": {}, "linuxLfib": [], "nexthops": {}}
                for name in providers}
    for link in MODEL.links:
        if link.get("backbone_path") != "primary":
            continue
        a, b = link["endpoints"]
        for local, remote, target in ((a, b, "PE2"), (b, a, "PE1")):
            router, port = local["device"], local["interface"]
            gateway = address(remote["ipv4"])
            prefix = providers[target]["loopback_ipv4"]
            incoming = MODEL.sr["srgb"]["lower"] + providers[target]["sr_prefix_sid_index"]
            outgoing = 3 if remote["device"] == target else incoming
            snapshot = evidence[router]
            snapshot["isisRib"][prefix] = [{"protocol": "isis", "selected": True, "installed": True,
                                            "nexthops": [{"interfaceName": port, "ip": gateway,
                                                          "fib": True, "labels": [outgoing]}]}]
            ipv4 = {"dst": prefix, "protocol": "isis", "dev": port, "gateway": gateway}
            mpls = {"dst": incoming, "protocol": "isis", "dev": port, "via": {"host": gateway}}
            if outgoing != 3:
                ipv4["encap"] = {"encap_type": "mpls", "dst": str(outgoing)}
                mpls["to"] = str(outgoing)
            snapshot["linuxFib"].append(ipv4)
            snapshot["linuxLfib"].append(mpls)
            snapshot["frrLfib"][str(incoming)] = {
                "inLabel": incoming, "installed": True, "nexthops": [{"installed": True, "type": "SR (IS-IS)",
                    "interface": port, "nexthop": gateway, "outLabelStack": [outgoing]}],
            }
    for router, snapshot in evidence.items():
        (tmp_path / f"sr-forwarding-{router}.json").write_text(json.dumps(snapshot))
    recorded = observed_paths(tmp_path, "sr-mpls", "primary", MODEL)
    assert [label for _, _, label in recorded["PE1", "PE2"]] == [16002, 16002, 3]
    snapshot = evidence["P2"]
    snapshot["linuxLfib"][0]["to"] = "16002"
    (tmp_path / "sr-forwarding-P2.json").write_text(json.dumps(snapshot))
    with pytest.raises(ValueError, match="Wrong Linux SR forwarding action"):
        observed_paths(tmp_path, "sr-mpls", "primary", MODEL)
