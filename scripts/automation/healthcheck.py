"""Evaluate a small profile-aware health check without claiming runtime acceptance."""

from ipaddress import IPv4Interface

from automation.collect_state import collect_node, protocols_for, resilience_status
from automation.manifest import DEPLOYMENT_MANIFEST, SNAPSHOT
from automation.profiles import BASE_DAEMONS, node_spec
from lab import FAULT_JOURNAL, deployment_inventory, network_name, owned, plan_interfaces, topology_path
from mpls_forwarding import neighbors_on_wire
from test_sr_mpls import parse_sr_database, verify_label_reservations
from validate_isis import backbone_links, provider_devices
from validate_l3vpn import opposite_pe


def expected_node(model, profile, canonical, interfaces):
    device = model.devices[canonical]
    variant = model.variants[model.profiles[profile][device["role"]]]
    mgmt = model.settings["management"]
    names = {"lo", mgmt["interface"], mgmt["vrf"]}
    addresses = {"lo": ["127.0.0.1/8"]}
    loopback = device.get("loopback_ipv4", device.get("probe_ipv4"))
    if loopback:
        addresses["lo"].append(loopback)
    vrfs = {mgmt["vrf"]: mgmt["table"]}
    for endpoint, _, vrf in interfaces:
        names.add(endpoint["interface"])
        addresses[endpoint["interface"]] = [endpoint["ipv4"]]
        if vrf:
            names.add(vrf)
            vrfs[vrf] = model.settings["tenant_vrfs"][vrf]
    daemons = [] if device["role"] == "test_host" else ["watchfrr", *BASE_DAEMONS, *variant["daemons"]]
    return variant, {"running": True, "image": model.runtime["frrouting"]["image"], "daemons": sorted(daemons),
                     "up_interfaces": sorted(names), "addresses": {port: sorted(values) for port, values in addresses.items()},
                     "vrfs": vrfs, "protocols": protocols_for(variant)}


def check_node(name, profile, model, interfaces, node, state, directory, network):
    variant, expected = expected_node(model, profile, name, interfaces)
    if node is None:
        return {"expected": expected, "observed": None, "checks": {
            "running": {"expected": True, "observed": False, "status": "FAIL"}}}
    observed = collect_node(node, variant, model.settings)
    checks = {}

    def check(key, want, have, matched=None, *, pending=False):
        passed = want == have if matched is None else matched
        checks[key] = {"expected": want, "observed": have, "status": "PASS" if passed else "FAIL"}
        if not passed:
            checks[key]["pending"] = pending

    for key in ("running", "image"):
        check(key, expected[key], observed[key])
    check("management_attachment", [network], observed["networks"])
    if state.get("schema") == 2:
        spec = node_spec(profile, model.devices[name], model.profiles, model.variants)
        binds = {}
        for binding in spec.get("binds", []):
            source, path, _ = binding.split(":")
            binds[path] = {"source": str(directory / SNAPSHOT / source), "read_only": True}
        check("read_only_mounts", binds, observed["mounts"])
    if not observed["running"]:
        return {"expected": expected, "observed": observed, "checks": checks}
    data = observed["state"]
    check("daemons", expected["daemons"], data.get("daemons"))
    links = data.get("interfaces", [])
    up = sorted(row["ifname"] for row in links if "UP" in row.get("flags", []))
    check("up_interfaces", expected["up_interfaces"], up)
    vrfs = {row["ifname"]: row["linkinfo"]["info_data"]["table"] for row in links
            if row.get("linkinfo", {}).get("info_kind") == "vrf"}
    check("vrfs", expected["vrfs"], vrfs)
    address = {row["ifname"]: sorted(f"{ip['local']}/{ip['prefixlen']}" for ip in row.get("addr_info", [])
                                    if ip["family"] == "inet")
               for row in data.get("addresses", [])}
    for port, values in expected["addresses"].items():
        check(f"ipv4_{port}", values, address.get(port))

    protocols = expected["protocols"]
    backbone = backbone_links(model.links)
    providers = provider_devices(model.devices)
    wire = neighbors_on_wire(backbone)
    peers = wire.get(name, {})
    if "isis" in protocols:
        raw = data.get("isis", {})
        ports = sorted(row["interface"] for area in raw.get("areas", []) for row in area.get("circuits", [])
                       if row.get("level") == 2 and row.get("state") == "Up")
        check("level_2_adjacencies", sorted(peers), ports, pending=len(ports) == len(set(ports)) and set(ports) <= peers.keys())
    if "ldp" in protocols:
        loopbacks = [str(IPv4Interface(providers[peer]["loopback_ipv4"]).ip) for peer, _ in peers.values()]
        sessions = sorted(row["neighborId"] for row in data.get("ldp_sessions", {}).get("neighbors", [])
                          if row.get("state") == "OPERATIONAL")
        check("ldp_sessions", sorted(loopbacks), sessions, pending=len(sessions) == len(set(sessions)) and set(sessions) <= set(loopbacks))
        fecs = sorted({row["prefix"] for row in data.get("ldp_bindings", {}).get("bindings", [])})
        expected_fecs = {device["loopback_ipv4"] for device in providers.values()}
        check("ldp_fecs", sorted(expected_fecs), fecs, pending=set(fecs) <= expected_fecs)
    if "vpn" in protocols:
        remote = opposite_pe(name)
        peer = str(IPv4Interface(providers[remote]["loopback_ipv4"]).ip)
        neighbors = data.get("bgp_vpnv4", {}).get("ipv4Vpn", {}).get("peers", {})
        check("vpnv4_peer", {peer: "Established"}, {ip: row.get("state") for ip, row in neighbors.items()},
              pending=neighbors.keys() <= {peer})
        for vrf in model.tenants:
            routes = sorted(model.sites[name, vrf].prefixes + model.sites[remote, vrf].prefixes)
            received = sorted(data.get(f"vpn_imports_{vrf}", {}).get("routes", {}))
            check(f"vpn_routes_{vrf}", routes, received, pending=set(received) <= set(routes))
    if "ldp" in protocols or "sr" in protocols:
        for key in ("zebra_lfib", "linux_lfib"):
            size = len(data[key]) if key in data else None
            check(key, "one or more entries", size, bool(size), pending=size == 0)
    if "sr" in protocols:
        try:
            pending_labels = not verify_label_reservations(data["sr_reservations"], model.sr, allow_incomplete=True)
        except (ValueError, KeyError, TypeError) as exc:
            check("sr_reservations", "matches the SR plan", str(exc))
        else:
            check("sr_reservations", "matches the SR plan",
                  "waiting for fixed IS-IS label blocks" if pending_labels else "matches the SR plan",
                  pending=pending_labels)

        try:
            parse_sr_database(data["sr_database"], providers, wire, model.sr)
        except (ValueError, KeyError, TypeError) as exc:
            # A smaller LSDB with the expected process and level can lag
            # interface readiness. Wrong process or level fails immediately.
            areas = data.get("sr_database", {}).get("areas", [])
            incomplete = "sr_database" in data and len(areas) <= 1 and (
                not areas or (areas[0]["area"]["name"] == model.runtime["protocols"]["isis_process"]
                              and len(areas[0]["levels"]) <= 1
                              and all(level["id"] == 2 and len(level["lsps"]) < len(providers)
                                      for level in areas[0]["levels"])))
            check("sr_database", "matches the SR plan", str(exc), pending=incomplete)
        else:
            check("sr_database", "matches the SR plan", "matches the SR plan")
    for key, error in observed["errors"].items():
        check(f"read_{key}", "available", error)
    return {"expected": expected, "observed": observed, "checks": checks}


def inspect_deployment(state):
    if not state:
        return {"status": "NOT RUN", "reason": "No deployment recorded", "runtime_acceptance": "NOT RUN"}
    runtime = topology_path(state).parent
    model = deployment_inventory(state)
    nodes, network = owned(state)
    name = network_name(state)
    members = sorted(node["Id"] for node in nodes.values())
    mgmt_ok = bool(network and network["Internal"] and network["Driver"] == "bridge"
                   and len(members) == len(model.devices)
                   and sorted((network.get("Containers") or {}).keys()) == members)
    profile = state["profile"]
    interfaces, _ = plan_interfaces(model.links, model.settings)
    observations = {canonical: check_node(canonical, profile, model, interfaces[canonical],
                                           nodes.get(device["runtime_name"]), state, runtime, name)
                    for canonical, device in model.devices.items()}
    pending = (runtime / FAULT_JOURNAL).exists()
    failures = [check for node in observations.values() for check in node["checks"].values()
                if check["status"] != "PASS"]
    structural = not mgmt_ok or pending or any(not check.get("pending") for check in failures)
    readiness = "INVALID" if structural else "PENDING" if failures else "READY"
    return {"status": "PASS" if readiness == "READY" else "FAIL", "readiness": readiness,
        "profile": profile, "deployment": state["token"],
        "snapshot_integrity": "PASS" if state.get("schema") == 2 else "NOT RUN",
        "manifest": str(runtime / DEPLOYMENT_MANIFEST) if state.get("schema") == 2 else None,
        "runtime_acceptance": "NOT RUN", "pending_recovery_journal": pending,
        "management": {"expected": name, "observed": network["Name"] if network else None,
                       "internal_owned_membership": mgmt_ok},
        "nodes": observations, "resilience": resilience_status(runtime)}
