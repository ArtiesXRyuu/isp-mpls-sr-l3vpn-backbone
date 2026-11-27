"""Shared MPLS forwarding and namespace checks for the LDP and SR profiles."""

from lab import node_exec
from test_isis import address, write_evidence
from validate_isis import PLATFORM_LABELS, backbone_ports
from validate_topology import require


PE_DIRECTIONS = (("PE1", "PE2"), ("PE2", "PE1"))
IMPLICIT_NULL = 3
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
    ports = backbone_ports(backbone)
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
