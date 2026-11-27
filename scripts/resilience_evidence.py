"""Observe and verify routing, MPLS, and tenant isolation during a resilience trial."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from ipaddress import IPv4Network
import json
import os
import subprocess
from threading import Event, Thread
import time

from fault_injection import path_names, stamp
from mpls_capture import capture, echo_requests, correlate_captures, namespace_command
from mpls_forwarding import IMPLICIT_NULL, linux_hops, neighbors_on_wire
from test_isis import address, rib_nexthops, selected_route, write_evidence
from test_ldp import label_number
from test_l3vpn import (check_ingress_isolation, check_ping, verify_global_isolation,
                        verify_vpn_control, verify_vrf_routes)
from test_sr_mpls import verify_label_reservations, verify_no_ldp, verify_sr_lfib
from validate_isis import SR_PROFILE, backbone_links, provider_devices
from validate_l3vpn import PES, opposite_pe, read_services
from validate_sr_mpls import validate_plan
from validate_topology import ROOT, load, require


COMMAND_TIMEOUT = 10


class IsolationFailure(ValueError):
    """A trial failed to prove tenant or management isolation."""


def require_isolation(condition, message):
    if not condition:
        raise IsolationFailure(message)


def command(node, *args, decode=True, data=None):
    invocation = namespace_command(node, *args) if args[0] == "ip" and not decode else [
        "docker", "exec", node["Id"], *args]
    result = subprocess.run(invocation, check=True, capture_output=True,
                            text=True, input=data, timeout=COMMAND_TIMEOUT, env={**os.environ, "LC_ALL": "C"})
    return json.loads(result.stdout) if decode else result.stdout


def vty(node, text):
    return command(node, "vtysh", "-c", text + " json")


def ip(node, *args):
    return command(node, "ip", "-j", *args)


def routes_for(routes, prefix):
    return [row for row in routes if row.get("dst") not in (None, "default")
            and IPv4Network(row["dst"]) == IPv4Network(prefix)]


def storage(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


class Evidence:
    def __init__(self, profile, nodes, devices, links, settings, network, *, inventory=None):
        self.profile, self.nodes, self.devices, self.links = profile, nodes, devices, links
        self.settings, self.network = settings, network
        self.providers = provider_devices(devices)
        self.backbone = backbone_links(links)
        self.routers = {name: nodes[name] for name in self.providers}
        self.wire = neighbors_on_wire(self.backbone)
        self.tenants, self.sites = ((inventory.tenants, inventory.sites) if inventory
                                   else read_services(devices, links, settings))
        self.runtime_nodes = {device["runtime_name"]: nodes[name] for name, device in devices.items()}
        self.prefixes = {pe: self.providers[pe]["loopback_ipv4"] for pe in PES}
        self.sr = profile == SR_PROFILE
        self.plan = (inventory.sr if inventory else load(ROOT / "inventory/segment-routing.yml")) if self.sr else None
        self.sids = validate_plan(self.plan, self.providers) if self.sr else {}

    def adjacency(self, name, cut):
        return sorted(end["interface"] for link in self.backbone if link["id"] not in cut
                      for end in link["endpoints"] if end["device"] == name)

    def expected(self, path):
        names = path_names(self.backbone, path)
        metric = sum(link["isis_metric"] for link in self.backbone if link["backbone_path"] == path)
        expected = {}
        for names_in_order in (names, names[::-1]):
            if not names_in_order:
                continue
            far = names_in_order[-1]
            for name, peer in zip(names_in_order, names_in_order[1:]):
                port, gateway = next((port, gateway) for port, (neighbor, gateway) in self.wire[name].items()
                                     if neighbor == peer)
                expected[name, far] = (port, gateway, peer)
        return expected, metric

    def observe_node(self, name):
        node = self.routers[name]
        started = stamp()
        state, errors = {}, {}
        observed = {}

        def record(field, operation):
            begin = stamp()
            try:
                state[field] = operation()
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
                errors[field] = str(exc)
            observed[field] = {"started": begin, "finished": stamp()}

        def adjacency():
            neighbors = vty(node, "show isis neighbor")
            return sorted(row["interface"] for area in neighbors["areas"] for row in area["circuits"]
                          if row.get("state") == "Up" and row.get("level") == 2)

        def rib():
            rows = vty(node, "show ip route isis")
            return {pe: {"metric": item["metric"], "hops": sorted(rib_nexthops(item)), "labels":
                         [hop.get("labels") for hop in item["nexthops"] if hop.get("fib")]}
                    for pe, prefix in self.prefixes.items() for item in rows.get(prefix, [])
                    if item.get("selected") and item.get("installed") and item.get("protocol") == "isis"}

        def fib():
            rows = ip(node, "-d", "-4", "route", "show", "table", "main")
            objects = {row["id"]: row for row in ip(node, "-d", "nexthop", "show")}
            return {pe: [{**hop, "encap": hop.get("encap", row.get("encap"))}
                         for row in routes_for(rows, prefix) for hop in linux_hops(row, objects)]
                    for pe, prefix in self.prefixes.items() if pe != name}

        def lfib():
            objects = {row["id"]: row for row in ip(node, "-d", "nexthop", "show")}
            zebra = vty(node, "show mpls table")
            linux = ip(node, "-f", "mpls", "route", "show")
            labels = self.sids if self.sr else {
                pe: label_number(binding["localLabel"])
                for binding in vty(node, "show mpls ldp ipv4 binding").get("bindings", [])
                for pe, prefix in self.prefixes.items()
                if binding["prefix"] == prefix and label_number(binding["localLabel"]) >= 16}
            return {pe: {"label": label, "frr": zebra.get(str(label)),
                         "linux": [hop for row in routes_for_label(linux, label) for hop in linux_hops(row, objects)]}
                    for pe, label in labels.items() if pe in PES and pe != name}

        def bgp():
            summary = vty(node, "show bgp summary").get("ipv4Vpn", {}).get("peers", {})
            remote = address(self.prefixes[opposite_pe(name)])
            peer = summary.get(remote)
            require(peer is not None, f"{name}: VPNv4 neighbor absent")
            return {key: peer[key] for key in ("state", "pfxRcd", "pfxSnt",
                                              "connectionsEstablished", "connectionsDropped") if key in peer}

        record("adjacency", adjacency)
        record("rib", rib)
        record("fib", fib)
        record("lfib", lfib)
        if name in PES:
            record("bgp", bgp)
        if not self.sr:
            record("ldp", lambda: sorted((row["neighborId"], row["state"])
                                        for row in vty(node, "show mpls ldp neighbor").get("neighbors", [])))
        return {"started": started, "finished": stamp(), "state": state, "observed": observed, "errors": errors}

    def snapshot(self, directory):
        def router(name, node):
            result = {"lsdb": vty(node, "show isis database detail"),
                      "topology": vty(node, "show isis topology level-2"),
                      "neighbors": vty(node, "show isis neighbor"),
                      "rib": vty(node, "show ip route isis"),
                      "fib": ip(node, "-d", "-4", "route", "show", "table", "main"),
                      "frr_lfib": vty(node, "show mpls table"),
                      "linux_lfib": ip(node, "-f", "mpls", "route", "show"),
                      "objects": {row["id"]: row for row in ip(node, "-d", "nexthop", "show")}}
            if self.sr:
                verify_no_ldp(node, name, directory)
                result["sr_nodes"] = command(node, "vtysh", "-c", "show isis segment-routing node", decode=False)
                result["label_reservations"] = vty(node, "show debugging label-table")
                verify_label_reservations(result["label_reservations"], self.plan)
            else:
                result["ldp_neighbors"] = vty(node, "show mpls ldp neighbor")
                result["ldp_discovery"] = vty(node, "show mpls ldp ipv4 discovery detail")
                result["ldp_bindings"] = vty(node, "show mpls ldp ipv4 binding")
            if name in PES:
                result["bgp_summary"] = vty(node, "show bgp summary")
                result["bgp_neighbor"] = vty(node, f"show bgp neighbors {address(self.prefixes[opposite_pe(name)])}")
                result["vpn"] = command(node, "vtysh", "-c", "show bgp ipv4 vpn json detail")
                result["vrfs"] = {vrf: {"bgp": vty(node, f"show bgp vrf {vrf} ipv4 unicast"),
                                        "rib": vty(node, f"show ip route vrf {vrf}"),
                                        "fib": ip(node, "-d", "-4", "route", "show", "table", str(table))}
                                  for vrf, table in self.settings["tenant_vrfs"].items()}
            storage(directory / f"network-{name}.json", result)
            return result

        with ThreadPoolExecutor(max_workers=len(self.routers)) as pool:
            pending = {name: pool.submit(router, name, node) for name, node in self.routers.items()}
            return {name: future.result() for name, future in pending.items()}

    def transport(self, snapshots, path):
        expected, metric = self.expected(path)
        flows = {}
        for (name, far), (port, gateway, peer) in expected.items():
            snap = snapshots[name]
            target = self.prefixes[far]
            selected = selected_route(snap["rib"], target)
            require(rib_nexthops(selected) == {(port, gateway)}
                    and (name not in PES or selected["metric"] == metric),
                    f"{name}: wrong IS-IS route or metric toward {far}")
            kernel, = routes_for(snap["fib"], target)
            hop, = linux_hops(kernel, snap["objects"])
            require((hop.get("dev"), hop.get("gateway")) == (port, gateway), f"{name}: wrong Linux next hop to {far}")
            if self.sr:
                incoming = self.sids[far]
                outgoing = IMPLICIT_NULL if peer == far else incoming
                verify_sr_lfib(snap["frr_lfib"], {int(row["dst"]): row for row in snap["linux_lfib"]},
                               incoming, outgoing, port, gateway)
            else:
                bindings = [row for row in snap["ldp_bindings"].get("bindings", []) if row["prefix"] == target]
                used, = [row for row in bindings if row["inUse"] == 1]
                incoming, outgoing = label_number(used["localLabel"]), label_number(used["remoteLabel"])
                downstream = {label_number(row["localLabel"]) for row in
                              snapshots[peer]["ldp_bindings"]["bindings"] if row["prefix"] == target}
                require(used["neighborId"] == address(self.providers[peer]["loopback_ipv4"])
                        and downstream == {outgoing}, f"{name}: LDP binding to {far} differs from next hop")
                frr = snap["frr_lfib"][str(incoming)]
                entry, = [row for row in frr["nexthops"] if row.get("installed")]
                require(frr.get("installed") and (entry["type"], entry["interface"], entry["nexthop"], entry["outLabelStack"])
                        == ("LDP", port, gateway, [outgoing]), f"{name}: invalid LDP Zebra LFIB")
                lfib, = routes_for_label(snap["linux_lfib"], incoming)
                mpls, = linux_hops(lfib, snap["objects"])
                require(str(lfib.get("protocol")) in {"193", "ldp"}
                        and (mpls.get("dev"), mpls.get("via", {}).get("host"), mpls.get("to"))
                        == (port, gateway, None if outgoing == IMPLICIT_NULL else str(outgoing)),
                        f"{name}: invalid LDP Linux LFIB")
            require(selected["nexthops"] and [h.get("labels") for h in selected["nexthops"] if h.get("fib")] == [[outgoing]],
                    f"{name}: missing resolved transport label to {far}")
            encap = hop.get("encap", kernel.get("encap"))
            require(encap is None if outgoing == IMPLICIT_NULL
                    else encap is not None and (encap.get("encap_type"), encap.get("dst")) == ("mpls", str(outgoing)),
                    f"{name}: Linux FIB has the wrong push or PHP action")
            flows[name, far] = (port, peer, outgoing)
        return flows

    def verify_discovery(self, snaps, cut):
        for name, snap in snaps.items():
            live = {port: (peer, gateway) for port, (peer, gateway) in self.wire[name].items()
                    if port in self.adjacency(name, cut)}
            actual = {row["interface"] for area in snap["neighbors"]["areas"] for row in area["circuits"]
                      if row.get("state") == "Up" and row.get("level") == 2}
            require(actual == set(live), f"{name}: Level 2 adjacency set differs from the expected surviving links")
            if self.sr:
                require("SR-Nodes:" in snap["sr_nodes"], f"{name}: SR node table unavailable")
            else:
                discovered = snap["ldp_discovery"].get("interfaces", {})
                require(all(set(adjacency["lsrId"] for adjacency in discovered.get(port, {}).get("adjacencies", []))
                            == {address(self.providers[peer]["loopback_ipv4"])} for port, (peer, _) in live.items()),
                        f"{name}: LDP discovery missing on a surviving link")
                expected = {address(self.providers[peer]["loopback_ipv4"]) for peer, _ in live.values()}
                actual = {row["neighborId"] for row in snap["ldp_neighbors"].get("neighbors", [])
                          if row["state"] == "OPERATIONAL"}
                require(actual == expected, f"{name}: LDP sessions differ from the surviving link set")

    def verify_partitions(self, snaps):
        for pe in PES:
            snap = snaps[pe]
            far = opposite_pe(pe)
            target = self.prefixes[far]
            require(not any(row.get("installed") for row in snap["rib"].get(target, []))
                    and not routes_for(snap["fib"], target), f"{pe}: a route to {far} remains installed")
            labels = [self.sids[far]] if self.sr else [
                label_number(row["localLabel"]) for row in snap["ldp_bindings"].get("bindings", [])
                if row["prefix"] == target and label_number(row["localLabel"]) >= 16]
            require(all(not snap["frr_lfib"].get(str(label), {}).get("installed")
                        and not routes_for_label(snap["linux_lfib"], label) for label in labels),
                    f"{pe}: transport LFIB still installed to {far}")
            for vrf, state in snap["vrfs"].items():
                remote = self.sites[far, vrf]
                require(all(not routes_for(state["fib"], prefix) for prefix in remote.prefixes)
                        and all(not row.get("installed") for prefix in remote.prefixes
                                for row in state["rib"].get(prefix, [])),
                        f"{pe} {vrf}: partitioned VPN route remains installed")

    def verify_policy(self, snaps, directory):
        # A missing remote route is valid in a partition. A route from the other tenant is never valid.
        for pe in PES:
            snap = snaps[pe]
            owners = {policy["route_distinguishers"][origin]: (origin, vrf, policy["route_target"])
                      for vrf, policy in self.tenants.items() for origin in PES}
            by_rd = snap["vpn"].get("routes", {}).get("routeDistinguishers", {})
            for rd, prefixes in by_rd.items():
                require(rd in owners, f"{pe}: unexpected VPN RD {rd}")
                origin, vrf, rt = owners[rd]
                require(set(prefixes) <= set(self.sites[origin, vrf].prefixes), f"{pe}: VPN prefix imported under wrong RD")
                for route in prefixes.values():
                    for path in route["paths"]:
                        targets = {token for token in path.get("extendedCommunity", {}).get("string", "").split()
                                   if token.startswith("RT:")}
                        require(targets == {f"RT:{rt}"}, f"{pe}: unexpected VPN route target for {rd}")
            for vrf, state in snap["vrfs"].items():
                local, remote = self.sites[pe, vrf], self.sites[opposite_pe(pe), vrf]
                allowed = set(local.prefixes + remote.prefixes)
                require(set(state["bgp"].get("routes", {})) <= allowed, f"{pe} {vrf}: unexpected BGP route")
                require(all(str(IPv4Network(row["dst"])) in remote.prefixes for row in state["fib"]
                            if str(row.get("protocol")) in {"bgp", "186"}), f"{pe} {vrf}: incorrect kernel VPN import")
        verify_global_isolation(self.routers, self.links, self.sites, directory)
        self.verify_management(directory)

    def verify_management(self, directory):
        mgmt = self.settings["management"]
        subnet, = (row["Subnet"] for row in self.network["IPAM"]["Config"])
        for name, node in self.nodes.items():
            # Reinspect container attachments for all phases, including the partition.
            actual, = json.loads(subprocess.run(["docker", "container", "inspect", node["Id"]], check=True,
                                                capture_output=True, text=True, timeout=COMMAND_TIMEOUT).stdout)
            require(set(actual["NetworkSettings"]["Networks"]) == {self.network["Name"]},
                    f"{name}: unexpected management attachment")
            table = ip(node, "-4", "route", "show", "table", str(mgmt["table"]))
            main = ip(node, "-4", "route", "show", "table", "main")
            links = ip(node, "-d", "link", "show", "dev", mgmt["interface"])
            flags = command(node, "sysctl", "-n", f"net.ipv4.conf.{mgmt['interface']}.forwarding",
                            f"net.ipv4.conf.{mgmt['vrf']}.forwarding", decode=False).split()
            storage(directory / f"management-{name}.json", {"table": table, "main": main, "link": links, "forwarding": flags})
            interface, = links
            require(interface.get("master") == mgmt["vrf"] and flags == ["0", "0"]
                    and any(row.get("type") == "unreachable" and row["dst"] == "default" for row in table)
                    and all(row.get("dev") != mgmt["interface"] for row in main)
                    and any(row.get("type") == "prohibit" and row["dst"] == subnet for row in main)
                    and all(row.get("dev") in (None, mgmt["interface"]) for row in table),
                    f"{name}: management policy permits an alternative forwarding path")

    def phase(self, path, cut, directory, streams, journal, interval):
        directory.mkdir()
        snaps = self.snapshot(directory)
        try:
            self.verify_policy(snaps, directory)
        except ValueError as exc:
            raise IsolationFailure(str(exc)) from exc
        self.verify_discovery(snaps, cut)
        if path == "disconnected":
            self.verify_partitions(snaps)
            forwarding, labels = {}, {}
        else:
            labels = verify_vpn_control(self.routers, self.providers, self.tenants, self.sites, directory)
            if self.sr:
                for pe in PES:
                    verify_label_reservations(snaps[pe]["label_reservations"], self.plan,
                                              {labels[pe, vrf] for vrf in self.tenants})
            flows = self.transport(snaps, path)
            verify_vrf_routes(self.routers, self.runtime_nodes, self.devices, self.sites, self.settings,
                              labels, self.wire, flows, directory, self.profile)
            forwarding = flows
        self.prove_lan(path, forwarding, labels, streams, directory, interval)
        for (pe, vrf), site in self.sites.items():
            wrong = next(s for s in self.sites.values() if s.vrf != vrf and s.pe != pe)
            try:
                self.prove_negative(site, wrong, journal, directory)
                target = self.nodes["PE1"]["NetworkSettings"]["Networks"][self.network["Name"]]["IPAddress"]
                check_ping(self.nodes[site.host], site.host_ip, target, 2, 0,
                           directory / f"{site.host}-management-ping.txt")
            except ValueError as exc:
                raise IsolationFailure(str(exc)) from exc
        storage(directory / "isolation-result.json", {"status": "PASS", "path": path})

    @contextmanager
    def guard_access(self, streams, directory):
        # Keep the wrong-access guard running across the fault and restoration boundaries.
        captures = {}
        with ExitStack() as stack:
            for (pe, vrf), site in self.sites.items():
                filename = directory / f"trial-access-{pe}-{vrf}.pcap"
                stack.enter_context(capture(self.routers[pe], site.pe_port, filename, supervised=True))
                captures[pe, vrf] = filename
            yield
        for site in self.sites.values():
            far = opposite_pe(site.pe)
            wrong_vrf = next(vrf for vrf in self.tenants if vrf != site.vrf)
            for kind in ("lan", "unique"):
                stream = streams[f"{site.host}-{kind}"]
                matches = list(self.flow_packets(stream, captures[far, wrong_vrf]))
                require_isolation(not matches, f"{site.host}: {kind} request reached the wrong tenant")
        storage(directory / "continuous-isolation.json", {"status": "PASS", "pcaps": [
            path.name for path in captures.values()]})

    @staticmethod
    def flow_packets(stream, path):
        flow = stream.identity
        for ident, seq, stack in echo_requests(path, flow["source"], flow["target"],
                                               payload_prefix=bytes.fromhex(flow["nonce"])):
            if ident == flow["identifier"]:
                yield seq, stack

    def prove_lan(self, path, forwarding, labels, streams, directory, interval):
        capture_ports = {(site.pe, site.pe_port) for site in self.sites.values()}
        capture_ports.update((name, hop[0]) for (name, _), hop in forwarding.items())
        with ExitStack() as stack:
            pcaps = {}
            for name, port in sorted(capture_ports):
                filename = directory / f"lan-{name}-{port}.pcap"
                stack.enter_context(capture(self.routers[name], port, filename, supervised=True))
                pcaps[name, port] = filename
            time.sleep(max(0.5, 3 * interval))
        for (pe, vrf), site in self.sites.items():
            far = opposite_pe(pe)
            remote = self.sites[far, vrf]
            wrong = next(s for s in self.sites.values() if s.pe == far and s.vrf != vrf)
            stream = streams[f"{site.host}-lan"]
            identity = stream.identity["identifier"]
            def observed(name, port):
                return list(self.flow_packets(stream, pcaps[name, port]))

            require_isolation(not observed(far, wrong.pe_port),
                              f"{site.host}: overlapping LAN traffic reached wrong tenant")
            delivered = observed(far, remote.pe_port)
            if path == "disconnected":
                require(not delivered, f"{site.host}: LAN traffic crossed the partition")
                continue
            hops = [(far, remote.pe_port, ())]
            current = pe
            while current != far:
                port, peer, outgoing = forwarding[current, far]
                inner = labels[far, vrf]
                hops.append((current, port, (inner,) if outgoing == IMPLICIT_NULL else (outgoing, inner)))
                current = peer
            common = None
            for name, port, stack in hops:
                samples = observed(name, port)
                require(samples and all(value == stack for _, value in samples),
                        f"{site.host}: incorrect MPLS or access traffic at {name}:{port}")
                sequences = {seq for seq, _ in samples}
                common = sequences if common is None else sequences & common
            require(common, f"{site.host}: no identical Echo request was observed along the VPN path")
            storage(directory / f"{site.host}-stack.json", {"identifier": identity, "sequence": sorted(common),
                                                            "hops": hops, "profile": self.profile})

    def prove_negative(self, site, wrong, journal, directory):
        prefix = directory / f"{site.host}-isolation"
        ingress = prefix.with_suffix(".ingress.pcap")
        sent = prefix.with_suffix(".sent.pcap")
        target = prefix.with_suffix(".target.pcap")
        source_ip, target_ip = address(site.probe), address(wrong.probe)
        check_ingress_isolation(self.routers[site.pe], site, target_ip, prefix.with_suffix(".lookup.txt"))
        with journal.isolation_route(site, wrong), ExitStack() as stack:
            stack.enter_context(capture(self.nodes[site.host], site.host_port, sent, supervised=True))
            stack.enter_context(capture(self.routers[site.pe], site.pe_port, ingress, direction="in", supervised=True))
            stack.enter_context(capture(self.nodes[wrong.host], wrong.host_port, target, direction="in", supervised=True))
            check_ping(self.nodes[site.host], source_ip, target_ip, 3, 0, prefix.with_suffix(".ping.txt"))
        matched = correlate_captures([(sent, ()), (ingress, ())], source_ip, target_ip)
        require(len(matched) == 3 and not list(echo_requests(target, source_ip, target_ip)),
                f"{site.host}: isolation probe did not reach ingress or reached the other tenant")
        storage(prefix.with_suffix(".json"), {"identifier_sequence": matched, "target_deliveries": 0})


def routes_for_label(rows, label):
    return [row for row in rows if int(row["dst"]) == label]


class Poller:
    def __init__(self, evidence, interval, path):
        self.evidence, self.interval, self.path = evidence, interval, path
        self.frames = []
        self.stop = Event()
        self.error = None
        self.thread = Thread(target=self.run, name="routing-observer")

    def run(self):
        try:
            with self.path.open("w") as out, ThreadPoolExecutor(max_workers=len(self.evidence.routers)) as pool:
                while not self.stop.is_set():
                    started = stamp()
                    samples = dict(zip(self.evidence.routers, pool.map(self.evidence.observe_node, self.evidence.routers)))
                    frame = {"started": started, "finished": stamp(), "nodes": samples}
                    out.write(json.dumps(frame) + "\n")
                    out.flush()
                    self.frames.append(frame)
                    self.stop.wait(max(0, self.interval - (time.monotonic_ns() - started["mono_ns"]) / 1e9))
        except Exception as exc:
            self.error = exc

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()

    def latest(self):
        if self.error:
            raise self.error
        return self.frames[-1] if self.frames else None
