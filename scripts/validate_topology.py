#!/usr/bin/env python3
"""Validate the lab inventory and tracked topology reference."""

from collections import Counter, defaultdict
from ipaddress import IPv4Interface, IPv4Network
from itertools import combinations
from pathlib import Path
import re
import sys

import yaml


ROOT = Path(__file__).resolve().parents[1]
LAB = "isp-mpls-sr-l3vpn"


class UniqueKeys(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        require(all(key.tag != "tag:yaml.org,2002:merge" for key, _ in node.value),
                f"YAML merges are unsupported at {node.start_mark}")
        keys = [self.construct_object(key, deep=deep) for key, _ in node.value]
        require(all(isinstance(key, str) for key in keys), f"YAML keys must be strings at {node.start_mark}")
        require(len(set(keys)) == len(keys), f"Duplicate YAML key at {node.start_mark}")
        return super().construct_mapping(node, deep=deep)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    with path.open(encoding="utf-8") as source:
        return yaml.load(source, Loader=UniqueKeys)


def management_subnet(text, networks):
    subnet = IPv4Network(text)
    private_blocks = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    require(subnet.prefixlen <= 27 and any(subnet.subnet_of(IPv4Network(b)) for b in private_blocks),
            "Management subnet must be RFC 1918 with at least 30 usable addresses")
    for network in networks:
        require(not subnet.overlaps(network), f"Management subnet {subnet} overlaps lab allocation {network}")
    return subnet


def validate_design(inventory, links, settings):
    devices = inventory["devices"]
    expected_roles = {device: role for role, names in {
        "provider_edge": ("PE1", "PE2"), "provider_core": ("P1", "P2", "P3", "P4"),
        "customer_edge": ("CE-A1", "CE-A2", "CE-B1", "CE-B2"),
        "test_host": ("HOST-A1", "HOST-A2", "HOST-B1", "HOST-B2"),
    }.items() for device in names}
    require(inventory["provider_asn"] == 65000, "Provider AS must be 65000")
    require({n: v["role"] for n, v in devices.items()} == expected_roles,
            "Expected fourteen devices with their PART 01 roles")
    require(all(v["runtime_name"] == k.lower() for k, v in devices.items()),
            "Runtime names must be the lowercase canonical names")
    require(settings["tenant_vrfs"] == {"tenant-a": 1001, "tenant-b": 1002},
            "Unexpected tenant VRF table")
    require((settings["management"]["interface"], settings["management"]["vrf"],
             settings["management"]["table"]) == ("eth0", "management", 1000),
            "Management must use eth0 in the separate management VRF")
    mtu = settings["mtu"]
    require(mtu["backbone"] >= 1600 and mtu["pe_ce"] == mtu["customer_lan"] == 1500,
            "Unexpected interface MTU")

    paths = {
        "primary": ("PE1", "P1", "P2", "PE2"), "alternate": ("PE1", "P3", "P4", "PE2"),
    }
    expected_wires = {
        ((a, f"eth{port if index == 0 else 2}"), (b, f"eth{port if index == 2 else 1}")):
        ("backbone", "provider", path)
        for port, (path, nodes) in enumerate(paths.items(), 1)
        for index, (a, b) in enumerate(zip(nodes, nodes[1:]))
    }
    for tenant, port in (("A", "eth3"), ("B", "eth4")):
        for site in (1, 2):
            ce, host = f"CE-{tenant}{site}", f"HOST-{tenant}{site}"
            context = f"tenant-{tenant.lower()}"
            expected_wires[((f"PE{site}", port), (ce, "eth1"))] = ("pe_ce", context, None)
            expected_wires[((ce, "eth2"), (host, "eth1"))] = ("customer_lan", context, None)

    require(len(links) == len({link["id"] for link in links}) == 14, "Expected fourteen unique link IDs")
    endpoints = set()
    rendered_links = []
    allocations = defaultdict(dict)
    for link in links:
        pair = link["endpoints"]
        require(len(pair) == 2, f"{link['id']}: expected two endpoints")
        wire = tuple((end["device"], end["interface"]) for end in pair)
        require(wire in expected_wires, f"{link['id']}: unexpected device/interface mapping {wire}")
        role, context, path = expected_wires[wire]
        require((link["role"], link["context"], link.get("backbone_path")) == (role, context, path),
                f"{link['id']}: unexpected role, context, or backbone path")
        require(endpoints.isdisjoint(wire), f"{link['id']}: duplicate interface endpoint")
        endpoints.update(wire)

        subnet = IPv4Network(link["subnet_ipv4"])
        prefix = {"backbone": 31, "pe_ce": 30, "customer_lan": 24}[role]
        values = tuple(IPv4Interface(end["ipv4"]) for end in pair)
        require(subnet.prefixlen == prefix and values[0].ip != values[1].ip
                and all(value.network == subnet and value.ip in subnet.hosts() for value in values),
                f"{link['id']}: invalid endpoint addressing")
        require(not any(subnet.overlaps(net) for net in allocations[context]),
                f"{link['id']}: conflicting subnet in {context}")
        allocations[context][subnet] = values
        rendered_links.append({"endpoints": [f"{devices[node]['runtime_name']}:{port}" for node, port in wire]})

    require(len(endpoints) == 28, "Expected twenty-eight unique interface endpoints")
    require(allocations["tenant-a"] == allocations["tenant-b"] and len(allocations["tenant-a"]) == 4,
            "Expected all four customer link networks and addresses to overlap exactly across tenants")
    require(not any(a.overlaps(b) for a in allocations["provider"] for b in allocations["tenant-a"]),
            "The provider and tenant pools must be disjoint")

    loopbacks = []
    for name, device in devices.items():
        addr_key = {"provider_edge": "loopback_ipv4", "provider_core": "loopback_ipv4",
                    "test_host": "probe_ipv4"}.get(device["role"])
        if addr_key:
            address = IPv4Network(device[addr_key])
            require(address.prefixlen == 32, f"{name}: expected a /32 loopback")
            loopbacks.append(address)
    require(len(set(loopbacks)) == len(loopbacks) == 10, "Provider loopbacks and host probes must be unique")
    lab_networks = [*loopbacks, *allocations["provider"], *allocations["tenant-a"]]
    require(not any(a.overlaps(b) for a, b in combinations(lab_networks, 2)),
            "Unexpected subnet overlap outside matching tenant links")
    management_subnet(settings["management"]["subnet_ipv4"], lab_networks)

    return lab_networks, rendered_links


def validate_reference_topology(topology, devices, rendered_links, image):
    config = topology["topology"]
    require(set(topology) == {"name", "mgmt", "topology"} and topology["name"] == LAB
            and topology["mgmt"] == {"network": f"{LAB}-mgmt", "external-access": False},
            "Unexpected lab name or management definition")
    defaults = config["defaults"]
    require(set(config) == {"defaults", "nodes", "links"}
            and set(defaults) == {"kind", "image", "image-pull-policy", "restart-policy"}
            and defaults["kind"] == "linux" and defaults["restart-policy"] == "no"
            and defaults["image-pull-policy"] == "IfNotPresent"
            and defaults["image"] == image,
            "Expected the pinned FRRouting Linux node defaults")
    require(set(config["nodes"]) == {d["runtime_name"] for d in devices.values()},
            "Containerlab node set differs from the inventory")
    for device in devices.values():
        node = config["nodes"][device["runtime_name"]]
        if device["role"] == "test_host":
            require(node == {"cmd": "sleep infinity"}, "Test hosts must start without FRRouting")
        else:
            require(node == {"binds": [
                "configs/base/daemons:/etc/frr/daemons:ro",
                "configs/base/frr.conf:/etc/frr/frr.conf:ro",
            ]}, "Routers must use the base FRRouting configuration")
    require(Counter(tuple(link["endpoints"]) for link in config["links"])
            == Counter(tuple(link["endpoints"]) for link in rendered_links)
            and all(set(link) == {"endpoints"} for link in config["links"]),
            "Containerlab links differ from the inventory")

def read_design():
    from automation.profiles import runtime_settings

    inventory = load(ROOT / "inventory/devices.yml")
    links = load(ROOT / "inventory/links.yml")["links"]
    settings = load(ROOT / "inventory/addressing.yml")
    topology = load(ROOT / "topology.clab.yml")
    lab_networks, rendered_links = validate_design(inventory, links, settings)
    validate_reference_topology(topology, inventory["devices"], rendered_links, runtime_settings()["frrouting"]["image"])
    return inventory["devices"], links, settings, topology, lab_networks


def validate_references():
    docs = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob("development/prompts/*.md")]
    count = 0
    for doc in docs:
        for target in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
            if "://" in target:
                continue
            relative, _, anchor = target.partition("#")
            path = doc.parent / relative if relative else doc
            require(path.exists(), f"{doc.name}: broken reference {target}")
            if anchor:
                titles = re.findall(r"^#+ (.+)$", path.read_text(), re.M)
                slugs = [re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles]
                require(anchor in slugs, f"{doc.name}: missing heading {target}")
            count += 1
    return count


if __name__ == "__main__":
    try:
        read_design()
        count = validate_references()
    except (ValueError, KeyError, OSError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL static validation: {exc}")
    print(f"PASS static validation: 14 nodes, 14 links, 28 interface endpoints, IPv4/VRFs, {count} local references")
