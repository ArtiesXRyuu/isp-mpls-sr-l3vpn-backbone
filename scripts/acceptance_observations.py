"""Recheck captured forwarding and probe measurements before sealing a release."""

from dataclasses import asdict
from ipaddress import IPv4Network
import json
import re

from automation.manifest import safe_path
from convergence_metrics import probe_metrics, probe_samples, stable_sequence
from mpls_capture import correlate_captures, echo_requests
from mpls_forwarding import IMPLICIT_NULL, linux_hops, neighbors_on_wire, transport_paths
from resilience_reports import trial_summary
from test_isis import rib_nexthops, selected_route
from validate_isis import PLATFORM_LABELS
from test_ldp import label_number
from test_l3vpn import verify_service_lfib
from test_sr_mpls import verify_sr_lfib
from traffic_probe import Parameters, flows_for
from validate_isis import backbone_links, provider_devices
from validate_l3vpn import PES, address, opposite_pe
from validate_sr_mpls import validate_plan
from validate_topology import require


def observation(directory, name):
    path = safe_path(directory, name)
    require(path.is_file(), f"Missing evidence: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def capture_path(directory, name):
    path = safe_path(directory, name)
    require(path.is_file(), f"Missing capture: {name}")
    return path


def transport_snapshot(directory, router, sr, campaign):
    if campaign:
        return observation(directory, f"network-{router}.json")
    if sr:
        raw = observation(directory, f"sr-forwarding-{router}.json")
        return {"rib": raw["isisRib"], "fib": raw["linuxFib"], "frr_lfib": raw["frrLfib"],
                "linux_lfib": raw["linuxLfib"], "objects": raw["nexthops"]}
    raw = observation(directory, f"forwarding-{router}.json")
    return {"rib": raw["isis_rib"], "fib": raw["linux_fib"], "ldp_bindings": raw["lib"],
            "frr_lfib": raw["frr_lfib"], "linux_lfib": raw["linux_lfib"],
            "objects": {row["id"]: row for row in raw["linux_nexthops"]}}


def observed_paths(directory, profile, path, model, *, campaign=False):
    sr = profile == "sr-mpls"
    providers = provider_devices(model.devices)
    backbone = backbone_links(model.links)
    wire = neighbors_on_wire(backbone)
    snapshots = {name: transport_snapshot(directory, name, sr, campaign) for name in providers}
    sids = validate_plan(model.sr, providers) if sr else {}
    flows = {}
    for link in backbone:
        if link["backbone_path"] != path:
            continue
        ends = link["endpoints"]
        for local, remote, far in ((*ends, "PE2"), (*reversed(ends), "PE1")):
            name, port, peer = local["device"], local["interface"], remote["device"]
            target = providers[far]["loopback_ipv4"]
            _, gateway = wire[name][port]
            snapshot = snapshots[name]
            route = selected_route(snapshot["rib"], target)
            hop, = [row for row in route["nexthops"] if row.get("fib")]
            require((hop["interfaceName"], hop["ip"]) == (port, gateway), "Unexpected transport route")
            objects = {int(key): val for key, val in snapshot["objects"].items()}
            fib, = [row for row in snapshot["fib"] if str(row.get("protocol")) in {"isis", "187"}
                    and IPv4Network(row["dst"]) == IPv4Network(target)]
            fib_hop, = linux_hops(fib, objects)
            require((fib_hop.get("dev"), fib_hop.get("gateway")) == (port, gateway), "Unexpected Linux transport next hop")
            if sr:
                outgoing = IMPLICIT_NULL if peer == far else sids[far]
                verify_sr_lfib(snapshot["frr_lfib"], {int(r["dst"]): r for r in snapshot["linux_lfib"]},
                               sids[far], outgoing, port, gateway)
            else:
                used, = [r for r in snapshot["ldp_bindings"]["bindings"] if r["prefix"] == target and r["inUse"] == 1]
                incoming, outgoing = label_number(used["localLabel"]), label_number(used["remoteLabel"])
                downstream = {label_number(r["localLabel"]) for r in snapshots[peer]["ldp_bindings"]["bindings"]
                              if r["prefix"] == target}
                require(used["neighborId"] == address(providers[peer]["loopback_ipv4"]) and downstream == {outgoing},
                        "Transport label differs from the downstream LDP binding")
                frr = snapshot["frr_lfib"][str(incoming)]
                selected, = [row for row in frr["nexthops"] if row.get("installed")]
                require(frr.get("installed") and (selected["type"], selected["interface"], selected["nexthop"],
                                                 selected["outLabelStack"]) == ("LDP", port, gateway, [outgoing]),
                        "LDP label differs from the Zebra LFIB")
                kernel, = [row for row in snapshot["linux_lfib"] if int(row["dst"]) == incoming]
                mpls, = linux_hops(kernel, objects)
                require((mpls["dev"], mpls.get("via", {}).get("host"), mpls.get("to"))
                        == (port, gateway, None if outgoing == IMPLICIT_NULL else str(outgoing)), "LDP Linux LFIB differs")
            require(hop["labels"] == [outgoing] and 0 <= outgoing < PLATFORM_LABELS, "Transport label differs from the RIB")
            encap = fib_hop.get("encap", fib.get("encap"))
            require(encap is None if outgoing == IMPLICIT_NULL else encap is not None
                    and encap.get("encap_type") == "mpls" and encap.get("dst") == str(outgoing),
                    "Unexpected Linux label push or PHP")
            flows[name, far] = port, peer, outgoing
    return transport_paths(flows, backbone, path)


def vpn_labels(directory, profile, model):
    rds = {policy["route_distinguishers"][pe]: (pe, vrf)
           for vrf, policy in model.tenants.items() for pe in PES}
    labels = {}
    for pe in PES:
        control = observation(directory, f"vpn-control-{pe}.json")
        rows = control["vpnRib"]["routes"]["routeDistinguishers"]
        require(rows.keys() == rds.keys(), f"{pe}: unexpected VPN RDs in evidence")
        for rd, (origin, vrf) in rds.items():
            require(set(rows[rd]) == set(model.sites[origin, vrf].prefixes), f"{pe}: wrong VPN prefix evidence")
            for route in rows[rd].values():
                path, = route["paths"]
                label = path["remoteLabel"]
                targets = {word.removeprefix("RT:") for word in path["extendedCommunity"]["string"].split()
                           if word.startswith("RT:")}
                lower = model.sr["dynamic"]["lower"] if profile == "sr-mpls" else 16
                require(type(label) is int and lower <= label < PLATFORM_LABELS and labels.setdefault((origin, vrf), label) == label
                        and targets == {model.tenants[vrf]["route_target"]} and path.get("valid")
                        and path.get("bestpath", {}).get("overall")
                        and {hop["ip"] for hop in path["nexthops"]} == {address(model.devices[origin]["loopback_ipv4"])},
                        f"{origin} {vrf}: inconsistent VPN service label, policy, or next hop")
    for pe in PES:
        raw = observation(directory, f"vpn-labels-{pe}.json")
        require(len({labels[pe, vrf] for vrf in model.tenants}) == len(model.tenants), "Overlapping VPN service labels")
        for vrf in model.tenants:
            verify_service_lfib(pe, vrf, labels[pe, vrf], raw["frr"], raw["linux"])
    return labels


def vpn_hops(path, remote, label):
    return [(router, port, (label,) if transport == IMPLICIT_NULL else (transport, label))
            for router, port, transport in path] + [(remote.pe, remote.pe_port, ())]


def no_delivery(path, source, target, **options):
    require(not list(echo_requests(path, source, target, **options)), f"{path.name}: unexpected packet delivery")


def ingress_trace(sent, ingress, target_capture, site, wrong, count):
    source, target = address(site.probe), address(wrong.probe)
    matched = correlate_captures([(sent, ()), (ingress, ())], source, target)
    for path in (sent, ingress):
        observed = {(ident, sequence) for ident, sequence, _ in echo_requests(path, source, target)}
        require(observed == set(matched), f"{path.name}: uncorrelated isolation probe")
    require(len(matched) == count, f"{site.host}: incomplete ingress packet evidence")
    no_delivery(target_capture, source, target)
    return matched


def check_isis_paths(directory, path, model):
    links = [link for link in backbone_links(model.links) if link["backbone_path"] == path]
    cost = sum(link["isis_metric"] for link in links) + model.runtime["protocols"]["isis_loopback_metric"]
    for near in PES:
        far = opposite_pe(near)
        ends = next(link["endpoints"] for link in links if near in {row["device"] for row in link["endpoints"]})
        local, peer = sorted(ends, key=lambda row: row["device"] != near)
        expected = (local["interface"], address(peer["ipv4"]))
        prefix = model.devices[far]["loopback_ipv4"]
        observed = observation(directory, f"path-{path}-{near}.json")
        route = selected_route({prefix: observed["rib"]}, prefix)
        lookup, = observed["lookup"]
        require(observed["prefix"] == prefix and observed["source"] == address(model.devices[near]["loopback_ipv4"])
                and route["metric"] == cost and rib_nexthops(route) == {expected}
                and (lookup.get("dev"), lookup.get("gateway")) == expected, f"{near}: wrong IS-IS path evidence")


def check_ldp_packets(directory, paths, model):
    for (near, far), hops in paths.items():
        source, target = (address(model.devices[name]["loopback_ipv4"]) for name in (near, far))
        expected = [{"router": router, "interface": port, "wire_stack": [] if label == IMPLICIT_NULL else [label]}
                    for router, port, label in hops]
        captures = [(capture_path(directory, f"{near}-{far}-{hop['router']}-{hop['interface']}.pcap"),
                     tuple(hop["wire_stack"])) for hop in expected]
        matched = correlate_captures(captures, source, target)
        require(len(matched) == 2 and observation(directory, f"capture-{near}-{far}.json") == {
            "source": source, "destination": target, "icmp_identifier_sequence": [list(key) for key in matched],
            "egress": expected}, "LDP report disagrees with captured forwarding")


def check_vpn_packets(directory, paths, labels, model):
    for (pe, vrf), site in model.sites.items():
        far = opposite_pe(pe)
        remote = model.sites[far, vrf]
        wrong, = [other for (edge, tenant), other in model.sites.items() if edge == far and tenant != vrf]
        root = safe_path(directory, site.host)
        hops = vpn_hops(paths[pe, far], remote, labels[far, vrf])
        for mode, count, size in (("lan", 20, None), ("df", 2, 1500)):
            captures = [(capture_path(root, f"{mode}-{router}-{port}.pcap"), stack) for router, port, stack in hops]
            matches = correlate_captures(captures, site.host_ip, remote.host_ip, df_size=size)
            require(len(matches) == count and observation(root, f"{mode}-packets.json") == {
                "echoes": [list(key) for key in matches], "hops": [[r, p, list(s)] for r, p, s in hops]},
                f"{site.host}: VPN report disagrees with captured forwarding")
            no_delivery(capture_path(root, f"{mode}-other-access.pcap"), site.host_ip, remote.host_ip)
        matches = ingress_trace(capture_path(root, "cross-tenant-sent.pcap"),
                                capture_path(root, "cross-tenant-pe-ingress.pcap"),
                                capture_path(root, "cross-tenant-target.pcap"), site, wrong, 20)
        require(observation(root, "cross-tenant-ingress-packets.json") == {
            "echoes": [list(key) for key in matches], "port": site.pe_port}, "VPN ingress report differs from capture")


def probe_events(directory, name):
    path = safe_path(directory, f"{name}.jsonl")
    previous, last_sent = -1, 0
    with path.open(encoding="utf-8") as stream:
        events = []
        for number, line in enumerate(stream):
            event = json.loads(line)
            kind = event["event"]
            instant = event["mono_ns"]
            require(line.endswith("\n") and type(instant) is int and instant >= previous, f"{name}: invalid probe clock")
            previous = instant
            ordinal = event.get("ordinal")
            if kind == "sent" and number > 0:
                last_sent += 1
                require(type(ordinal) is int and ordinal == last_sent, f"{name}: missing probe send")
            elif kind == "reply" and number > 0:
                require(type(ordinal) is int and 0 < ordinal <= last_sent, f"{name}: reply without matching send")
            else:
                require(number == 0 and kind == "ready", f"{name}: unexpected probe event")
            events.append(event)
    require(last_sent > 0, f"{name}: no raw probe events")
    return events


def trial_flows(directory, raw, model):
    flows = list(flows_for(model.sites))
    identities = raw["probe_identities"]
    require(identities.keys() == {flow.name for flow in flows}, "Wrong trial flow scope")
    nonces = set()
    for identifier, flow in enumerate(flows, 20000):
        identity = identities[flow.name]
        nonce = identity["nonce"]
        require(all(identity[key] == value for key, value in asdict(flow).items())
                and identity["identifier"] == identifier and re.fullmatch(r"[0-9a-f]{32}", nonce)
                and nonce not in nonces, f"{flow.name}: wrong probe identity")
        nonces.add(nonce)
    return {flow.name: probe_events(directory, flow.name) for flow in flows}


def validate_phase_metrics(raw, phase_name, streams, fault_path):
    params = Parameters(**raw["parameters"])
    phase = raw["phases"][phase_name]
    path = fault_path if phase_name == "fault" else "primary"
    operation = raw["operations"][phase_name]
    start = phase["start"]["mono_ns"]
    end = phase["end"]["mono_ns"]
    observed = phase["observed"]["mono_ns"]
    qualified = operation["qualified"]["mono_ns"]
    low, high = (raw[key]["mono_ns"] for key in ("started", "finished"))
    require(phase["path"] == path and phase["start"] == operation["initiated"]
            and low <= start <= operation["completed"]["mono_ns"] <= qualified <= end
            and end == start + int(params.recovery_window * 1e9)
            and end + params.probe_timeout * 1e9 <= observed <= high
            and phase["flows"].keys() == streams.keys(), "Invalid trial measurement window or scope")
    for name, events in streams.items():
        recomputed = probe_metrics(events, start, end, observed, params)
        require(phase["flows"][name] == recomputed and recomputed["sent"] >= params.stable_probes,
                f"{name}: reported metrics disagree with raw probes")
        samples, _ = probe_samples(events, params.probe_timeout)
        full = [sample for sample in samples if start <= sample[1] <= observed - params.probe_timeout * 1e9]
        if path == "disconnected":
            partition = [sample for sample in full if sample[1] >= qualified]
            require(len(partition) >= params.stable_probes and all(sample[2] is None for sample in partition),
                    f"{name}: incomplete or contradictory partition observations")
        else:
            scored = [sample for sample in full if sample[1] < end]
            require(all(stable_sequence(samples[-params.stable_probes:], params.stable_probes)[0] is not None
                        for samples in (scored, full)), f"{name}: stable service was not observed")


def check_campaign_packets(directory, raw, model, fault_path):
    for phase, path in (("baseline", "primary"), ("fault", fault_path), ("restored", "primary")):
        root = safe_path(directory, phase)
        paths = observed_paths(root, raw["profile"], path, model, campaign=True) if path != "disconnected" else {}
        labels = vpn_labels(root, raw["profile"], model) if paths else {}
        for (pe, vrf), site in model.sites.items():
            far = opposite_pe(pe)
            remote = model.sites[far, vrf]
            wrong, = [other for (edge, tenant), other in model.sites.items() if edge == far and tenant != vrf]
            prefix = f"{site.host}-isolation"
            matches = ingress_trace(*(capture_path(root, f"{prefix}.{kind}.pcap") for kind in ("sent", "ingress", "target")),
                                    site, wrong, 3)
            require(observation(root, f"{prefix}.json") == {
                "identifier_sequence": [list(key) for key in matches], "target_deliveries": 0}, "Wrong isolation summary")
            identity = raw["probe_identities"][f"{site.host}-lan"]
            nonce = bytes.fromhex(identity["nonce"])
            no_delivery(capture_path(root, f"lan-{far}-{wrong.pe_port}.pcap"), site.host_ip, remote.host_ip,
                        payload_prefix=nonce)
            if paths:
                hops = vpn_hops(paths[pe, far], remote, labels[far, vrf])
                pcaps = [(capture_path(root, f"lan-{r}-{p}.pcap"), stack) for r, p, stack in hops]
                matches = correlate_captures(pcaps, site.host_ip, remote.host_ip, payload_prefix=nonce)
                require(all(ident == identity["identifier"] for ident, _ in matches)
                        and observation(root, f"{site.host}-stack.json") == {
                            "identifier": identity["identifier"], "sequence": sorted(seq for _, seq in matches),
                            "hops": [[r, p, list(s)] for r, p, s in hops[-1:] + hops[:-1]], "profile": raw["profile"]},
                        f"{site.host}: captured campaign forwarding disagrees with summary")
            else:
                no_delivery(capture_path(root, f"lan-{far}-{remote.pe_port}.pcap"), site.host_ip, remote.host_ip,
                            payload_prefix=nonce)
    for flow in flows_for(model.sites):
        far = opposite_pe(next(site.pe for site in model.sites.values() if site.host == flow.host))
        wrong, = [tenant for edge, tenant in model.sites if edge == far and tenant != flow.tenant]
        identity = raw["probe_identities"][flow.name]
        no_delivery(capture_path(directory, f"trial-access-{far}-{wrong}.pcap"), flow.source, flow.target,
                    payload_prefix=bytes.fromhex(identity["nonce"]))


def check_trial_observations(directory, raw, summary, model, scenario):
    expected_scenario = json.loads(json.dumps({**asdict(scenario), "cut": sorted(scenario.cut)}))
    require(raw["scenario"] == expected_scenario, "Unexpected trial fault configuration")
    streams = trial_flows(directory, raw, model)
    for name in ("fault", "restore"):
        validate_phase_metrics(raw, name, streams, scenario.fault_path)
    require(trial_summary(raw) == summary, "Comparison summary disagrees with the verified trial")
    check_campaign_packets(directory, raw, model, scenario.fault_path)
