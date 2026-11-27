#!/usr/bin/env python3
"""Verify VPNv4 service routes, labeled forwarding, and tenant isolation."""

from argparse import ArgumentParser
from contextlib import ExitStack, contextmanager
from ipaddress import IPv4Network
from itertools import permutations
import json
import os
from pathlib import Path
import re
from shutil import which
import subprocess
import sys
from tempfile import mkdtemp

import yaml

from lab import inventory_root, json_ip, local_docker, locked, node_exec, prepare_test
from mpls_capture import (CaptureUnavailable, capture, correlate_captures, echo_requests,
                          namespace_command)
from mpls_forwarding import (FIRST_DYNAMIC_LABEL, IMPLICIT_NULL, linux_hops, neighbors_on_wire,
                             transport_paths, verify_kernel_scope)
from test_isis import (address, make_fault_journal, ping_loopbacks, primary_link_fault, show, verify_pe_paths,
                       verify_steady_state, wait_for, write_evidence)
from test_ldp import verify_label_tables, verify_sessions
from validate_isis import PLATFORM_LABELS, backbone_links, provider_devices
from validate_l3vpn import PES, VPN_PROFILE, opposite_pe, read_services, site_routes
from validate_topology import load, require


ICMP_COUNTS = re.compile(r"(\d+) packets transmitted, (\d+)(?: packets)? received")


def prefix(value):
    return str(IPv4Network(value))


def verify_vpn_control(routers, providers, tenants, sites, evidence):
    loopbacks = {pe: address(providers[pe]["loopback_ipv4"]) for pe in PES}
    expected_rds = {policy["route_distinguishers"][pe]: (pe, vrf)
                    for vrf, policy in tenants.items() for pe in PES}
    service_labels = {}
    for pe in PES:
        node = routers[pe]
        remote = opposite_pe(pe)
        summary = show(node, "show bgp summary")
        transport = show(node, f"show bgp neighbors {loopbacks[remote]}")
        rib = json.loads(node_exec(node, "vtysh", "-c", "show bgp ipv4 vpn json detail", capture=True))
        write_evidence(evidence, f"vpn-control-{pe}", {"summary": summary, "transport": transport, "vpnRib": rib})

        require(set(summary) == {"ipv4Vpn"}, f"{pe}: unexpected BGP address families {list(summary)}")
        neighbors = summary["ipv4Vpn"]["peers"]
        require(set(neighbors) == {loopbacks[remote]}, f"{pe}: unexpected iBGP peers {list(neighbors)}")
        neighbor = neighbors[loopbacks[remote]]
        require((neighbor["state"], neighbor["localAs"], neighbor["remoteAs"],
                 neighbor["pfxRcd"], neighbor["pfxSnt"]) == ("Established", 65000, 65000, 4, 4),
                f"{pe}: expected an established VPNv4 session with four routes each way")
        connection = transport[loopbacks[remote]]
        require((connection["hostLocal"], connection["hostForeign"]) == (loopbacks[pe], loopbacks[remote])
                and 179 in (connection["portLocal"], connection["portForeign"]),
                f"{pe}: expected the BGP TCP/179 session between provider loopbacks")

        by_rd = rib["routes"]["routeDistinguishers"]
        require(by_rd.keys() == expected_rds.keys(), f"{pe}: unexpected VPN RDs {list(by_rd)}")
        for rd, (origin, vrf) in expected_rds.items():
            routes = by_rd[rd]
            require(set(routes) == set(sites[origin, vrf].prefixes),
                    f"{pe}: unexpected VPN service routes under RD {rd}: {list(routes)}")
            for nlri, route in routes.items():
                path, = route["paths"]
                require(path.get("valid") and path.get("bestpath", {}).get("overall"),
                        f"{pe}: VPN path {rd} {nlri} is invalid or unselected")
                expected_peer = "0.0.0.0" if pe == origin else loopbacks[origin]
                require(path["peer"]["peerId"] == expected_peer
                        and {hop["ip"] for hop in path["nexthops"]} == {loopbacks[origin]},
                        f"{pe}: wrong peer or VPN next hop for {rd} {nlri}")
                targets = {token.removeprefix("RT:") for token in path["extendedCommunity"]["string"].split()
                           if token.startswith("RT:")}
                require(targets == {tenants[vrf]["route_target"]},
                        f"{pe}: wrong route targets for {rd} {nlri}: {targets}")
                label = path["remoteLabel"]
                require(FIRST_DYNAMIC_LABEL <= label < PLATFORM_LABELS and
                        service_labels.setdefault((origin, vrf), label) == label,
                        f"{pe}: inconsistent per-VRF service label for {rd} {nlri}")

    for pe in PES:
        require(len({service_labels[pe, vrf] for vrf in tenants}) == len(tenants),
                f"{pe}: overlapping local VPN service labels")
    return service_labels


def installed_route(routes, network, protocol):
    matches = [route for route in routes[network] if route["protocol"] == protocol
               and route.get("selected") and route.get("installed")]
    require(len(matches) == 1, f"{network}: expected one installed {protocol} route")
    return matches[0]


def verify_service_lfib(pe, vrf, label, frr_lfib, linux_lfib):
    entry = frr_lfib[str(label)]
    hop, = [hop for hop in entry["nexthops"] if hop.get("installed")]
    require(entry["inLabel"] == label and entry.get("installed") and
            (hop["type"], hop["interface"], hop["outLabelStack"]) == ("BGP", vrf, [IMPLICIT_NULL]),
            f"{pe}: FRR VPN label {label} does not pop into {vrf}")
    route, = [row for row in linux_lfib if int(row["dst"]) == label]
    require(route.get("dev") == vrf and str(route.get("protocol")) in {"bgp", "186"}
            and "to" not in route and "gateway" not in route and "via" not in route,
            f"{pe}: Linux VPN label {label} does not pop into {vrf}")


def verify_vrf_routes(routers, nodes, devices, sites, settings, service_labels, wire, flows, evidence, transport):
    for pe in PES:
        node = routers[pe]
        remote_pe = opposite_pe(pe)
        outgoing_port, first_router, outer = flows[pe, remote_pe]
        gateway = wire[pe][outgoing_port][1]
        require(wire[pe][outgoing_port][0] == first_router and outer >= FIRST_DYNAMIC_LABEL,
                f"{pe}: VPN traffic requires a resolved {transport} label")
        frr_lfib = show(node, "show mpls table")
        linux_lfib = json_ip(node, "-f", "mpls", "route", "show")
        objects = {entry["id"]: entry for entry in json_ip(node, "-d", "nexthop", "show")}
        write_evidence(evidence, f"vpn-labels-{pe}", {"frr": frr_lfib, "linux": linux_lfib})

        for (site_pe, vrf), site in sites.items():
            if pe != site_pe:
                continue
            remote = sites[remote_pe, vrf]
            pe_routes, ce_routes = site_routes(site, remote)
            expected_stack = [outer, service_labels[remote_pe, vrf]]
            bgp = show(node, f"show bgp vrf {vrf} ipv4 unicast")
            rib = show(node, f"show ip route vrf {vrf}")
            fib = json_ip(node, "-d", "-4", "route", "show", "table", str(settings["tenant_vrfs"][vrf]))
            ce_fib = json_ip(nodes[devices[site.ce]["runtime_name"]], "-4", "route", "show", "table", "main")
            write_evidence(evidence, f"vpn-vrf-{pe}-{vrf}", {"bgp": bgp, "zebra": rib, "linux": fib, "ce": ce_fib})
            verify_service_lfib(pe, vrf, service_labels[pe, vrf], frr_lfib, linux_lfib)

            allowed = set(site.prefixes + remote.prefixes)
            require(set(bgp["routes"]) == allowed, f"{pe} {vrf}: expected two local and two imported routes")
            imports = [entry for entry in fib if str(entry.get("protocol")) in {"bgp", "186"}]
            require(len(imports) == 2 and {prefix(entry["dst"]) for entry in imports} == set(remote.prefixes),
                    f"{pe} {vrf}: Linux imported routes differ from the tenant's two remote prefixes")
            # Accept only the inventory access subnet and its local/broadcast routes
            # in addition to the four service routes and the shared unreachable default.
            access = next(row["dst"] for row in fib if row.get("protocol") == "kernel"
                          and row.get("dev") == site.pe_port and row.get("scope") == "link")
            access_network = IPv4Network(access)
            require(access_network.prefixlen == 30 and IPv4Network(f"{site.pe_ip}/32").subnet_of(access_network)
                    and IPv4Network(f"{site.ce_ip}/32").subnet_of(access_network),
                    f"{pe} {vrf}: access network differs from PE–CE inventory")
            require(all((row.get("type") == "unreachable" if row["dst"] == "default"
                         else prefix(row["dst"]) in allowed
                         or (row.get("protocol") == "kernel" and
                             IPv4Network(row["dst"]).subnet_of(access_network))) for row in fib),
                    f"{pe} {vrf}: unexpected route or escape from unreachable default")
            for network, next_hop in pe_routes.items():
                installed_route(rib, network, "static")
                installed, = [route for route in fib if route["dst"] != "default"
                              and prefix(route["dst"]) == network]
                require((installed.get("dev"), installed.get("gateway")) == (site.pe_port, next_hop),
                        f"{pe} {vrf}: wrong local CE next hop for {network}")
            for entry in imports:
                network = prefix(entry["dst"])
                route = installed_route(rib, network, "bgp")
                hops = [hop for hop in route["nexthops"] if hop.get("fib") and not hop.get("recursive")]
                hop, = hops
                require((hop.get("interfaceName"), hop.get("ip"), hop.get("labels"))
                        == (outgoing_port, gateway, expected_stack),
                        f"{pe} {vrf}: Zebra did not resolve {network} over {transport} with the VPN label")
                linux, = linux_hops(entry, objects)
                encap = linux.get("encap", entry.get("encap", {}))
                require((linux.get("dev"), linux.get("gateway"), encap.get("encap_type"), encap.get("dst"))
                        == (outgoing_port, gateway, "mpls", "/".join(map(str, expected_stack))),
                        f"{pe} {vrf}: Linux did not install the expected transport and VPN stack for {network}")
            installed_ce = {prefix(row["dst"]): row.get("gateway") for row in ce_fib
                            if str(row.get("protocol")) in {"196", "static", "zstatic"}}
            require(installed_ce == ce_routes, f"{site.ce}: missing local or return static route")


def verify_global_isolation(routers, links, sites, evidence):
    excluded = {IPv4Network(network) for site in sites.values() for network in site.prefixes}
    excluded.update(IPv4Network(link["subnet_ipv4"]) for link in links if link["role"] == "pe_ce")
    for name, node in routers.items():
        rib = show(node, "show ip route")
        fib = json_ip(node, "-4", "route", "show", "table", "main")
        write_evidence(evidence, f"global-{name}", {"zebra": rib, "linux": fib})
        prefixes = set(rib) | {route["dst"] for route in fib}
        leaked = [item for item in prefixes
                  if item == "default" or any(IPv4Network(item).overlaps(network) for network in excluded)]
        require(not leaked, f"{name}: customer or default route in the global RIB/FIB: {leaked}")


def check_ping(node, source, target, count, replies, evidence, *, df=False):
    args = ["ping", "-4", "-n", "-q", "-I", source, "-c", str(count), "-i", "0.2", "-W", "2", "-w", "12"]
    if df:
        args.extend(("-M", "do", "-s", "1472"))
    args.append(target)
    command = namespace_command(node, *args) if df else ["docker", "exec", node["Id"], *args]
    result = subprocess.run(command, text=True, capture_output=True, timeout=15,
                            env={**os.environ, "LC_ALL": "C"})
    evidence.write_text(f"{source} -> {target}\n" + result.stdout + result.stderr)
    counts = ICMP_COUNTS.search(result.stdout)
    require(counts is not None and tuple(map(int, counts.groups())) == (count, replies)
            and result.returncode == (0 if replies else 1),
            f"{source} -> {target}: expected {count} transmitted and {replies} replies. See {evidence}")


def check_ingress_isolation(node, site, target, evidence):
    command = ("-4", "route", "get", target, "from", address(site.probe), "iif", site.pe_port)
    try:
        routes = json_ip(node, *command)
    except subprocess.CalledProcessError as exc:
        details = (exc.stderr or "").strip()
        evidence.write_text(details + "\n")
        require("Network is unreachable" in details or "No route to host" in details,
                f"{site.pe} {site.vrf}: unexpected error for blocked ingress lookup: {details}")
    else:
        write_evidence(evidence.parent, evidence.stem, routes)
        require(routes and all(route.get("type") == "unreachable" for route in routes),
                f"{site.pe} {site.vrf}: another tenant's probe has an ingress forwarding path")


@contextmanager
def temporary_ce_route(node, destination, gateway):
    selector = ("-4", "route", "show", "table", "main", "exact", destination)
    require(not json_ip(node, *selector), f"CE already has a route to isolation target {destination}")
    route = (destination, "via", gateway, "proto", "static")
    node_exec(node, "ip", "-4", "route", "add", *route)
    try:
        yield
    finally:
        node_exec(node, "ip", "-4", "route", "del", *route)
        require(not json_ip(node, *selector), f"Temporary CE route to {destination} was not removed")


def verify_vpn_trace(captures, wrong_port, source, target, count, *, df_size=None):
    matched = correlate_captures(captures, source, target, df_size=df_size)
    require(len(matched) == count, f"Expected all {count} VPN requests on the selected path")
    require(not list(echo_requests(wrong_port, source, target)),
            "Overlapping LAN traffic reached the wrong tenant access port")
    return matched


def check_service_data(nodes, routers, devices, sites, service_labels, paths, evidence, *,
                       capture_enabled, df_enabled, force_ingress, journal=None):
    for (pe, vrf), site in sites.items():
        remote_pe = opposite_pe(pe)
        remote = sites[remote_pe, vrf]
        wrong = next(other for other in sites.values() if other.pe == remote_pe and other.vrf != vrf)
        source_node = nodes[devices[site.host]["runtime_name"]]
        wrong_node = nodes[devices[wrong.host]["runtime_name"]]
        flow = evidence / site.host
        flow.mkdir(exist_ok=True)
        service_label = service_labels[remote_pe, vrf]
        hops = [(router, port, (service_label,) if label == IMPLICIT_NULL else (label, service_label))
                for router, port, label in paths[pe, remote_pe]]
        hops.append((remote_pe, remote.pe_port, ()))

        def check_lan(count, mode, df=False):
            captures = []
            with ExitStack() as stack:
                if capture_enabled:
                    for router, port, labels in hops:
                        path = flow / f"{mode}-{router}-{port}.pcap"
                        stack.enter_context(capture(routers[router], port, path))
                        captures.append((path, labels))
                    wrong_port = flow / f"{mode}-other-access.pcap"
                    stack.enter_context(capture(routers[remote_pe], wrong.pe_port, wrong_port))
                check_ping(source_node, site.host_ip, remote.host_ip, count, count, flow / f"{mode}.txt", df=df)
            if capture_enabled:
                matched = verify_vpn_trace(captures, wrong_port, site.host_ip, remote.host_ip, count,
                                           df_size=1500 if df else None)
                write_evidence(flow, f"{mode}-packets", {"echoes": matched, "hops": hops})

        check_lan(20, "lan")
        if df_enabled:
            check_lan(2, "df", df=True)
        check_ping(source_node, address(site.probe), address(remote.probe), 3, 3, flow / "same-tenant-probe.txt")
        check_ingress_isolation(routers[pe], site, address(wrong.probe), flow / "cross-tenant-ingress.txt")
        with ExitStack() as stack:
            if force_ingress:
                if journal is None:
                    ce = nodes[devices[site.ce]["runtime_name"]]
                    route = temporary_ce_route(ce, wrong.probe, site.pe_ip)
                else:
                    route = journal.isolation_route(site, wrong)
                stack.enter_context(route)
            if capture_enabled:
                sent = flow / "cross-tenant-sent.pcap"
                received = flow / "cross-tenant-target.pcap"
                stack.enter_context(capture(source_node, site.host_port, sent))
                stack.enter_context(capture(wrong_node, wrong.host_port, received, direction="in"))
                if force_ingress:
                    ingress = flow / "cross-tenant-pe-ingress.pcap"
                    stack.enter_context(capture(routers[pe], site.pe_port, ingress, direction="in"))
            check_ping(source_node, address(site.probe), address(wrong.probe), 20, 0, flow / "cross-tenant-probe.txt")
        if capture_enabled:
            source, target = address(site.probe), address(wrong.probe)
            require(len({(ident, seq) for ident, seq, stack in echo_requests(sent, source, target) if not stack}) == 20
                    and not list(echo_requests(received, source, target)),
                    f"{site.host}: cross-tenant probe transmission or target isolation was not verified")
            if force_ingress:
                matched = correlate_captures([(sent, ()), (ingress, ())], source, target)
                require(len(matched) == 20, f"{site.host}: cross-tenant requests did not reach the ingress PE")
                write_evidence(flow, "cross-tenant-ingress-packets", {"echoes": matched, "port": site.pe_port})


def run_vpn_tests(nodes, devices, links, runtime, *, transport, inspect_transport, verify_steady_transport,
                  force_ingress=False):
    inputs = inventory_root(runtime) / "inventory"
    settings = load(inputs / "addressing.yml")
    tenants, sites = read_services(devices, links, settings, document=load(inputs / "vpn-services.yml"))
    providers = provider_devices(devices)
    routers = {name: nodes[device["runtime_name"]] for name, device in providers.items()}
    backbone = backbone_links(links)
    wire = neighbors_on_wire(backbone)
    evidence = Path(mkdtemp(prefix="l3vpn-tests-", dir=runtime))
    print(f"L3VPN evidence directory: {evidence}", flush=True)
    canonical_nodes = {name: nodes[device["runtime_name"]] for name, device in devices.items()}
    journal = make_fault_journal(canonical_nodes, links, sites)

    verify_kernel_scope(nodes, devices, backbone, evidence)
    wait_for("IS-IS steady state", lambda: verify_steady_state(routers, providers, backbone, evidence))
    ping_loopbacks(routers, providers, permutations(routers, 2), evidence / "isis-loopbacks.txt")
    wait_for(f"{transport} readiness", lambda: verify_steady_transport(routers, providers, wire, evidence))
    print(f"PASS shared IS-IS and {transport} readiness checks and 30 sourced provider pings", flush=True)

    capture_blocker = None if which("tcpdump") and which("nsenter") else "host tcpdump and nsenter are required"
    df_enabled = bool(which("ping") and which("nsenter") and "iputils" in subprocess.run(
        ["ping", "-V"], text=True, capture_output=True, timeout=5).stdout)

    def phase(path, name):
        nonlocal capture_blocker
        directory = evidence / name
        directory.mkdir()

        def check():
            labels = verify_vpn_control(routers, providers, tenants, sites, directory)
            services = {pe: {labels[pe, vrf] for vrf in tenants} for pe in PES}
            flows = inspect_transport(routers, providers, wire, directory, path, services)
            verify_pe_paths(routers, providers, backbone, path, directory)
            paths = transport_paths(flows, backbone, path)
            verify_vrf_routes(routers, nodes, devices, sites, settings, labels, wire, flows, directory, transport)
            verify_global_isolation(routers, links, sites, directory)
            return labels, paths

        labels, paths = wait_for(f"{name} VPN control plane and MPLS forwarding", check)
        print(f"PASS {name} VPNv4, exact tenant routes, {transport} resolution, and service LFIB", flush=True)
        try:
            check_service_data(nodes, routers, devices, sites, labels, paths, directory,
                               capture_enabled=capture_blocker is None, df_enabled=df_enabled,
                               force_ingress=force_ingress, journal=journal)
        except CaptureUnavailable as exc:
            capture_blocker = str(exc)
            check_service_data(nodes, routers, devices, sites, labels, paths, directory,
                               capture_enabled=False, df_enabled=df_enabled, force_ingress=force_ingress, journal=journal)
        print(f"PASS {name} same-tenant LAN and probe pings and cross-tenant ping isolation", flush=True)
        if capture_blocker is None:
            print(f"PASS {name} two-label, PHP, correct access delivery, and cross-tenant capture checks", flush=True)
        if df_enabled:
            print(f"PASS {name} 1500-byte DF probes in all four directions", flush=True)

    phase("primary", "primary")
    with primary_link_fault(routers, backbone, lambda: phase("primary", "restored"), journal=journal):
        phase("alternate", "alternate")
    wait_for(f"restored {transport} readiness",
             lambda: verify_steady_transport(routers, providers, wire, evidence / "restored"))
    print(f"PASS primary link and {transport} forwarding restored", flush=True)
    return [message for message in (capture_blocker, None if df_enabled else "host iputils ping and nsenter are required for DF")
            if message is not None]


def test_l3vpn(nodes, devices, links, runtime):
    def inspect_ldp(routers, providers, wire, evidence, path, service_labels):
        return verify_label_tables(routers, providers, wire, evidence, service_labels=service_labels)

    return run_vpn_tests(nodes, devices, links, runtime, transport="LDP",
                         inspect_transport=inspect_ldp, verify_steady_transport=verify_sessions, force_ingress=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=(VPN_PROFILE,))
    parser.parse_args()
    try:
        local_docker()
        with locked():
            blockers = test_l3vpn(*prepare_test(VPN_PROFILE))
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        sys.exit(f"FAIL L3VPN runtime validation: {exc}")
    if blockers:
        sys.exit("BLOCKED L3VPN acceptance: " + ", ".join(blockers))
