#!/usr/bin/env python3
"""Check the provider-only IS-IS profile against the tracked design."""

from argparse import ArgumentParser
from ipaddress import IPv4Network
import re
import subprocess
import sys

import yaml

from automation.profiles import BASELINE_PROTOCOLS, node_spec, read_profiles
from automation.profiles import LDP_PROFILES as LDP_PROFILES
from automation.profiles import MPLS_PROFILES as MPLS_PROFILES
from automation.profiles import PROFILES as PROFILES
from automation.profiles import VPN_PROFILES as VPN_PROFILES
from docker_endpoint import local_docker
from validate_topology import ROOT, read_design, require


SR_PROFILE = "sr-mpls"
PLATFORM_LABELS = BASELINE_PROTOCOLS["mpls_platform_labels"]
PROCESS = BASELINE_PROTOCOLS["isis_process"]
LOOPBACK_METRIC = BASELINE_PROTOCOLS["isis_loopback_metric"]


def provider_devices(devices):
    return {name: device for name, device in devices.items()
            if device["role"] in {"provider_edge", "provider_core"}}


def backbone_links(links):
    return [link for link in links if link["role"] == "backbone"]


def backbone_ports(links):
    ports = {}
    for link in backbone_links(links):
        for endpoint in link["endpoints"]:
            ports.setdefault(endpoint["device"], []).append(endpoint["interface"])
    return {name: sorted(interfaces) for name, interfaces in ports.items()}


def apply_profile(topology, devices, profile, *, profile_model=None):
    profiles, variants = read_profiles() if profile_model is None else profile_model
    require(profile in profiles, f"Unknown profile {profile}")
    topology["topology"]["nodes"] = {device["runtime_name"]: node_spec(profile, device, profiles, variants)
                                    for device in devices.values()}


def read_config(path):
    """Read the global commands and individual FRR configuration sections."""
    sections = {"": []}
    section = ""
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith(("!", "#")):
            continue
        if line.startswith((" ", "\t")):
            require(section, f"{path.name}: unexpected nested command {line.strip()}")
            sections[section].append(line.strip())
        elif line.startswith(("interface ", "router ")):
            require(line not in sections, f"{path.name}: duplicate section {line}")
            sections[line] = []
            section = line
        else:
            sections[""].append(line)
            section = ""
    return sections


def validate_isis(devices, links, settings, *, config_root=ROOT, check_diagrams=True, report=True):
    providers = provider_devices(devices)
    backbone = backbone_links(links)
    config_dir = config_root / "configs/isis"
    nets = {device["isis_net"].lower() for device in providers.values()}
    loopbacks = {IPv4Network(device["loopback_ipv4"]) for device in providers.values()}
    require(len(providers) == len(nets) == len(loopbacks) == 6
            and all(re.fullmatch(r"49\.0001\.(?:[0-9a-fA-F]{4}\.){3}00", net) for net in nets)
            and all(net.prefixlen == 32 for net in loopbacks),
            "Expected six unique provider loopbacks and NETs in area 49.0001")
    metrics = {name: [link["isis_metric"] for link in backbone if link["backbone_path"] == name]
               for name in ("primary", "alternate")}
    require(len(backbone) == 6 and sum(metrics["primary"]) < sum(metrics["alternate"])
            and all(type(value) is int and 1 <= value <= 16777215 for values in metrics.values() for value in values)
            and settings["mtu"]["backbone"] == 1600,
            "Expected six symmetric backbone metrics with a lower primary cost and MTU 1600")

    paths = {name: config_dir / f"{device['runtime_name']}.conf" for name, device in providers.items()}
    base_daemons = [line for line in (config_root / "configs/base/daemons").read_text().splitlines()
                    if line and not line.startswith("#")]
    isis_daemons = [line for line in (config_dir / "daemons").read_text().splitlines()
                    if line and not line.startswith("#")]
    expected_daemons = [line if line != "isisd=no" else "isisd=yes" for line in base_daemons]
    require({"isisd=no", "bgpd=no", "ldpd=no"} <= set(base_daemons)
            and isis_daemons == [*expected_daemons, 'isisd_options="-A 127.0.0.1"'],
            "Provider daemon profile must only add isisd to the base daemons")
    require(set(config_dir.glob("*.conf")) == set(paths.values()),
            "Expected exactly one FRR configuration per provider router")

    endpoint_count = 0
    for name, path in paths.items():
        expected = {
            "": ["frr defaults traditional", f"hostname {name}", "service integrated-vtysh-config"],
            f"router isis {PROCESS}": [f"net {providers[name]['isis_net']}", "is-type level-2-only",
                                      "metric-style wide", "hostname dynamic"],
            "interface lo": [f"ip router isis {PROCESS}", "isis passive",
                             f"isis metric level-2 {LOOPBACK_METRIC}"],
        }
        for link in backbone:
            for endpoint in link["endpoints"]:
                if name == endpoint["device"]:
                    port = endpoint["interface"]
                    expected[f"interface {port}"] = [f"ip router isis {PROCESS}",
                                                     "isis circuit-type level-2-only",
                                                     "isis network point-to-point",
                                                     f"isis metric level-2 {link['isis_metric']}"]
                    endpoint_count += 1
        require(read_config(path) == expected,
                f"{path.name}: FRR configuration differs from the provider IS-IS design")
    require(endpoint_count == 12, "Expected twelve provider IS-IS endpoints")

    if check_diagrams:
        diagram = (ROOT / "diagrams/isis-underlay.mmd").read_text()
        diagram_nodes = re.findall(r'^        (\w+)\["(\w+)<br/>([^"]+)"\]$', diagram, re.M)
        require(len(diagram_nodes) == 6 and set(diagram_nodes) == {
            (name, name, device["loopback_ipv4"]) for name, device in providers.items()
        }, "IS-IS diagram loopbacks differ from the inventory")
        diagram_edges = re.findall(r'^    (\w+) ---\|"([^"]+)"\| (\w+)$', diagram, re.M)
        expected_edges = set()
        for link in backbone:
            a, b = link["endpoints"]
            label = f"{a['interface']} / {b['interface']} · {link['isis_metric']}"
            expected_edges.add((a["device"], label, b["device"]))
        require(len(diagram_edges) == 6 and set(diagram_edges) == expected_edges,
                "IS-IS diagram interfaces or metrics differ from the inventory")

    if report:
        print("PASS IS-IS static validation: six configurations, NETs, loopbacks and links, "
              "twelve endpoints, symmetric metrics, daemon scope, isolation, and diagram")
    return paths


def check_frr_parser(image, paths):
    local_docker()
    for path in paths.values():
        # A regular file is required by the integrated parser in this release.
        subprocess.run(
            ["docker", "run", "--rm", "-i", "--network", "none", "--entrypoint", "/bin/sh",
             image, "-c", "cat >/tmp/underlay.conf && touch /etc/frr/vtysh.conf && "
             "exec vtysh -C -f /tmp/underlay.conf"],
            check=True, text=True, input=path.read_text(), timeout=60,
        )
        print(f"PASS FRRouting 10.4.1 integrated configuration parser: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check-frr", action="store_true", help="also run the pinned image's vtysh parser")
    args = parser.parse_args()
    try:
        devices, links, settings, topology, _ = read_design()
        paths = validate_isis(devices, links, settings)
        if args.check_frr:
            check_frr_parser(topology["topology"]["defaults"]["image"], paths)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL IS-IS validation: {exc}")
