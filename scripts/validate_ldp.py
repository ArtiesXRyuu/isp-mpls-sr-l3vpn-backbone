#!/usr/bin/env python3
"""Check the LDP profile against the provider inventory and IS-IS configs."""

from argparse import ArgumentParser
from copy import deepcopy
from ipaddress import IPv4Interface
import re
import subprocess
import sys

import yaml

from automation.profiles import BASELINE_PROTOCOLS
from validate_isis import (PLATFORM_LABELS, apply_profile, backbone_links, backbone_ports,
                           check_frr_parser, provider_devices, validate_isis)
from validate_topology import ROOT, read_design, require


FEC_ACL = BASELINE_PROTOCOLS["ldp_fec_filter"]


def daemon_lines(path):
    return [line for line in path.read_text().splitlines() if line and not line.startswith("#")]


def validate_ldp(devices, links, topology, *, config_root=ROOT, check_diagrams=True, report=True, profile_model=None):
    providers = provider_devices(devices)
    identities = {name: str(IPv4Interface(device["loopback_ipv4"]).ip)
                  for name, device in providers.items()}
    ports = backbone_ports(links)
    edges = {frozenset(endpoint["device"] for endpoint in link["endpoints"]) for link in backbone_links(links)}
    require(len(providers) == len(set(identities.values())) == len(edges) == 6
            and ports == {name: ["eth1", "eth2"] for name in providers},
            "Expected six LDP identities and peer pairs on twelve provider eth1/eth2 endpoints")
    require(24000 <= PLATFORM_LABELS < 1 << 20, "The kernel label table must cover the planned SRGB")

    config_dir = config_root / "configs/ldp"
    paths = {name: config_dir / f"{device['runtime_name']}.conf" for name, device in providers.items()}
    require(set(config_dir.glob("*.conf")) == set(paths.values()),
            "Expected one integrated LDP configuration for each provider")
    isis_daemons = daemon_lines(config_root / "configs/isis/daemons")
    require("ldpd=no" in isis_daemons and "bgpd=no" in isis_daemons and "isisd=yes" in isis_daemons,
            "Unexpected IS-IS daemon configuration")
    expected_daemons = [line if line != "ldpd=no" else "ldpd=yes" for line in isis_daemons]
    require(daemon_lines(config_dir / "daemons") == [*expected_daemons, 'ldpd_options="-A 127.0.0.1"'],
            "LDP provider daemon profile must only add ldpd to the IS-IS daemons")

    allowed_fecs = {f"access-list {FEC_ACL} permit {device['loopback_ipv4']} exact-match"
                    for device in providers.values()}
    for name, path in paths.items():
        underlay = (config_root / "configs/isis" / path.name).read_text().splitlines()
        content = path.read_text().splitlines()
        require(content[:len(underlay)] == underlay, f"{name}: IS-IS configuration differs from isis profile")
        suffix = content[len(underlay):]
        require(len(suffix) >= 6 and set(suffix[:6]) == allowed_fecs,
                f"{name}: LDP must permit exactly the provider /32 FECs")
        expected = [
            "!", "mpls ldp", f" router-id {identities[name]}", " address-family ipv4",
            f"  discovery transport-address {identities[name]}", f"  label local allocate for {FEC_ACL}",
            f"  label remote accept for {FEC_ACL}",
        ]
        for port in ports[name]:
            expected.extend([f"  interface {port}", "  !"])
        expected.extend([" exit-address-family", "!"])
        require(suffix[6:] == expected, f"{name}: unexpected LDP transport configuration")

    configured = deepcopy(topology)
    apply_profile(configured, devices, "ldp", profile_model=profile_model)
    original = topology["topology"]["nodes"]
    running = configured["topology"]["nodes"]
    for name, device in devices.items():
        runtime = device["runtime_name"]
        expected = original[runtime]
        if name in providers:
            expected = {
                "binds": [
                    "configs/ldp/daemons:/etc/frr/daemons:ro",
                    f"configs/ldp/{runtime}.conf:/etc/frr/frr.conf:ro",
                    "configs/ldp/start.sh:/etc/frr/ldp-start.sh:ro",
                ],
                "cmd": "sh /etc/frr/ldp-start.sh",
            }
        require(running[runtime] == expected, f"{name}: unexpected LDP startup command or mounts")

    if check_diagrams:
        diagram = (ROOT / "diagrams/mpls-label-flow.mmd").read_text()
        flow = re.findall(r'^    (\w+) -->\|"([^"]+)"\| (\w+)$', diagram, re.M)
        expected_flow = {
            (link["endpoints"][0]["device"], f"{path.title()} · {action}", link["endpoints"][1]["device"])
            for path in ("primary", "alternate")
            for link, action in zip((link for link in backbone_links(links) if link["backbone_path"] == path),
                                    ("push", "swap", "pop · IPv4"))
        }
        require(len(flow) == 6 and set(flow) == expected_flow,
                "MPLS label-flow diagram differs from the provider link inventory")
    if report:
        print("PASS LDP static validation: six integrated profiles, six identities and peer pairs, "
              "twelve backbone endpoints, provider /32 label policy, startup scope, and diagram", flush=True)
    return paths


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check-frr", action="store_true", help="also run the pinned image's vtysh parser")
    args = parser.parse_args()
    try:
        devices, links, settings, topology, _ = read_design()
        isis_paths = validate_isis(devices, links, settings)
        ldp_paths = validate_ldp(devices, links, topology)
        if args.check_frr:
            image = topology["topology"]["defaults"]["image"]
            for paths in (isis_paths, ldp_paths):
                check_frr_parser(image, paths)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL LDP validation: {exc}")
