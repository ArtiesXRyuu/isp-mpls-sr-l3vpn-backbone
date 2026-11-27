#!/usr/bin/env python3
"""Validate the SR-MPLS profile against the inventory and existing VPN policy."""

from argparse import ArgumentParser
from copy import deepcopy
import re
import subprocess
import sys

import yaml

from validate_isis import (PLATFORM_LABELS, SR_PROFILE, apply_profile, backbone_links, backbone_ports,
                           check_frr_parser, provider_devices, validate_isis)
from validate_ldp import daemon_lines, validate_ldp
from validate_l3vpn import validate_l3vpn
from validate_topology import ROOT, load, read_design, require


def bounds(plan, block):
    return plan[block]["lower"], plan[block]["upper"]


def validate_plan(plan, providers):
    require(set(plan) == {"algorithm", "srgb", "srlb", "dynamic"}
            and type(plan["algorithm"]) is int and plan["algorithm"] == 0,
            "Expected SR-MPLS default SPF algorithm and three label blocks")
    ranges = []
    for block in ("srgb", "srlb", "dynamic"):
        require(set(plan[block]) == {"lower", "upper"}, f"Unexpected {block} range")
        lower, upper = bounds(plan, block)
        require(type(lower) is int and type(upper) is int and 16 <= lower <= upper < PLATFORM_LABELS,
                f"{block}: label block must fit the 65536-entry MPLS table")
        ranges.append((lower, upper))
    ordered = sorted(ranges)
    require(all(left[1] < right[0] for left, right in zip(ordered, ordered[1:])),
            "SRGB, SRLB, and dynamic label allocation blocks must be disjoint")
    require(bounds(plan, "srgb") == (16000, 23999), "Expected SRGB 16000–23999")
    lower, upper = bounds(plan, "srgb")
    indexes = {name: device["sr_prefix_sid_index"] for name, device in providers.items()}
    require(len(indexes) == len(set(indexes.values())) == 6, "Expected six unique Prefix-SID indexes")
    require(all(type(index) is int and 0 <= index <= upper - lower for index in indexes.values()),
            "Prefix-SID index outside the SRGB")
    return {name: lower + index for name, index in indexes.items()}


def sr_config_lines(device, plan, *, config_root=ROOT):
    name = device["runtime_name"]
    lines = (config_root / "configs/isis" / f"{name}.conf").read_text().splitlines()
    lower, upper = bounds(plan, "srgb")
    local_lower, local_upper = bounds(plan, "srlb")
    insert_at = lines.index("interface lo") - 1
    lines[insert_at:insert_at] = [
        f" segment-routing global-block {lower} {upper} local-block {local_lower} {local_upper}",
        " segment-routing on",
        f" segment-routing prefix {device['loopback_ipv4']} index {device['sr_prefix_sid_index']}",
    ]
    if device["role"] == "provider_edge":
        vpn = (config_root / "configs/l3vpn" / f"{name}.conf").read_text().splitlines()
        lines.extend(vpn[vpn.index("router bgp 65000"):])
    return lines


def verify_provider_config(name, lines, expected):
    require("mpls ldp" not in lines, f"{name}: LDP configuration is forbidden in the SR profile")
    require(lines == expected, f"{name}: IS-IS, SR label plan, or existing VPN policy differs")


def verify_daemons(lines, expected):
    require("ldpd=no" in lines and not any(line.startswith("ldpd=") and line != "ldpd=no" for line in lines),
            "ldpd must be disabled in the SR profile")
    require(lines == expected, "Unexpected SR daemon scope or label-manager startup options")


def validate_sr_mpls(devices, links, topology, *, config_root=ROOT, plan=None, check_diagrams=True, report=True, profile_model=None):
    providers = provider_devices(devices)
    plan = load(ROOT / "inventory/segment-routing.yml") if plan is None else plan
    labels = validate_plan(plan, providers)
    ports = backbone_ports(links)
    require(ports == {name: ["eth1", "eth2"] for name in providers},
            "Expected twelve provider backbone MPLS endpoints")
    config = config_root / "configs/sr-mpls"
    label_config = config / "label-manager.conf"
    start, end = bounds(plan, "dynamic")
    require(label_config.read_text().splitlines() == [f"mpls label dynamic-block {start} {end}"],
            "Zebra must configure the isolated dynamic label pool")
    daemons = daemon_lines(config_root / "configs/isis/daemons")
    wrapper = "sh /etc/frr/sr-wait-label-manager.sh"
    core = [*daemons, f'isisd_wrap="{wrapper} client"', f'zebra_wrap="{wrapper} zebra"']
    edge = [line if line != "bgpd=no" else "bgpd=yes" for line in core]
    edge[-1:-1] = ['bgpd_options="-A 127.0.0.1"', f'bgpd_wrap="{wrapper} client"']
    verify_daemons(daemon_lines(config / "daemons-core"), core)
    verify_daemons(daemon_lines(config / "daemons-pe"), edge)

    paths = {name: config / f"{device['runtime_name']}.conf" for name, device in providers.items()}
    require(set(config.glob("*.conf")) == {*paths.values(), label_config},
            "Expected six provider SR configs and one Zebra label-manager config")
    for name, path in paths.items():
        verify_provider_config(name, path.read_text().splitlines(), sr_config_lines(providers[name], plan, config_root=config_root))

    rendered = deepcopy(topology)
    apply_profile(rendered, devices, SR_PROFILE, profile_model=profile_model)
    previous = deepcopy(topology)
    apply_profile(previous, devices, "ldp-vpn", profile_model=profile_model)
    for name, device in devices.items():
        runtime = device["runtime_name"]
        actual = rendered["topology"]["nodes"][runtime]
        if name not in providers:
            require(actual == previous["topology"]["nodes"][runtime],
                    f"{name}: SR profile changed the existing CE or host setup")
            continue
        daemon_file = "daemons-pe" if device["role"] == "provider_edge" else "daemons-core"
        require(actual == {
            "binds": [
                f"configs/sr-mpls/{daemon_file}:/etc/frr/daemons:ro",
                f"configs/sr-mpls/{runtime}.conf:/etc/frr/frr.conf:ro",
                "configs/ldp/start.sh:/etc/frr/ldp-start.sh:ro",
                "configs/sr-mpls/label-manager.conf:/etc/frr/sr-label-manager.conf:ro",
                "configs/sr-mpls/wait-label-manager.sh:/etc/frr/sr-wait-label-manager.sh:ro",
            ],
            "cmd": "sh /etc/frr/ldp-start.sh",
        }, f"{name}: unexpected SR startup or mounts")

    if check_diagrams:
        diagram = (ROOT / "diagrams/sr-mpls-topology.mmd").read_text()
        edges = re.findall(r"^    (\w+) --- (\w+)$", diagram, re.M)
        expected = {tuple(end["device"] for end in link["endpoints"]) for link in backbone_links(links)}
        require(len(edges) == 6 and set(edges) == expected, "SR diagram differs from the provider link graph")
        identities = re.findall(r'^    (\w+)\["\w+ · (\d+)"\]$', diagram, re.M)
        require(len(identities) == 6 and {name: int(label) for name, label in identities} == labels,
                "SR diagram differs from the nominal Prefix-SID labels")
        stack = (ROOT / "diagrams/sr-mpls-label-stack.mmd").read_text()
        require(re.findall(r'^    \w+ -->\|"([^"]+)"\| \w+$', stack, re.M) == [
            "IPv4", f"Outer {labels['PE2']} / inner VPN", f"Outer {labels['PE2']} / same VPN",
            "VPN label only", "IPv4 on tenant access port",
        ], "SR label stack diagram differs from intended push, swap, PHP, and VPN pop")
    if report:
        print("PASS SR-MPLS static validation: six Node-SIDs, disjoint label blocks, twelve backbone ports, "
              "PE-only BGP, LDP disabled, unchanged VPN policies and CE routes", flush=True)
    return {**paths, "label-manager": label_config}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check-frr", action="store_true", help="also run the pinned image's vtysh parser")
    args = parser.parse_args()
    try:
        devices, links, settings, topology, _ = read_design()
        paths = (validate_isis(devices, links, settings), validate_ldp(devices, links, topology),
                 validate_l3vpn(devices, links, settings, topology), validate_sr_mpls(devices, links, topology))
        if args.check_frr:
            image = topology["topology"]["defaults"]["image"]
            for profile_paths in paths:
                check_frr_parser(image, profile_paths)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL SR-MPLS validation: {exc}")
