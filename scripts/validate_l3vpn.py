#!/usr/bin/env python3
"""Validate the VPN service inventory, static routing, and FRR policy."""

from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import dataclass
from ipaddress import IPv4Interface, IPv4Network
import re
import subprocess
import sys

import yaml

from validate_isis import apply_profile, check_frr_parser, validate_isis
from validate_ldp import daemon_lines, validate_ldp
from validate_topology import ROOT, load, read_design, require


VPN_PROFILE = "ldp-vpn"
PES = ("PE1", "PE2")


def address(cidr):
    return str(IPv4Interface(cidr).ip)


@dataclass(frozen=True)
class Site:
    pe: str
    vrf: str
    ce: str
    host: str
    pe_port: str
    host_port: str
    pe_ip: str
    ce_ip: str
    host_ip: str
    lan: str
    probe: str

    @property
    def prefixes(self):
        return self.lan, self.probe


def read_services(devices, links, settings, *, document=None):
    design = load(ROOT / "inventory/vpn-services.yml") if document is None else document
    require(set(design) == {"tenants"}, "Unexpected VPN inventory sections")
    tenants = design["tenants"]
    validate_identities(tenants, settings)
    sites = {}
    for link in (link for link in links if link["role"] == "pe_ce"):
        pe, ce = link["endpoints"]
        vrf = link["context"]
        require(pe["device"] in PES and devices[ce["device"]]["role"] == "customer_edge",
                f"{link['id']}: invalid PE–CE endpoints")
        lan, = [segment for segment in links if segment["role"] == "customer_lan"
                and segment["endpoints"][0]["device"] == ce["device"]]
        _, host = lan["endpoints"]
        probe = devices[host["device"]]["probe_ipv4"]
        require(lan["context"] == vrf and IPv4Network(probe).prefixlen == 32
                and pe["interface"] == {"tenant-a": "eth3", "tenant-b": "eth4"}[vrf],
                f"{link['id']}: unexpected tenant, probe, or PE port")
        site = Site(pe["device"], vrf, ce["device"], host["device"], pe["interface"], host["interface"],
                    address(pe["ipv4"]), address(ce["ipv4"]), address(host["ipv4"]),
                    lan["subnet_ipv4"], probe)
        key = site.pe, site.vrf
        require(key not in sites, f"{link['id']}: duplicate tenant service at {site.pe}")
        sites[key] = site
    require(set(sites) == {(pe, vrf) for pe in PES for vrf in tenants}, "Expected four tenant sites")
    require(len({site.probe for site in sites.values()}) == 4, "Expected four unique service probes")
    require(all(sites[pe, "tenant-a"].lan == sites[pe, "tenant-b"].lan and
                (sites[pe, "tenant-a"].pe_ip, sites[pe, "tenant-a"].ce_ip) ==
                (sites[pe, "tenant-b"].pe_ip, sites[pe, "tenant-b"].ce_ip) for pe in PES),
            "Expected the LAN and PE–CE addresses to overlap at each location")
    return tenants, sites


def validate_identities(tenants, settings):
    require(set(tenants) == {"tenant-a", "tenant-b"}, "Expected the two tenant policies")
    rds, rts = [], []
    for tenant, policy in tenants.items():
        require(isinstance(policy, dict) and set(policy) == {"route_target", "route_distinguishers"}
                and isinstance(policy["route_distinguishers"], dict)
                and set(policy["route_distinguishers"]) == set(PES), f"{tenant}: invalid VPN policy fields")
        rts.append(policy["route_target"])
        rds.extend(policy["route_distinguishers"].values())
    require(all(isinstance(value, str) and re.fullmatch(r"65000:[1-9][0-9]{0,9}", value)
                and int(value.split(":")[1]) <= 4294967295 for value in rds + rts),
            "VPN RDs and RTs must be canonical provider AS:number values")
    require(len(set(rds)) == 4 and len(set(rts)) == 2, "Duplicate VPN RD or tenant RT")
    require(settings["tenant_vrfs"] == {"tenant-a": 1001, "tenant-b": 1002} and
            (settings["management"]["vrf"], settings["management"]["table"], settings["management"]["interface"])
            == ("management", 1000, "eth0"), "Unexpected tenant or management table mappings")


def opposite_pe(pe):
    return PES[1] if pe == PES[0] else PES[0]


def site_routes(site, remote):
    """The local PE's VRF statics and the CE's local and return routes."""
    return ({prefix: site.ce_ip for prefix in site.prefixes},
            {site.probe: site.host_ip, **{prefix: site.pe_ip for prefix in remote.prefixes}})


def ce_config(site, remote):
    _, routes = site_routes(site, remote)
    return ["frr defaults traditional", f"hostname {site.ce}", "service integrated-vtysh-config", "!",
            *(f"ip route {prefix} {gateway}" for prefix, gateway in routes.items()), "!"]


def pe_services(pe, devices, tenants, sites):
    asn = 65000
    own = address(devices[pe]["loopback_ipv4"])
    peer = opposite_pe(pe)
    peer_ip = address(devices[peer]["loopback_ipv4"])
    lines = [f"router bgp {asn}", f" bgp router-id {own}", " no bgp default ipv4-unicast",
             f" neighbor {peer_ip} remote-as {asn}", f" neighbor {peer_ip} update-source lo",
             " !", " address-family ipv4 vpn", f"  neighbor {peer_ip} activate",
             f"  neighbor {peer_ip} send-community extended", " exit-address-family", "!"]
    for vrf, policy in tenants.items():
        site, remote = sites[pe, vrf], sites[peer, vrf]
        pe_routes, _ = site_routes(site, remote)
        lines.extend(f"ip route {prefix} {gateway} vrf {vrf}" for prefix, gateway in pe_routes.items())
        local_policy, remote_policy = f"{vrf.upper()}-LOCAL", f"{vrf.upper()}-REMOTE"
        for name, prefixes in ((local_policy, site.prefixes), (remote_policy, remote.prefixes)):
            lines.extend(f"ip prefix-list {name} seq {sequence} permit {prefix}"
                         for sequence, prefix in zip((10, 20), prefixes))
            lines.extend([f"route-map {name} permit 10", f" match ip address prefix-list {name}", "!"])
        rt = policy["route_target"]
        lines.extend([
            f"router bgp {asn} vrf {vrf}", f" bgp router-id {own}",
            " address-family ipv4 unicast", f"  redistribute static route-map {local_policy}",
            f"  rd vpn export {policy['route_distinguishers'][pe]}",
            f"  rt vpn import {rt}", f"  rt vpn export {rt}",
            "  label vpn export allocation-mode per-vrf", "  label vpn export auto",
            f"  nexthop vpn export {own}", f"  route-map vpn export {local_policy}",
            f"  route-map vpn import {remote_policy}", "  import vpn", "  export vpn",
            " exit-address-family", "!",
        ])
    return lines


def validate_pe_config(pe, content, expected):
    require(content == expected, f"{pe}: underlay, VPN identities, static routes, or exact service policy differ")


def negative_controls(pe, content, settings, tenants):
    wrong_rd = deepcopy(tenants)
    wrong_rd["tenant-a"]["route_distinguishers"][pe] = tenants["tenant-b"]["route_distinguishers"][pe]
    wrong_rt = deepcopy(tenants)
    wrong_rt["tenant-a"]["route_target"] = tenants["tenant-b"]["route_target"]
    rd_a = tenants["tenant-a"]["route_distinguishers"][pe]
    rt_a = tenants["tenant-a"]["route_target"]
    rt_b = tenants["tenant-b"]["route_target"]
    mutations = {
        "duplicate RD": lambda: validate_identities(wrong_rd, settings),
        "wrong RT": lambda: validate_identities(wrong_rt, settings),
        "incorrect configured RD": lambda: validate_pe_config(
            pe, [line.replace(f"rd vpn export {rd_a}", f"rd vpn export {wrong_rd['tenant-a']['route_distinguishers'][pe]}") for line in content], content),
        "wrong import RT": lambda: validate_pe_config(
            pe, [line.replace(f"rt vpn import {rt_a}", f"rt vpn import {rt_b}") for line in content], content),
        "unauthorized prefix export": lambda: validate_pe_config(
            pe, [*content, "ip prefix-list TENANT-A-LOCAL seq 30 permit 0.0.0.0/0"], content),
    }
    for condition, check in mutations.items():
        try:
            check()
        except ValueError:
            continue
        raise ValueError(f"VPN negative control accepted {condition}")


def validate_l3vpn(devices, links, settings, topology, *, config_root=ROOT, document=None, check_diagrams=True, report=True, profile_model=None):
    tenants, sites = read_services(devices, links, settings, document=document)
    config = config_root / "configs/l3vpn"
    paths = {}
    expected_daemons = [line if line != "bgpd=no" else "bgpd=yes"
                        for line in daemon_lines(config_root / "configs/ldp/daemons")]
    require(daemon_lines(config / "daemons") == [*expected_daemons, 'bgpd_options="-A 127.0.0.1"'],
            "The PE-only VPN daemon profile must add bgpd to LDP")
    for pe in PES:
        filename = f"{devices[pe]['runtime_name']}.conf"
        paths[pe] = config / filename
        underlay = (config_root / "configs/ldp" / filename).read_text().splitlines()
        expected = [*underlay, *pe_services(pe, devices, tenants, sites)]
        validate_pe_config(pe, paths[pe].read_text().splitlines(), expected)
        negative_controls(pe, expected, settings, tenants)
    for (pe, vrf), site in sites.items():
        path = config / f"{devices[site.ce]['runtime_name']}.conf"
        paths[site.ce] = path
        require(path.read_text().splitlines() == ce_config(site, sites[opposite_pe(pe), vrf]),
                f"{site.ce}: CE static routes or return routes differ from service inventory")
    require(set(config.glob("*.conf")) == set(paths.values()), "Unexpected VPN service device configurations")

    rendered = deepcopy(topology)
    apply_profile(rendered, devices, VPN_PROFILE, profile_model=profile_model)
    ldp_topology = deepcopy(topology)
    apply_profile(ldp_topology, devices, "ldp", profile_model=profile_model)
    for name, device in devices.items():
        runtime = device["runtime_name"]
        actual = rendered["topology"]["nodes"][runtime]
        if name in paths:
            daemon_profile = "l3vpn" if name in PES else "base"
            require(actual == {"binds": [f"configs/{daemon_profile}/daemons:/etc/frr/daemons:ro",
                                         f"configs/l3vpn/{runtime}.conf:/etc/frr/frr.conf:ro",
                                         "configs/ldp/start.sh:/etc/frr/ldp-start.sh:ro"],
                               "cmd": "sh /etc/frr/ldp-start.sh"},
                    f"{name}: unexpected VPN configuration mounts or startup")
        else:
            require(actual == ldp_topology["topology"]["nodes"][runtime],
                    f"{name}: VPN profile changed the LDP core or host configuration")

    if check_diagrams:
        topology_diagram = (ROOT / "diagrams/l3vpn-topology.mmd").read_text()
        diagram_edges = re.findall(r"^    (\w+) --- (\w+)$", topology_diagram, re.M)
        expected_edges = {tuple(end["device"].replace("-", "_") for end in link["endpoints"]) for link in links}
        require(len(diagram_edges) == 14 and set(diagram_edges) == expected_edges,
                "VPN topology diagram differs from the link inventory")
        stack_diagram = (ROOT / "diagrams/l3vpn-label-stack.mmd").read_text()
        stack_edges = re.findall(r'^    (\w+) -->\|"([^"]+)"\| (\w+)$', stack_diagram, re.M)
        require(stack_edges == [
            ("CE1", "IPv4", "PE1"),
            ("PE1", "Outer LDP / Inner VPN", "P1"),
            ("P1", "Swapped LDP / Same VPN", "P2"),
            ("P2", "VPN label only", "PE2"),
            ("PE2", "IPv4 on tenant access port", "CE2"),
        ], "VPN label-stack diagram differs from push, swap, and PHP forwarding")
    if report:
        print("PASS VPN static validation: two PEs, one VPNv4 session, four RDs, two RTs, eight service NLRIs, "
              "exact policies, scoped statics, and negative RD/RT/export controls", flush=True)
    return paths


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check-frr", action="store_true", help="also run the pinned image's vtysh parser")
    args = parser.parse_args()
    try:
        devices, links, settings, topology, _ = read_design()
        paths = (validate_isis(devices, links, settings), validate_ldp(devices, links, topology),
                 validate_l3vpn(devices, links, settings, topology))
        if args.check_frr:
            image = topology["topology"]["defaults"]["image"]
            for profile_paths in paths:
                check_frr_parser(image, profile_paths)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL VPN validation: {exc}")
