#!/usr/bin/env python3
"""Run the lab through a local Docker daemon and Containerlab."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import contextmanager
import fcntl
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from uuid import uuid4

import yaml

from automation.manifest import (DEPLOYMENT_MANIFEST, SNAPSHOT, TOPOLOGY, deployment_metadata,
                                 digest, json_bytes, safe_path, verify_deployment, write_tree)
from automation.profiles import BASE_DAEMONS, BASE_NETWORK, HOST_GATEWAY, MPLS_NETWORK, runtime_settings
from validate_isis import backbone_ports, check_frr_parser, PROFILES, provider_devices
from validate_l3vpn import VPN_PROFILE
from validate_topology import LAB, ROOT, load, management_subnet, require



RUNTIME = ROOT / "runtime"
ACTIVE = RUNTIME / "active.json"
OWNER = "org.isp-mpls-sr-l3vpn.deployment"
FAULT_JOURNAL = "fault-recovery.json"


def run(*args, capture=False, data=None, env=None, timeout=None):
    return subprocess.run(args, check=True, text=True, cwd=ROOT, env=env,
                          input=data, capture_output=capture, timeout=timeout)


def output(*args):
    return run(*args, capture=True, timeout=30).stdout.strip()


def local_docker():
    endpoint = os.environ.get("DOCKER_HOST")
    if os.environ.get("DOCKER_CONTEXT") or not endpoint:
        endpoint = output("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    require(endpoint.startswith("unix:///"), "The lab requires a local Docker Unix socket")
    # Containerlab honors DOCKER_HOST but does not resolve Docker CLI contexts.
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = endpoint


def inspect_many(kind, ids):
    return json.loads(output("docker", kind, "inspect", *ids)) if ids else []


def docker_networks():
    ids = output("docker", "network", "ls", "-q", "--no-trunc").split()
    return inspect_many("network", ids)


def checked_management(settings, lab_networks):
    subnet = management_subnet(os.getenv("MGMT_SUBNET", settings["management"]["subnet_ipv4"]), lab_networks)
    host_routes = json.loads(output("ip", "-j", "-4", "route", "show", "table", "all"))
    host_addresses = json.loads(output("ip", "-j", "-4", "address", "show"))
    allocations = [(f"host route on {r.get('dev', 'no interface')}", r["dst"])
                   for r in host_routes if r.get("dst") not in (None, "default", "0.0.0.0/0")]
    allocations.extend((f"host interface {link['ifname']}", f"{a['local']}/{a['prefixlen']}")
                       for link in host_addresses for a in link.get("addr_info", []) if a["family"] == "inet")
    allocations.extend((f"Docker network {net['Name']}", pool["Subnet"])
                       for net in docker_networks() for pool in net["IPAM"].get("Config") or []
                       if pool.get("Subnet") and ":" not in pool["Subnet"])
    for source, candidate in allocations:
        existing = IPv4Network(candidate, strict=False)
        require(not subnet.overlaps(existing), f"Management subnet {subnet} overlaps {source} ({existing})")
    print(f"PASS management subnet {subnet} has no host, Docker, or lab overlap", flush=True)
    return str(subnet)


@contextmanager
def locked():
    RUNTIME.mkdir(exist_ok=True)
    require(not RUNTIME.is_symlink(), "The runtime directory must be inside this checkout")
    fd = os.open(RUNTIME / ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "w") as lock:
        entry = os.fstat(lock.fileno())
        require(stat.S_ISREG(entry.st_mode) and entry.st_nlink == 1, "The lab lock must be an ordinary file")
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def active(expected_profile=None):
    require(not ACTIVE.is_symlink(), "Invalid active deployment record")
    if not ACTIVE.exists():
        return None
    state = json.loads(ACTIVE.read_text(encoding="utf-8"))
    require(("schema" not in state and "manifest_sha256" not in state) or
            (state.get("schema") == 2 and re.fullmatch(r"[a-f0-9]{64}", state.get("manifest_sha256", ""))),
            "Invalid deployment record schema or manifest hash")
    require(re.fullmatch(r"[0-9a-f]{32}", state["token"]), "Invalid deployment token")
    # PART 02 deployment records predate profile selection.
    state.setdefault("profile", "base")
    require(state["profile"] in PROFILES, f"Unknown recorded profile {state['profile']}")
    require(expected_profile is None or expected_profile == state["profile"],
            f"Recorded deployment uses profile {state['profile']}, expected {expected_profile}")
    require(state["daemon"] == output("docker", "info", "--format", "{{.ID}}"),
            "Select the Docker daemon used to deploy this lab")
    return state


def topology_path(state):
    return RUNTIME / state["token"] / "topology.clab.yml"


def network_name(state):
    return f"{LAB}-mgmt-{state['token']}"


def containers(names):
    expected = {f"clab-{LAB}-{name}" for name in names}
    rows = output("docker", "ps", "-a", "--no-trunc", "--format", "{{.ID}} {{.Names}}").splitlines()
    ids = [container_id for container_id, name in (row.split(maxsplit=1) for row in rows) if name in expected]
    return inspect_many("container", ids)


def owned(state):
    nodes = {}
    for node in containers(state["nodes"]):
        labels = node["Config"]["Labels"] or {}
        name = labels.get("clab-node-name")
        require(labels.get(OWNER) == state["token"] and labels.get("containerlab") == LAB
                and labels.get("clab-topo-file") == str(topology_path(state))
                and name in state["nodes"] and node["Name"] == f"/clab-{LAB}-{name}",
                f"Container {node['Name']} does not belong to this deployment")
        nodes[name] = node
    networks = [net for net in docker_networks() if net["Name"] == network_name(state)]
    for net in networks:
        require((net["Labels"] or {}).get(OWNER) == state["token"],
                f"Network {net['Name']} does not belong to this deployment")
    require(len(networks) <= 1, "Ambiguous management network")
    return nodes, next(iter(networks), None)


def containerlab_binary():
    local = ROOT / "artifacts/setup/containerlab/containerlab"
    return os.getenv("CLAB_BIN") or (str(local) if local.is_file() else "containerlab")


def clab(state, action, *args):
    env = {**os.environ, "CLAB_LABDIR_BASE": str(topology_path(state).parent)}
    run(containerlab_binary(), action, "--runtime", "docker",
        "--topo", str(topology_path(state)), *args, env=env, timeout=240)


def plan_interfaces(links, settings):
    interfaces = defaultdict(list)
    gateways = {}
    for link in links:
        first, second = link["endpoints"]
        for endpoint in (first, second):
            node = endpoint["device"]
            vrf = link["context"] if link["role"] == "pe_ce" and node in ("PE1", "PE2") else None
            interfaces[node].append((endpoint, settings["mtu"][link["role"]], vrf))
        if link["role"] == "customer_lan":
            gateways[second["device"]] = (str(IPv4Interface(first["ipv4"]).ip), second["interface"])
    return interfaces, gateways


def node_exec(node, *args, capture=False, data=None):
    return run("docker", "exec", "-i", node["Id"], *args, capture=capture, data=data, timeout=30).stdout


def require_no_pending_recovery():
    require(not any(RUNTIME.glob(f"*/{FAULT_JOURNAL}")),
            "A fault recovery journal remains. Recover the recorded deployment before changing configurations.")


def inventory_root(runtime):
    path = safe_path(runtime, SNAPSHOT)
    return path if path.is_dir() else ROOT


def deployment_inventory(state):
    from automation.inventory_model import read_inventory

    require(state is not None, "No deployment recorded. Run make deploy for the required profile.")
    root = ROOT
    if state.get("schema") == 2:
        directory = topology_path(state).parent
        verify_deployment(directory, state)
        root = safe_path(directory, SNAPSHOT)
    return read_inventory(root)


def prepare_snapshot(state, files, topology, subnet):
    directory = topology_path(state).parent
    directory.mkdir()
    snapshot = safe_path(directory, SNAPSHOT)
    snapshot.mkdir()
    write_tree(snapshot, files, readonly=True)
    topology["mgmt"].update({"network": network_name(state), "ipv4-subnet": subnet})
    topology["topology"]["defaults"]["labels"] = {OWNER: state["token"]}
    for node in topology["topology"]["nodes"].values():
        if "binds" in node:
            binds = []
            for bind in node["binds"]:
                source, destination, mode = bind.split(":")
                binds.append(f"{safe_path(snapshot, source)}:{destination}:{mode}")
            node["binds"] = binds
    rendered = yaml.safe_dump(topology, sort_keys=False).encode("utf-8")
    metadata = deployment_metadata(ROOT, state, subnet, files, rendered)
    manifest = json_bytes(metadata)
    write_tree(directory, {TOPOLOGY: rendered, DEPLOYMENT_MANIFEST: manifest}, readonly=True)
    state["manifest_sha256"] = digest(manifest)
    verify_deployment(directory, state)
    pending = directory / "active.json"
    pending.write_bytes(json_bytes(state))
    pending.replace(ACTIVE)
    return snapshot


def deploy(*, profile, generator=None, token=None):
    from automation.generate_configs import Generator
    from automation.render_topology import parse_topology
    from automation.report import check_references

    require(active() is None, "A deployment is already recorded. Run make status or make destroy.")
    require_no_pending_recovery()
    generator = Generator() if generator is None else generator
    model = generator.model
    require(profile in model.profiles, f"Unknown profile {profile}")
    files = generator.builds[profile]
    topology = parse_topology(files[TOPOLOGY])
    devices, links, settings = model.devices, model.links, model.settings
    roles, variants = model.profiles[profile], model.variants
    mpls_ports = backbone_ports(links) if variants[roles["provider_core"]]["staged"] else {}
    names = list(topology["topology"]["nodes"])
    image = model.runtime["frrouting"]["image"]
    with generator.validated_references() as candidate:
        require(not check_references(generator), "Tracked configuration drift. Run make check-generated.")
        run("bash", str(ROOT / "scripts/preflight.sh"), env={**os.environ, "LAB_PYTHON": sys.executable})
        subnet = checked_management(settings, model.networks)
        require(not containers(names), "An existing container uses a lab node name")
        run("docker", "pull", image, timeout=180)
        check_frr_parser(image, {name: candidate / name for name in files if name.endswith(".conf")})

    token = uuid4().hex if token is None else token
    require(re.fullmatch(r"[0-9a-f]{32}", token), "Invalid requested deployment token")
    state = {"schema": 2, "token": token, "daemon": output("docker", "info", "--format", "{{.ID}}"),
             "nodes": names, "profile": profile}
    snapshot = prepare_snapshot(state, files, topology, subnet)

    try:
        run("docker", "network", "create", "--driver", "bridge", "--internal",
            "--subnet", subnet, "--label", f"{OWNER}={token}", network_name(state), timeout=30)
        clab(state, "deploy", "--skip-labdir-acl")
        nodes, _ = owned(state)
        require(len(nodes) == len(names), "Containerlab did not create all nodes")
        interfaces, gateways = plan_interfaces(links, settings)
        for canonical, device in devices.items():
            node = nodes[device["runtime_name"]]
            mgmt = settings["management"]
            args = ["0" if canonical in gateways else "1",
                    device.get("loopback_ipv4", device.get("probe_ipv4", "-")),
                    mgmt["interface"], mgmt["vrf"], str(mgmt["table"]), subnet]
            for endpoint, mtu, vrf in interfaces[canonical]:
                args.extend((endpoint["interface"], endpoint["ipv4"], str(mtu),
                             vrf or "-", str(settings["tenant_vrfs"].get(vrf, "-"))))
            node_exec(node, "sh", "-s", "--", *args, data=(snapshot / BASE_NETWORK).read_text(encoding="utf-8"))
            if canonical in gateways:
                node_exec(node, "sh", "-s", "--", *gateways[canonical],
                          data=(snapshot / HOST_GATEWAY).read_text(encoding="utf-8"))
            if canonical in mpls_ports:
                node_exec(node, "sh", "-s", "--", str(model.runtime["protocols"]["mpls_platform_labels"]), *mpls_ports[canonical],
                          data=(snapshot / MPLS_NETWORK).read_text(encoding="utf-8"))
        if profile == "isis":
            for canonical, device in provider_devices(devices).items():
                node = nodes[device["runtime_name"]]
                ready_router(node, canonical, "isisd", expected_version=model.runtime["frrouting"]["version"])
                # The image starts FRR before Containerlab and network.sh finish
                # configuring data links. Replay only isisd's integrated config.
                node_exec(node, "vtysh", "-d", "isisd", "-b")
        staged = {name: device for name, device in devices.items() if variants[roles[device["role"]]]["staged"]}
        for device in staged.values():
            node_exec(nodes[device["runtime_name"]], "touch", "/run/isp-mpls-ready")
        for canonical, device in staged.items():
            node = nodes[device["runtime_name"]]
            for daemon in (*BASE_DAEMONS, *variants[roles[device["role"]]]["daemons"]):
                ready_router(node, canonical, daemon, attempts=120,
                             expected_version=model.runtime["frrouting"]["version"])
            node_exec(node, "vtysh", "-b")
    except (ValueError, OSError, subprocess.SubprocessError):
        print("Deployment incomplete. Run make status and make destroy to inspect or clean owned resources.",
              file=sys.stderr)
        raise
    test = "l3vpn" if profile == VPN_PROFILE else profile
    print(f"Profile {profile} configured. Run make test-{test} to verify forwarding and isolation.")


def status(state):
    if state is None:
        print("No deployment recorded in this checkout.")
        return
    nodes, network = owned(state)
    print(f"Profile: {state['profile']}")
    for name in state["nodes"]:
        print(f"{name:9} {nodes[name]['State']['Status'] if name in nodes else 'missing'}")
    print(f"Management network: {network['Name'] if network else 'missing'}")
    print(f"Topology: {topology_path(state)}")
    journal = topology_path(state).with_name(FAULT_JOURNAL)
    if journal.exists():
        print(f"Pending fault recovery: {journal}. Run make recover-fault.")
    if state.get("schema") == 2:
        manifest = verify_deployment(topology_path(state).parent, state)
        print(f"PASS configuration snapshot integrity ({manifest['runtime_validation']} runtime acceptance)")
    else:
        print("Configuration snapshot integrity: NOT RUN (legacy deployment)")


def destroy(state):
    if state is None:
        print("No deployment recorded in this checkout.")
        return
    require(not topology_path(state).with_name(FAULT_JOURNAL).exists(),
            "Fault recovery is pending. Run make recover-fault before destroying the lab.")
    nodes, network = owned(state)
    if nodes:
        require(network is not None, "Management network is missing. Restore the Docker deployment context before cleanup.")
        if state.get("schema") == 2:
            verify_deployment(topology_path(state).parent, state)
        clab(state, "destroy", "--keep-mgmt-net", "--node-filter", ",".join(nodes))
    remaining, network = owned(state)
    require(not remaining, "Containerlab left containers behind. Correct the error and retry make destroy.")
    if network:
        # Docker refuses to delete networks still attached to any container.
        run("docker", "network", "rm", network["Id"], timeout=30)
    final_nodes, final_network = owned(state)
    require(not final_nodes and final_network is None,
            "Owned lab resources remain. Keep the deployment record and retry make destroy.")
    ACTIVE.unlink()
    print(f"Removed the {state['profile']} deployment. Generated files are retained in {topology_path(state).parent}.")


def json_ip(node, *args):
    return json.loads(node_exec(node, "ip", "-j", *args, capture=True))


def ip_addresses(node):
    return {
        interface["ifname"]: {f"{a['local']}/{a['prefixlen']}" for a in interface.get("addr_info", [])}
        for interface in json_ip(node, "-4", "address", "show")
    }


def ready_router(node, canonical, daemon="zebra", *, attempts=20, expected_version=None):
    if expected_version is None:
        expected_version = runtime_settings()["frrouting"]["version"]
    for _ in range(attempts):
        version = subprocess.run(["docker", "exec", node["Id"], "vtysh", "-d", daemon, "-c", "show version"],
                                 text=True, capture_output=True)
        if version.returncode == 0 and re.search(rf"FRRouting {re.escape(expected_version)}(?:[_\s]|$)", version.stdout):
            break
        time.sleep(0.5)
    else:
        raise ValueError(f"{canonical}: FRRouting {expected_version} {daemon} did not become ready: {version.stderr.strip()}")
    node_exec(node, "pidof", daemon, capture=True)


def validate_node(node, canonical, device, interfaces, gateway, settings, subnet, *,
                  expect_isis, expect_ldp, expect_bgp, frr_version):
    mgmt = settings["management"]
    links = {interface["ifname"]: interface for interface in json_ip(node, "-d", "link", "show")}
    addresses = ip_addresses(node)
    expected_vrfs = {mgmt["vrf"]: mgmt["table"]}
    expected_vrfs.update({vrf: settings["tenant_vrfs"][vrf] for _, _, vrf in interfaces if vrf})
    expected_names = {"lo", mgmt["interface"], *expected_vrfs, *(link["interface"] for link, _, _ in interfaces)}
    require(links.keys() == expected_names, f"{canonical}: unexpected interface set: {list(links)}")
    for name in expected_names:
        require("UP" in links[name]["flags"], f"{canonical}: {name} is down")
    for vrf, table in expected_vrfs.items():
        require(links[vrf]["linkinfo"].get("info_kind") == "vrf"
                and links[vrf]["linkinfo"]["info_data"]["table"] == table,
                f"{canonical}: wrong table on {vrf}")
        routes = json_ip(node, "-4", "route", "show", "table", str(table))
        require(any(r.get("type") == "unreachable" and r["dst"] == "default" for r in routes),
                f"{canonical}: {vrf} lacks a terminal unreachable default")
        expected_connected = {mgmt["interface"]} if vrf == mgmt["vrf"] else {
            ep["interface"] for ep, _, context in interfaces if context == vrf}
        # VPN routes are checked individually by test-l3vpn against the remote RT,
        # PE loopback, and the resolved MPLS stack.
        connected = {r["dev"] for r in routes if r.get("dev") and
                     not (expect_bgp and vrf in settings["tenant_vrfs"] and r.get("protocol") == "bgp")}
        require(connected == expected_connected, f"{canonical}: unexpected egress in {vrf}: {connected}")

    expected_loopbacks = {"127.0.0.1/8"}
    loopback = device.get("loopback_ipv4", device.get("probe_ipv4"))
    if loopback:
        expected_loopbacks.add(loopback)
    require(addresses["lo"] == expected_loopbacks, f"{canonical}: wrong loopback addresses")
    for endpoint, mtu, vrf in interfaces:
        port = endpoint["interface"]
        iface = links[port]
        require(iface.get("linkinfo", {}).get("info_kind") == "veth"
                and iface["mtu"] == mtu and iface.get("master") == vrf,
                f"{canonical}: wrong link kind, MTU, or VRF on {port}")
        require(addresses[port] == {endpoint["ipv4"]}, f"{canonical}: wrong IPv4 address on {port}")

    mport = mgmt["interface"]
    require(links[mport].get("master") == mgmt["vrf"] and len(addresses[mport]) == 1
            and IPv4Interface(next(iter(addresses[mport]))).network == subnet,
            f"{canonical}: management interface is outside its VRF or subnet")
    forwarding = node_exec(node, "sysctl", "-n", "net.ipv4.ip_forward",
                           f"net.ipv4.conf.{mport}.forwarding",
                           f"net.ipv4.conf.{mgmt['vrf']}.forwarding", capture=True).split()
    require(forwarding == ["0" if gateway else "1", "0", "0"], f"{canonical}: wrong IPv4 forwarding policy")
    routes = json_ip(node, "-4", "route", "show", "table", "main")
    require(all(r.get("dev") != mport for r in routes)
            and any(r["dst"] == str(subnet) and r.get("type") == "prohibit" for r in routes),
            f"{canonical}: missing management subnet protection in the main table")
    defaults = [(r.get("gateway"), r.get("dev")) for r in routes if r["dst"] == "default"]
    require(defaults == ([gateway] if gateway else []), f"{canonical}: unexpected main default route")
    require(not json_ip(node, "-6", "route", "show", "table", "main"),
            f"{canonical}: unexpected IPv6 forwarding path")
    bgpd = node_exec(node, "sh", "-c", "pidof bgpd || :", capture=True).strip()
    require(bool(bgpd) == expect_bgp, f"{canonical}: unexpected bgpd process state")
    isisd = node_exec(node, "sh", "-c", "pidof isisd || :", capture=True).strip()
    require(bool(isisd) == expect_isis, f"{canonical}: unexpected isisd process state")
    ldpd = node_exec(node, "sh", "-c", "pidof ldpd || :", capture=True).strip()
    require(bool(ldpd) == expect_ldp, f"{canonical}: unexpected ldpd process state")
    if gateway is None:
        ready_router(node, canonical, expected_version=frr_version)
    if expect_isis:
        for daemon in ("watchfrr", "mgmtd", "staticd"):
            node_exec(node, "pidof", daemon, capture=True)
        ready_router(node, canonical, "isisd", expected_version=frr_version)
    if expect_ldp:
        ready_router(node, canonical, "ldpd", expected_version=frr_version)
    if expect_bgp:
        ready_router(node, canonical, "bgpd", expected_version=frr_version)
    return links


def verify_link(link, nodes, device_links, devices):
    endpoints = link["endpoints"]
    for near, far in (endpoints, endpoints[::-1]):
        name, port = near["device"], near["interface"]
        node = nodes[devices[name]["runtime_name"]]
        peer_ip = str(IPv4Interface(far["ipv4"]).ip)
        local_link = device_links[name][port]
        peer_link = device_links[far["device"]][far["interface"]]
        probe_interface = local_link.get("master", port)
        try:
            node_exec(node, "ping", "-4", "-I", probe_interface, "-c", "2", "-W", "2", "-w", "4",
                      peer_ip, capture=True)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"{name}:{port}: ping to {peer_ip} failed: {exc.stdout.strip()}") from exc
        neighbors = json_ip(node, "-4", "neigh", "show", "to", peer_ip, "dev", port)
        require(any(n.get("lladdr") == peer_link["address"] for n in neighbors),
                f"{name}:{port}: resolved a different peer MAC for {peer_ip}")


def test_base_network(state, devices, links, settings):
    nodes, network = owned(state)
    require(len(nodes) == 14 and all(node["State"]["Running"] for node in nodes.values()),
            "Expected fourteen running lab nodes")
    require(network is not None and network["Internal"] and network["Driver"] == "bridge"
            and set(network.get("Containers") or {}) == {node["Id"] for node in nodes.values()},
            "Management network is missing, external, or has unexpected members")
    subnet = IPv4Network(load(topology_path(state))["mgmt"]["ipv4-subnet"])
    require({cfg["Subnet"] for cfg in network["IPAM"]["Config"]} == {str(subnet)},
            "Docker management subnet differs from the deployment")
    interfaces, gateways = plan_interfaces(links, settings)
    profile = state["profile"]
    from automation.profiles import read_profiles

    sources = inventory_root(topology_path(state).parent)
    profiles, variants = read_profiles(sources)
    frr_version = runtime_settings(sources)["frrouting"]["version"]
    device_links = {}
    for canonical, device in devices.items():
        node = nodes[device["runtime_name"]]
        attached = node["NetworkSettings"]["Networks"]
        require(set(attached) == {network["Name"]} and
                IPv4Address(attached[network["Name"]]["IPAddress"]) in subnet,
                f"{canonical}: unexpected Docker network attachment")
        daemons = variants[profiles[profile][device["role"]]]["daemons"]
        device_links[canonical] = validate_node(node, canonical, device, interfaces[canonical],
                                                gateways.get(canonical), settings, subnet,
                                                expect_isis="isisd" in daemons,
                                                expect_ldp="ldpd" in daemons, expect_bgp="bgpd" in daemons,
                                                frr_version=frr_version)
    macs = [device_links[end["device"]][end["interface"]]["address"]
            for link in links for end in link["endpoints"]]
    require(len(macs) == len(set(macs)) == 28, "Data interface MACs must be unique")
    for link in links:
        verify_link(link, nodes, device_links, devices)
    pe1_management = nodes["pe1"]["NetworkSettings"]["Networks"][network["Name"]]["IPAddress"]
    for canonical in gateways:
        node = nodes[devices[canonical]["runtime_name"]]
        node_exec(node, "ping", "-4", "-I", settings["management"]["vrf"],
                  "-c", "1", "-W", "2", pe1_management, capture=True)
        blocked = subprocess.run(
            ["docker", "exec", node["Id"], "ping", "-4", "-I", gateways[canonical][1],
             "-c", "1", "-W", "1", pe1_management], text=True, capture_output=True,
        )
        require(blocked.returncode == 1, f"{canonical}: management isolation probe did not fail as expected")
    print("PASS 14 running nodes, 28 interfaces, addressing, VRF/MTU/forwarding, management isolation, "
          "FRR version and daemon scope, and 28 directed neighbor probes with peer MAC checks", flush=True)
    return nodes


def prepare_test(profile):
    state = active(profile)
    require(state is not None, f"No deployment recorded. Run make deploy PROFILE={profile} first.")
    model = deployment_inventory(state)
    nodes = test_base_network(state, model.devices, model.links, model.settings)
    return nodes, model.devices, model.links, topology_path(state).parent


def check_docker_host():
    # The caller must have selected a local socket before asking Docker for server information.
    info = json.loads(run("docker", "info", "--format", "{{json .}}", capture=True, timeout=15).stdout)
    version = info["ServerVersion"]
    print(f"PASS local Docker Engine {version}", flush=True)
    require(not any("name=rootless" in item for item in info.get("SecurityOptions") or []),
            "rootless Docker does not qualify for this host-namespace Containerlab deployment")
    root = info["DockerRootDir"]
    require(root.startswith("/"), "Docker data root must be an absolute local path")
    available = shutil.disk_usage(root).free
    require(available >= 2 * 1024 ** 3, "Need 2 GiB of free space on the Docker data filesystem")
    print(f"PASS Docker data filesystem has {available // 1024} KiB available")


def main(action, profile):
    local_docker()
    if action == "check-docker":
        check_docker_host()
        return
    if action == "check-management":
        from automation.inventory_model import read_inventory

        model = read_inventory()
        checked_management(model.settings, model.networks)
        return
    with locked():
        if action == "deploy":
            deploy(profile=profile or "base")
        elif action in ("status", "destroy"):
            (status if action == "status" else destroy)(active(profile))
        else:
            require(profile in (None, "base"), "test-base requires profile base")
            prepare_test("base")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("deploy", "status", "destroy", "test-base", "check-management", "check-docker"))
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    try:
        main(args.action, args.profile)
    except ModuleNotFoundError as exc:
        sys.exit(f"FAIL missing {exc.name}. Install the pinned requirements in the selected Python environment.")
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        sys.exit(f"FAIL {exc}")
