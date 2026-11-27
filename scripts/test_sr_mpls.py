#!/usr/bin/env python3
"""Qualify IS-IS SR-MPLS transport and its IPv4 VPN service data plane."""

from argparse import ArgumentParser
from ipaddress import IPv4Network
import re
import subprocess
import sys

import yaml

from lab import inventory_root, json_ip, local_docker, locked, node_exec, prepare_test
from mpls_forwarding import IMPLICIT_NULL, linux_hops
from test_isis import selected_route, show, write_evidence
from test_l3vpn import run_vpn_tests
from validate_isis import PROCESS, SR_PROFILE, provider_devices
from validate_sr_mpls import bounds, validate_plan
from validate_topology import load, require


def verify_label_reservations(ledger, plan, service_labels=None, *, allow_incomplete=False):
    lower, upper = bounds(plan, "dynamic")
    block = ledger["dynamicBlock"]
    require((block["lowerBound"], block["upperBound"]) == (lower, upper),
            "Zebra dynamic allocation does not match the SR profile")
    chunks = sorted(ledger["chunks"], key=lambda chunk: chunk["start"])
    require(all(left["end"] < right["start"] for left, right in zip(chunks, chunks[1:])),
            "Overlapping Zebra label reservations")
    reserved = [(chunk["start"], chunk["end"]) for chunk in chunks
                if chunk["protocol"] == "isis" and not chunk["dynamic"]]
    expected = {bounds(plan, "srgb"), bounds(plan, "srlb")}
    complete = set(reserved) == expected
    require(complete or allow_incomplete and set(reserved) <= expected,
            "Zebra must reserve both fixed blocks for IS-IS")
    dynamic = [chunk for chunk in chunks if chunk["dynamic"]]
    require(len(reserved) + len(dynamic) == len(chunks) and
            all(chunk["protocol"] == "bgp" and lower <= chunk["start"] <= chunk["end"] <= upper
                for chunk in dynamic), "Unexpected Zebra label allocation or LDP label chunk")
    if service_labels is not None:
        require(bool(dynamic) == bool(service_labels) and
                all(any(chunk["start"] <= label <= chunk["end"] for chunk in dynamic)
                    for label in service_labels), "VPN service label outside its BGP allocation")
    return complete


def parse_sr_database(database, providers, wire, plan):
    system_ids = {device["isis_net"][8:-3].upper(): name for name, device in providers.items()}
    expected_neighbors = {name: {peer for peer, _ in ports.values()} for name, ports in wire.items()}
    area, = database["areas"]
    level, = area["levels"]
    require(area["area"]["name"] == PROCESS and level["id"] == 2, "Expected CORE Level 2 SR database")
    lsps = level["lsps"]
    require(len(lsps) == 6, "Expected six active SR router LSPs")

    def verify_block(lsp, block, key):
        start, end = bounds(plan, block)
        advertised = lsp[key]
        require((advertised["globalBlockBase"], advertised["globalBlockRange"]) == (start, end - start + 1),
                f"Unexpected advertised {block} parameters")

    adj_sids = {}
    for lsp in lsps:
        origin, suffix = lsp["lsp"]["id"].rsplit(".", 1)
        name = system_ids.get(origin.upper(), origin.upper())
        require(name in providers and name not in adj_sids and suffix == "00-00"
                and isinstance(lsp["holdtime"], int), f"Unexpected or expired SR LSP {lsp['lsp']['id']}")
        device = providers[name]
        verify_block(lsp, "srgb", "segmentRoutingGb")
        verify_block(lsp, "srlb", "segmentRoutingLb")
        require(lsp["segmentRoutingGb"]["ipv4"] and lsp["segmentRoutingAlgorithm"] == {"0": "SPF"},
                f"{name}: expected IPv4 SR and default SPF only")
        advertised = [(entry["ipReach"], sid) for entry in lsp.get("extIpReach", [])
                      for sid in entry.get("subtlvs", {}).get("sr", [])]
        (prefix, sid), = advertised
        require(prefix == device["loopback_ipv4"] and sid.get("index") == device["sr_prefix_sid_index"]
                and sid["alg"] == 0, f"{name}: incorrect loopback or Prefix-SID index")
        require(sid["flags"] == {"readvertised": False, "node": True, "noPHP": False,
                                 "explicitNull": False, "value": False, "local": False},
                f"{name}: expected a global index Node-SID with PHP")

        adjacency = {}
        for entry in lsp.get("extReach", []):
            sysid = entry["id"].upper().removesuffix(".00")
            peer = system_ids.get(sysid, sysid)
            require(peer in expected_neighbors[name] and peer not in adjacency,
                    f"{name}: unexpected SR adjacency {entry['id']}")
            adj, = entry["adjSid"]
            lower, upper = bounds(plan, "srlb")
            require(lower <= adj["sid"] <= upper and adj["flagV"] and adj["flagL"]
                    and not adj["flagF"] and not adj["flagB"],
                    f"{name}: wrong IPv4 adjacency label or flags on the link to {peer}")
            adjacency[peer] = adj["sid"]
        require(adjacency.keys() == expected_neighbors[name] and len(set(adjacency.values())) == len(adjacency),
                f"{name}: missing or overlapping local Adj-SIDs")
        adj_sids[name] = adjacency
    return adj_sids


def verify_no_ldp(node, name, evidence):
    daemons = node_exec(node, "cat", "/etc/frr/daemons", capture=True)
    running = node_exec(node, "vtysh", "-c", "show running-config", capture=True)
    ldp = node_exec(node, "sh", "-c", "pidof ldpd || :", capture=True)
    sockets = node_exec(
        node, "sh", "-ec",
        '''for table in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
            if [ -r "$table" ]; then
                awk 'FNR > 1 && ($2 ~ /:0286$/ || $3 ~ /:0286$/)' "$table"
            fi
        done''',
        capture=True,
    )
    write_evidence(evidence, f"no-ldp-{name}", {"daemons": daemons, "pid": ldp, "port646": sockets,
                                               "running": running})
    require("ldpd=no" in daemons.splitlines() and not ldp.strip() and not sockets.strip()
            and not re.search(r"^mpls ldp(?:\s|$)", running, re.M),
            f"{name}: LDP configuration, daemon, or discovery/session sockets are present")


def inspect_sr_database(node, name, providers, wire, plan, evidence, service_labels=None):
    ledger = show(node, "show debugging label-table")
    lsdb = show(node, "show isis database detail")
    sr_nodes = node_exec(node, "vtysh", "-c", "show isis segment-routing node", capture=True)
    write_evidence(evidence, f"sr-control-{name}", {"reservations": ledger, "database": lsdb, "srNodes": sr_nodes})
    verify_label_reservations(ledger, plan, service_labels)
    require("SR-Nodes:" in sr_nodes, f"{name}: FRR did not report the IS-IS SR node table")
    return parse_sr_database(lsdb, providers, wire, plan)


def verify_sr_lfib(frr, linux, incoming, outgoing, port, gateway):
    entry = frr[str(incoming)]
    hop, = [hop for hop in entry["nexthops"] if hop.get("installed")]
    require(entry["inLabel"] == incoming and entry.get("installed") and hop["type"] == "SR (IS-IS)"
            and hop.get("interface", port) == port and hop.get("nexthop") == gateway
            and hop["outLabelStack"] == [outgoing], f"Wrong FRR SR forwarding action for {incoming}")
    kernel = linux[incoming]
    require(str(kernel.get("protocol")) in {"isis", "187"} and
            (kernel.get("dev"), kernel.get("via", {}).get("host"), kernel.get("to"))
            == (port, gateway, None if outgoing == IMPLICIT_NULL else str(outgoing)),
            f"Wrong Linux SR forwarding action for {incoming}")


def verify_sr_forwarding(routers, providers, wire, evidence, path, services, plan, nominal):
    active = {
        name: {port: hop for port, hop in ports.items()
               if path != "alternate" or {name, hop[0]} != {"P1", "P2"}}
        for name, ports in wire.items()
    }
    flows = {}
    observed_sids = None
    for name, node in routers.items():
        verify_no_ldp(node, name, evidence)
        service_labels = services.get(name, set())
        adj_sids = inspect_sr_database(node, name, providers, active, plan, evidence, service_labels)
        if observed_sids is None:
            observed_sids = adj_sids
        require(adj_sids == observed_sids, f"{name}: Adj-SID advertisements differ between provider databases")
        rib = show(node, "show ip route isis")
        fib = json_ip(node, "-d", "-4", "route", "show", "table", "main")
        frr_lfib = show(node, "show mpls table")
        linux_lfib = json_ip(node, "-f", "mpls", "route", "show")
        objects = {entry["id"]: entry for entry in json_ip(node, "-d", "nexthop", "show")}
        write_evidence(evidence, f"sr-forwarding-{name}", {
            "isisRib": rib, "linuxFib": fib, "frrLfib": frr_lfib, "linuxLfib": linux_lfib, "nexthops": objects,
        })
        linux = {int(route["dst"]): route for route in linux_lfib}
        # A Node-SID with PHP has no local LFIB entry on its originating router.
        sid_labels = {label for remote, label in nominal.items() if remote != name}
        local_adj = set(adj_sids[name].values())
        expected = sid_labels | local_adj | service_labels
        require(len(expected) == len(sid_labels) + len(local_adj) + len(service_labels) and
                {int(key) for key in frr_lfib} == expected and linux.keys() - {0, 2} == expected,
                f"{name}: missing, unexpected, or colliding label entries")
        for route in fib:
            if any(hop.get("encap", {}).get("encap_type") == "mpls" for hop in linux_hops(route, objects)):
                require(str(route.get("protocol")) in {"isis", "187"} and any(
                    IPv4Network(route["dst"]) == IPv4Network(device["loopback_ipv4"])
                    for remote, device in providers.items() if remote != name),
                    f"{name}: encapsulation outside remote IS-IS loopbacks")
        for port, (peer, gateway) in active[name].items():
            verify_sr_lfib(frr_lfib, linux, adj_sids[name][peer], IMPLICIT_NULL, port, gateway)
        for destination, device in providers.items():
            if destination == name:
                continue
            prefix = device["loopback_ipv4"]
            route = selected_route(rib, prefix)
            nexthop, = [hop for hop in route["nexthops"] if hop.get("fib")]
            port, gateway = nexthop["interfaceName"], nexthop["ip"]
            peer, expected_gateway = active[name][port]
            output = IMPLICIT_NULL if peer == destination else nominal[destination]
            require(gateway == expected_gateway and nexthop["labels"] == [output],
                    f"{name} to {destination}: wrong SR Prefix-SID next hop or outgoing label")
            installed, = [row for row in fib if str(row.get("protocol")) in {"isis", "187"}
                          and IPv4Network(row["dst"]) == IPv4Network(prefix)]
            ip_hop, = linux_hops(installed, objects)
            encap = ip_hop.get("encap", installed.get("encap"))
            require((ip_hop.get("dev"), ip_hop.get("gateway")) == (port, gateway)
                    and (encap is None if output == IMPLICIT_NULL else
                         encap is not None and encap["encap_type"] == "mpls" and encap["dst"] == str(output)),
                    f"{name} to {destination}: Linux IPv4 route does not match SR push or PHP")
            verify_sr_lfib(frr_lfib, linux, nominal[destination], output, port, gateway)
            flows[name, destination] = (port, peer, output)
    return flows


def test_sr_mpls(nodes, devices, links, runtime):
    plan = load(inventory_root(runtime) / "inventory/segment-routing.yml")
    nominal = validate_plan(plan, provider_devices(devices))

    def verify_steady(routers, providers, wire, evidence):
        for name, node in routers.items():
            verify_no_ldp(node, name, evidence)
            inspect_sr_database(node, name, providers, wire, plan, evidence)

    def inspect_transport(routers, providers, wire, evidence, path, services):
        return verify_sr_forwarding(routers, providers, wire, evidence, path, services, plan, nominal)

    return run_vpn_tests(nodes, devices, links, runtime, transport="SR-MPLS", inspect_transport=inspect_transport,
                         verify_steady_transport=verify_steady, force_ingress=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=(SR_PROFILE,))
    parser.parse_args()
    try:
        local_docker()
        with locked():
            blockers = test_sr_mpls(*prepare_test(SR_PROFILE))
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        sys.exit(f"FAIL SR-MPLS runtime validation: {exc}")
    if blockers:
        sys.exit("BLOCKED SR-MPLS acceptance: " + ", ".join(blockers))
