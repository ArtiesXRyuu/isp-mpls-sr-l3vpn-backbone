#!/usr/bin/env python3
"""Check steady-state IS-IS forwarding and a reversible primary-link fault."""

from argparse import ArgumentParser
from contextlib import contextmanager
from ipaddress import IPv4Interface, IPv4Network
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from types import SimpleNamespace
import time

import yaml

from lab import json_ip, local_docker, locked, node_exec, prepare_test
from validate_isis import LOOPBACK_METRIC, PROCESS, backbone_links, provider_devices
from validate_topology import require


def address(cidr):
    return str(IPv4Interface(cidr).ip)


def show(node, command):
    return json.loads(node_exec(node, "vtysh", "-c", command + " json", capture=True))


def write_evidence(directory, name, data):
    (directory / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


def wait_for(description, check):
    deadline = time.monotonic() + 60
    while True:
        try:
            return check()
        except (ValueError, KeyError, subprocess.CalledProcessError) as exc:
            if time.monotonic() >= deadline:
                raise ValueError(f"{description}: {exc}") from exc
            time.sleep(1)


def ip_nexthops(node, route):
    """Read Linux nexthops whether carried inline or by nexthop ID."""
    if "dev" in route:
        return {(route["dev"], route.get("gateway"))}
    if "nexthops" in route:
        return {(hop["dev"], hop.get("gateway")) for hop in route["nexthops"]}
    if "nhid" in route:
        nh, = json_ip(node, "nexthop", "show", "id", str(route["nhid"]))
        if "group" in nh:
            return {hop for member in nh["group"] for hop in ip_nexthops(node, {"nhid": member["id"]})}
        return {(nh["dev"], nh.get("gateway"))}
    return set()


def selected_route(routes, prefix):
    selected = [route for route in routes.get(prefix, [])
                if route.get("selected") and route.get("installed") and route["protocol"] == "isis"]
    require(len(selected) == 1, f"{prefix}: expected one selected and installed IS-IS route, got {selected}")
    return selected[0]


def rib_nexthops(route):
    return {(hop.get("interfaceName"), hop.get("ip")) for hop in route["nexthops"] if hop.get("fib")}


def verify_steady_state(routers, providers, backbone, evidence):
    expected_adjacencies = {name: set() for name in routers}
    neighbor_hops = {name: set() for name in routers}
    advertised = {name: {device["loopback_ipv4"]: LOOPBACK_METRIC} for name, device in providers.items()}
    for link in backbone:
        ends = link["endpoints"]
        for local, peer in (ends, ends[::-1]):
            name = local["device"]
            expected_adjacencies[name].add((local["interface"], peer["device"], 2, "Up"))
            neighbor_hops[name].add((local["interface"], address(peer["ipv4"])))
            advertised[name][link["subnet_ipv4"]] = link["isis_metric"]
    allowed_prefixes = {prefix for prefixes in advertised.values() for prefix in prefixes}
    system_ids = {device["isis_net"][8:-3].upper(): name for name, device in providers.items()}

    def router_name(identity):
        return system_ids.get(identity.upper(), identity.upper())

    pairs = set()
    for name, node in routers.items():
        snapshot = {
            "neighbors": show(node, "show isis neighbor"),
            "database": show(node, "show isis database detail"),
            "topology": show(node, "show isis topology level-2"),
            "rib": show(node, "show ip route isis"),
            "fib": json_ip(node, "-4", "route", "show", "table", "main"),
        }
        write_evidence(evidence, f"steady-{name}", snapshot)

        areas = snapshot["neighbors"]["areas"]
        require([area["area"] for area in areas] == [PROCESS], f"{name}: expected one {PROCESS} process")
        circuits = areas[0]["circuits"]
        neighbors = [(row["interface"], router_name(row["adj"]), row["level"], row["state"])
                     for row in circuits if "adj" in row]
        require(len(neighbors) == len(set(neighbors)) and set(neighbors) == expected_adjacencies[name],
                f"{name}: unexpected neighbor records {neighbors}")
        pairs.update(frozenset((name, neighbor)) for _, neighbor, _, _ in neighbors)

        areas = snapshot["database"]["areas"]
        require([area["area"]["name"] for area in areas] == [PROCESS],
                f"{name}: expected one {PROCESS} link-state database")
        levels = areas[0]["levels"]
        require([level["id"] for level in levels] == [2], f"{name}: expected a Level 2 database")
        lsps = levels[0]["lsps"]
        require(len(lsps) == 6, f"{name}: expected six router LSPs")
        origins = set()
        for lsp in lsps:
            identity, suffix = lsp["lsp"]["id"].rsplit(".", 1)
            origin = router_name(identity)
            prefixes = {str(IPv4Network(entry["ipReach"], strict=False)): entry["ipReachMetric"]
                        for entry in lsp.get("extIpReach", [])}
            require(suffix == "00-00" and origin in advertised and isinstance(lsp["holdtime"], int),
                    f"{name}: unexpected or expired LSP {lsp['lsp']['id']}")
            require(prefixes == advertised[origin],
                    f"{name}: unexpected IPv4 prefixes or metrics in the {origin} LSP: {prefixes}")
            origins.add(origin)
        require(origins == routers.keys(), f"{name}: incomplete set of LSP origins {origins}")

        topology, = snapshot["topology"]
        paths = topology["level-2"]["ipv4-paths"]
        vertices = {router_name(row["vertex"]) for row in paths}
        require(topology["area"] == PROCESS and routers.keys() <= vertices,
                f"{name}: incomplete IPv4 Level 2 SPF tree")

        rib = snapshot["rib"]
        fib = snapshot["fib"]
        isis_fib = [route for route in fib if route.get("protocol") == "isis"]
        require(set(rib) <= allowed_prefixes and
                all(str(IPv4Network(route["dst"])) in allowed_prefixes for route in isis_fib),
                f"{name}: IS-IS RIB or FIB contains a non-provider prefix")
        for remote, device in providers.items():
            if remote == name:
                continue
            prefix = device["loopback_ipv4"]
            route = selected_route(rib, prefix)
            fib_routes = [entry for entry in isis_fib if IPv4Network(entry["dst"]) == IPv4Network(prefix)]
            require(len(fib_routes) == 1, f"{name}: expected one Linux IS-IS route to {prefix}")
            hops = rib_nexthops(route)
            require(hops and hops <= neighbor_hops[name] and hops == ip_nexthops(node, fib_routes[0]),
                    f"{name}: FRR and Linux disagree on backbone nexthops for {prefix}")
    require(len(pairs) == 6, f"Expected six unique Level 2 adjacencies, found {len(pairs)}")


def verify_pe_paths(routers, providers, backbone, path, evidence):
    routes = {}
    cost = sum(link["isis_metric"] for link in backbone if link["backbone_path"] == path) + LOOPBACK_METRIC
    for near, far in (("PE1", "PE2"), ("PE2", "PE1")):
        link = next(link for link in backbone if link["backbone_path"] == path
                    and any(end["device"] == near for end in link["endpoints"]))
        local, peer = sorted(link["endpoints"], key=lambda end: end["device"] != near)
        node = routers[near]
        prefix = providers[far]["loopback_ipv4"]
        source = address(providers[near]["loopback_ipv4"])
        rib = show(node, "show ip route isis")
        lookup = json_ip(node, "-4", "route", "get", address(prefix), "from", source)
        routes[near] = (rib, prefix, lookup, (local["interface"], address(peer["ipv4"])))
        write_evidence(evidence, f"path-{path}-{near}", {"prefix": prefix, "source": source,
                       "rib": rib.get(prefix, []), "lookup": lookup})
    for near, (rib, prefix, lookup, hop) in routes.items():
        route = selected_route(rib, prefix)
        require(route["metric"] == cost and rib_nexthops(route) == {hop}
                and len(lookup) == 1 and (lookup[0].get("dev"), lookup[0].get("gateway")) == hop,
                f"{near}: expected {path} path to {prefix} with metric {cost} via {hop}")


def ping_loopbacks(routers, providers, pairs, evidence_path):
    with evidence_path.open("w") as evidence:
        for near, far in pairs:
            source = address(providers[near]["loopback_ipv4"])
            target = address(providers[far]["loopback_ipv4"])
            evidence.write(f"{near} {source} -> {far} {target}\n")
            try:
                result = node_exec(routers[near], "ping", "-4", "-I", source, "-c", "2",
                                   "-W", "2", "-w", "4", target, capture=True)
            except subprocess.CalledProcessError as exc:
                evidence.write((exc.stdout or "") + (exc.stderr or ""))
                raise ValueError(f"{near}: source {source} could not ping {far} at {target}") from exc
            evidence.write(result)


def make_fault_journal(nodes, links, sites=None):
    from fault_injection import FaultJournal
    from lab import active
    from resilience_evidence import command

    state = active()
    require(state is not None, "Fault testing requires an active deployment")
    journal = FaultJournal(state, nodes, links, sites or {}, command)
    require(not journal.entries, "Recover the pending fault before testing")
    return journal


@contextmanager
def primary_link_fault(routers, backbone, check_restored, *, journal=None):
    from fault_injection import handle_signals

    fault = next(link for link in backbone if link["backbone_path"] == "primary"
                 and {end["device"] for end in link["endpoints"]} == {"P1", "P2"})
    endpoint = next(end for end in fault["endpoints"] if end["device"] == "P1")
    journal = make_fault_journal(routers, backbone) if journal is None else journal
    scenario = SimpleNamespace(kind="link", endpoints=(("P1", endpoint["interface"]),))
    with handle_signals():
        try:
            journal.inject(scenario)
            yield
        finally:
            journal.restore()
            check_restored()


def test_isis(nodes, devices, links, runtime):
    providers = provider_devices(devices)
    routers = {name: nodes[device["runtime_name"]] for name, device in providers.items()}
    backbone = backbone_links(links)
    evidence = Path(mkdtemp(prefix="isis-tests-", dir=runtime))
    print(f"IS-IS evidence directory: {evidence}", flush=True)
    wait_for("IS-IS steady state", lambda: verify_steady_state(routers, providers, backbone, evidence))
    print("PASS six unique Level 2 adjacencies, six LSDBs and SPF trees, "
          "provider-only prefixes, and matching FRR and Linux loopback routes", flush=True)
    ping_loopbacks(routers, providers, permutations(routers, 2), evidence / "steady-ping.txt")
    print("PASS all 30 directed source-loopback ping tests", flush=True)

    def check_path(path, phase):
        directory = evidence / phase
        directory.mkdir()
        wait_for(f"{phase} PE reachability", lambda: verify_pe_paths(routers, providers, backbone, path, directory))
        ping_loopbacks(routers, providers, (("PE1", "PE2"), ("PE2", "PE1")), directory / "ping.txt")

    check_path("primary", "primary")
    print("PASS both PE directions use the primary path", flush=True)
    with primary_link_fault(routers, backbone, lambda: check_path("primary", "restored")):
        check_path("alternate", "alternate")
        print("PASS both PE directions forward over the alternate path during the primary link fault", flush=True)
    print("PASS primary path restored and verified in both directions", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("isis",))
    parser.parse_args()
    try:
        local_docker()
        with locked():
            test_isis(*prepare_test("isis"))
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        sys.exit(f"FAIL IS-IS runtime validation: {exc}")
