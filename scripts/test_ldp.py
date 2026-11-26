#!/usr/bin/env python3
"""Verify dynamic MPLS/LDP transport and capture labeled PE-to-PE traffic."""

from argparse import ArgumentParser
from contextlib import ExitStack
from ipaddress import IPv4Network
from itertools import permutations
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import mkdtemp

import yaml

from lab import json_ip, local_docker, locked, node_exec, prepare_test
from mpls_capture import CaptureUnavailable, capture, correlate_captures
from test_isis import (address, ping_loopbacks, primary_link_fault, selected_route, show,
                       verify_pe_paths, verify_steady_state, wait_for, write_evidence)
from validate_isis import backbone_links, provider_devices
from validate_ldp import PLATFORM_LABELS, ldp_ports
from validate_topology import require


PE_DIRECTIONS = (("PE1", "PE2"), ("PE2", "PE1"))
IMPLICIT_NULL = 3
IPV4_EXPLICIT_NULL = 0
FIRST_DYNAMIC_LABEL = 16


def neighbors_on_wire(backbone):
    neighbors = {}
    for link in backbone:
        ends = link["endpoints"]
        for local, peer in (ends, ends[::-1]):
            neighbors.setdefault(local["device"], {})[local["interface"]] = (
                peer["device"], address(peer["ipv4"]))
    return neighbors


def verify_kernel_scope(nodes, devices, backbone, evidence):
    ports = ldp_ports(backbone)
    settings = {}
    for name, device in devices.items():
        node = nodes[device["runtime_name"]]
        flags = node_exec(
            node, "sh", "-ec",
            'cd /proc/sys/net/mpls; cat platform_labels ip_ttl_propagate; '
            'for path in conf/*/input; do port=${path#conf/}; '
            'printf "%s=" "${port%/input}"; cat "$path"; done',
            capture=True,
        ).splitlines()
        capacity, ttl, *input_flags = flags
        interfaces = dict(row.split("=", 1) for row in input_flags)
        enabled = {port for port, value in interfaces.items() if value == "1"}
        settings[name] = {"platform_labels": capacity, "ip_ttl_propagate": ttl, "input": interfaces}
        expected = set(ports.get(name, ()))
        require(set(interfaces.values()) <= {"0", "1"} and enabled == expected,
                f"{name}: unexpected MPLS input interfaces {enabled}")
        require(int(capacity) == (PLATFORM_LABELS if expected else 0) and (not expected or ttl == "1"),
                f"{name}: unexpected label capacity or TTL propagation")
    write_evidence(evidence, "kernel-mpls", settings)


def verify_sessions(routers, providers, wire, evidence):
    identities = {name: address(device["loopback_ipv4"]) for name, device in providers.items()}
    pairs = set()
    for name, node in routers.items():
        discovery = show(node, "show mpls ldp ipv4 discovery detail")
        interfaces = show(node, "show mpls ldp ipv4 interface")
        sessions = show(node, "show mpls ldp neighbor")
        write_evidence(evidence, f"sessions-{name}", {
            "discovery": discovery, "interfaces": interfaces, "neighbors": sessions,
        })
        expected = wire[name]
        require(discovery["lsrId"] == discovery["transportAddressIPv4"] == identities[name]
                and "transportAddressIPv6" not in discovery and discovery["targetedHellos"] == {}
                and discovery["interfaces"].keys() == expected.keys(),
                f"{name}: unexpected LDP ID, transport family, or discovery interfaces")
        observed_interfaces = {(row["name"], row["addressFamily"], row["state"], row["adjacencyCount"])
                               for row in interfaces.values()}
        require(len(interfaces) == len(expected)
                and observed_interfaces == {(port, "ipv4", "ACTIVE", 1) for port in expected},
                f"{name}: unexpected LDP interface state {observed_interfaces}")
        for port, (peer, gateway) in expected.items():
            adjacency, = discovery["interfaces"][port]["adjacencies"]
            require((adjacency["lsrId"], adjacency["transportAddress"], adjacency["sourceAddress"])
                    == (identities[peer], identities[peer], gateway),
                    f"{name}:{port}: unexpected discovery peer {adjacency}")
            pairs.add(frozenset((name, peer)))
        observed_sessions = [(row["neighborId"], row["addressFamily"], row["state"], row["transportAddress"])
                             for row in sessions["neighbors"]]
        require(len(observed_sessions) == len(expected)
                and set(observed_sessions) == {(identities[peer], "ipv4", "OPERATIONAL", identities[peer])
                                               for peer, _ in expected.values()},
                f"{name}: unexpected LDP sessions {observed_sessions}")
    require(len(pairs) == 6, f"Expected six unique IPv4 LDP peer pairs, found {len(pairs)}")


def label_number(value):
    if value == "imp-null":
        return IMPLICIT_NULL
    if value == "exp-null":
        return IPV4_EXPLICIT_NULL
    return int(value)


def linux_hops(entry, objects):
    if "dev" in entry:
        return [entry]
    if "nexthops" in entry:
        return [hop for nh in entry["nexthops"] for hop in linux_hops(nh, objects)]
    if "nhid" in entry:
        hop = objects[entry["nhid"]]
        if "group" in hop:
            return [nh for member in hop["group"] for nh in linux_hops({"nhid": member["id"]}, objects)]
        return [hop]
    return []


def verify_label_tables(routers, providers, wire, evidence, *, service_labels=None):
    snapshots = {}
    local_labels = {}
    flows = {}
    fecs = {device["loopback_ipv4"]: name for name, device in providers.items()}
    identities = {name: address(device["loopback_ipv4"]) for name, device in providers.items()}
    for name, node in routers.items():
        snapshot = {
            "lib": show(node, "show mpls ldp ipv4 binding"),
            "frr_lfib": show(node, "show mpls table"),
            "linux_lfib": json_ip(node, "-f", "mpls", "route", "show"),
            "isis_rib": show(node, "show ip route isis"),
            "linux_fib": json_ip(node, "-d", "-4", "route", "show", "table", "main"),
            "linux_nexthops": json_ip(node, "-d", "nexthop", "show"),
        }
        snapshots[name] = snapshot
        write_evidence(evidence, f"forwarding-{name}", snapshot)
        labels = {}
        for binding in snapshot["lib"]["bindings"]:
            fec = binding["prefix"]
            require(fec in fecs and binding["addressFamily"] == "ipv4",
                    f"{name}: out-of-scope LDP binding for {fec}")
            label = label_number(binding["localLabel"])
            require(labels.setdefault(fec, label) == label, f"{name}: conflicting local labels for {fec}")
        require(labels.keys() == fecs.keys(), f"{name}: missing provider loopback bindings")
        own = providers[name]["loopback_ipv4"]
        dynamic = {label for fec, label in labels.items() if fec != own}
        require(labels[own] == IMPLICIT_NULL and len(dynamic) == 5
                and all(FIRST_DYNAMIC_LABEL <= label < PLATFORM_LABELS for label in dynamic),
                f"{name}: unexpected local label allocations {labels}")
        local_labels[name] = labels

    for name, snapshot in snapshots.items():
        bindings = snapshot["lib"]["bindings"]
        linux_lfib = {int(route["dst"]): route for route in snapshot["linux_lfib"]}
        objects = {entry["id"]: entry for entry in snapshot["linux_nexthops"]}
        frr_lfib = snapshot["frr_lfib"]
        dynamic = {label for label in local_labels[name].values() if label >= FIRST_DYNAMIC_LABEL}
        vpn = set(service_labels.get(name, ())) if service_labels is not None else set()
        require(dynamic.isdisjoint(vpn), f"{name}: LDP and VPN label collision")
        expected = dynamic | vpn
        require(linux_lfib.keys() - {0, 2} == expected and {int(key) for key in frr_lfib} == expected,
                f"{name}: unexpected FRR or Linux LFIB labels")
        for route in snapshot["linux_fib"]:
            if any(hop.get("encap", {}).get("encap_type") == "mpls" for hop in linux_hops(route, objects)):
                require(route["dst"] != "default" and str(IPv4Network(route["dst"])) in fecs,
                        f"{name}: non-provider MPLS IPv4 forwarding entry {route}")
        for fec, destination in fecs.items():
            if destination == name:
                continue
            context = f"{name} to {fec}"
            rib = selected_route(snapshot["isis_rib"], fec)
            nexthop, = [hop for hop in rib["nexthops"] if hop.get("fib")]
            port, gateway = nexthop["interfaceName"], nexthop["ip"]
            peer, expected_gateway = wire[name][port]
            require(gateway == expected_gateway, f"{context}: IS-IS next hop differs from inventory")

            used, = [binding for binding in bindings if binding["prefix"] == fec and binding["inUse"] == 1]
            output = label_number(used["remoteLabel"])
            require(used["neighborId"] == identities[peer] and output == local_labels[peer][fec]
                    and nexthop.get("labels") == [output],
                    f"{context}: LIB, downstream local label, and IS-IS forwarding label disagree")

            ip_route, = [route for route in snapshot["linux_fib"] if route.get("protocol") == "isis"
                         and IPv4Network(route["dst"]) == IPv4Network(fec)]
            ip_hop, = linux_hops(ip_route, objects)
            encap = ip_hop.get("encap", ip_route.get("encap"))
            require((ip_hop.get("dev"), ip_hop.get("gateway")) == (port, gateway)
                    and (encap is None if output == IMPLICIT_NULL
                         else encap is not None and encap["encap_type"] == "mpls" and encap["dst"] == str(output)),
                    f"{context}: Linux IPv4 forwarding does not match the FRR next hop and push label")

            incoming = local_labels[name][fec]
            lsp = frr_lfib[str(incoming)]
            installed, = [hop for hop in lsp["nexthops"] if hop.get("installed")]
            require(lsp.get("installed") and lsp["inLabel"] == incoming
                    and (installed["type"], installed["interface"], installed["nexthop"], installed["outLabelStack"])
                    == ("LDP", port, gateway, [output]),
                    f"{context}: FRR LFIB differs from the selected LIB mapping")
            kernel_route = linux_lfib[incoming]
            mpls_hop, = linux_hops(kernel_route, objects)
            # iproute2 6.9 can display Zebra's RTPROT_LDP as its numeric value.
            require(str(kernel_route.get("protocol")) in {"193", "ldp"}
                    and (mpls_hop.get("dev"), mpls_hop.get("via", {}).get("host"), mpls_hop.get("to"))
                    == (port, gateway, None if output == IMPLICIT_NULL else str(output)),
                    f"{context}: Linux LFIB does not match the FRR swap or pop action")
            flows[name, destination] = (port, peer, output)
    return flows


def transport_paths(flows, backbone, path):
    links = [link["endpoints"] for link in backbone if link["backbone_path"] == path]
    paths = {}
    for source, target in PE_DIRECTIONS:
        ends = [tuple(pair) for pair in links] if source == "PE1" else [tuple(pair[::-1]) for pair in links[::-1]]
        hops = []
        for local, peer in ends:
            router = local["device"]
            port, next_router, label = flows[router, target]
            require((port, next_router) == (local["interface"], peer["device"]),
                    f"{router}: labeled forwarding to {target} leaves the expected {path} path")
            hops.append((router, port, label))
        require(all(label >= FIRST_DYNAMIC_LABEL for _, _, label in hops[:-1])
                and hops[-1][2] == IMPLICIT_NULL, f"{source} to {target}: expected push, swap, and PHP")
        paths[source, target] = hops
    return paths


def capture_paths(routers, providers, paths, evidence):
    for (near, far), hops in paths.items():
        captures = [(evidence / f"{near}-{far}-{router}-{port}.pcap",
                     () if label == IMPLICIT_NULL else (label,)) for router, port, label in hops]
        with ExitStack() as stack:
            for ((router, port, _), (file, _)) in zip(hops, captures):
                stack.enter_context(capture(routers[router], port, file))
            ping_loopbacks(routers, providers, [(near, far)], evidence / f"ping-{near}-{far}.txt")
        source, target = (address(providers[name]["loopback_ipv4"]) for name in (near, far))
        correlated = correlate_captures(captures, source, target)
        write_evidence(evidence, f"capture-{near}-{far}", {
            "source": source, "destination": target, "icmp_identifier_sequence": correlated,
            "egress": [{"router": router, "interface": port, "wire_stack": [] if label == IMPLICIT_NULL else [label]}
                       for router, port, label in hops],
        })


def test_ldp(nodes, devices, links, runtime):
    providers = provider_devices(devices)
    routers = {name: nodes[device["runtime_name"]] for name, device in providers.items()}
    backbone = backbone_links(links)
    wire = neighbors_on_wire(backbone)
    evidence = Path(mkdtemp(prefix="ldp-tests-", dir=runtime))
    print(f"LDP evidence directory: {evidence}", flush=True)
    verify_kernel_scope(nodes, devices, backbone, evidence)
    wait_for("IS-IS steady state", lambda: verify_steady_state(routers, providers, backbone, evidence))
    ping_loopbacks(routers, providers, permutations(routers, 2), evidence / "isis-loopbacks.txt")
    print("PASS shared IS-IS tests and 30 directed provider loopback pings", flush=True)
    wait_for("LDP sessions", lambda: verify_sessions(routers, providers, wire, evidence))
    print("PASS six unique operational LDP sessions and scoped IPv4 link discovery", flush=True)
    capture_blocker = None if which("tcpdump") and which("nsenter") else "host tcpdump and nsenter are required"

    def phase(path, name):
        nonlocal capture_blocker
        directory = evidence / name
        directory.mkdir()

        def check():
            verify_pe_paths(routers, providers, backbone, path, directory)
            flows = verify_label_tables(routers, providers, wire, directory)
            return transport_paths(flows, backbone, path)

        paths = wait_for(f"{name} MPLS transport", check)
        print(f"PASS {name} IS-IS, LIB, FRR MPLS and Linux FIB/LFIB forwarding", flush=True)
        if capture_blocker is None:
            try:
                capture_paths(routers, providers, paths, directory)
            except CaptureUnavailable as exc:
                capture_blocker = str(exc)
            else:
                print(f"PASS {name} packet captures confirm push, swap, and PHP in both directions", flush=True)
                return
        ping_loopbacks(routers, providers, PE_DIRECTIONS, directory / "ping.txt")

    phase("primary", "primary")
    with primary_link_fault(routers, backbone, lambda: phase("primary", "restored")):
        phase("alternate", "alternate")
    wait_for("restored LDP sessions", lambda: verify_sessions(routers, providers, wire, evidence / "restored"))
    print("PASS primary link and all six LDP peer pairs restored", flush=True)
    return capture_blocker


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("ldp",))
    parser.parse_args()
    try:
        local_docker()
        with locked():
            capture_blocker = test_ldp(*prepare_test("ldp"))
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        sys.exit(f"FAIL MPLS/LDP runtime validation: {exc}")
    if capture_blocker is not None:
        sys.exit(f"BLOCKED MPLS wire acceptance: {capture_blocker}")
