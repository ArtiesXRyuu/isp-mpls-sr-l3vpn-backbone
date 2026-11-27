"""Strict validation and normalization for all design and runtime inventories."""

from dataclasses import dataclass
from ipaddress import IPv4Interface
import re
import sys

import yaml

from automation.manifest import safe_path
from automation.profiles import fields, read_profiles, runtime_settings
from validate_isis import backbone_links, provider_devices
from validate_l3vpn import read_services
from validate_sr_mpls import validate_plan
from validate_topology import ROOT, UniqueKeys, require, validate_design


INVENTORIES = ("addressing", "devices", "links", "vpn-services", "segment-routing",
               "failure-scenarios", "profiles", "runtime")


@dataclass(frozen=True)
class Inventory:
    asn: int
    devices: dict
    links: list
    settings: dict
    networks: list
    topology_links: list
    tenants: dict
    sites: dict
    sr: dict
    scenarios: dict
    measurement: dict
    profiles: dict
    variants: dict
    runtime: dict
    sources: dict

    def backbone_endpoints(self, name):
        return sorted((endpoint["interface"], link["isis_metric"])
                      for link in backbone_links(self.links) for endpoint in link["endpoints"]
                      if endpoint["device"] == name)


def validate_devices(inventory, runtime):
    roles = {
        "provider_edge": {"site": str, "loopback_ipv4": str, "isis_net": str, "sr_prefix_sid_index": int},
        "provider_core": {"loopback_ipv4": str, "isis_net": str, "sr_prefix_sid_index": int},
        "customer_edge": {"site": str, "tenant": str},
        "test_host": {"site": str, "tenant": str, "probe_ipv4": str},
    }
    area = re.escape(runtime["protocols"]["isis_area"])
    for name, device in inventory["devices"].items():
        require(re.fullmatch(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*", name) and len(name) <= 16, f"Invalid device name {name!r}")
        role = device.get("role") if isinstance(device, dict) else None
        require(isinstance(role, str) and role in roles, f"{name}: unknown device role {role!r}")
        fields(device, {"runtime_name": str, "role": str, **roles[role]}, name)
        require(device["runtime_name"] == name.lower(), f"{name}: invalid runtime name")
        if "site" in device:
            # These tokens are informational, with the original PE-to-site and tenant identity preserved.
            expected = "Ankara" if name.endswith("1") else "Istanbul"
            require(device["site"] == expected, f"{name}: unexpected site")
        if "tenant" in device:
            require(device["tenant"] in {"A", "B"} and name.rsplit("-", 1)[-1][0] == device["tenant"],
                    f"{name}: unexpected tenant")
        if "isis_net" in device:
            require(re.fullmatch(rf"{area}\.(?:[0-9a-fA-F]{{4}}\.){{3}}00", device["isis_net"]),
                    f"{name}: invalid IS-IS NET")
        for key in ("loopback_ipv4", "probe_ipv4"):
            if key in device:
                require(str(IPv4Interface(device[key])) == device[key], f"{name}: noncanonical IPv4 {key}")
    nets = {d["isis_net"].lower() for d in provider_devices(inventory["devices"]).values()}
    require(len(nets) == 6, "Duplicate or missing IS-IS system ID")


def validate_links(links):
    for row in links:
        require(isinstance(row, dict), "Link must be a mapping")
        backbone = row.get("role") == "backbone"
        fields(row, {"id": str, "role": str, "context": str, "subnet_ipv4": str, "endpoints": list,
                     **({"backbone_path": str, "isis_metric": int} if backbone else {})}, "link")
        require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", row["id"]), f"Invalid link ID {row['id']!r}")
        if backbone:
            require(row["backbone_path"] in {"primary", "alternate"} and 1 <= row["isis_metric"] <= 16777215,
                    f"{row['id']}: invalid path or wide IS-IS metric")
        for endpoint in row["endpoints"]:
            fields(endpoint, {"device": str, "interface": str, "ipv4": str}, row["id"])
            require(re.fullmatch(r"eth[1-9][0-9]*", endpoint["interface"]),
                    f"{row['id']}: invalid data interface")
            require(str(IPv4Interface(endpoint["ipv4"])) == endpoint["ipv4"],
                    f"{row['id']}: expected canonical IPv4 CIDR")
    lanes = {path: sum(row["isis_metric"] for row in backbone_links(links) if row["backbone_path"] == path)
             for path in ("primary", "alternate")}
    require(0 < lanes["primary"] < lanes["alternate"], "Primary IS-IS path must have lower total cost")


def read_inventory(root=ROOT):
    from fault_injection import read_catalog
    from traffic_probe import Parameters

    sources = {}
    docs = {}
    for name in INVENTORIES:
        relative = f"inventory/{name}.yml"
        try:
            sources[relative] = safe_path(root, relative).read_bytes()
            docs[name] = yaml.load(sources[relative].decode("utf-8"), Loader=UniqueKeys)
            require(isinstance(docs[name], dict), "expected a YAML mapping")
        except (ValueError, OSError, yaml.YAMLError) as exc:
            raise ValueError(f"{relative}: {exc}") from exc

    identity = fields(docs["devices"], {"provider_asn": int, "devices": dict}, "devices")
    devices = identity["devices"]
    links = fields(docs["links"], {"links": list}, "links")["links"]
    settings = fields(docs["addressing"], {"management": dict, "mtu": dict, "tenant_vrfs": dict}, "addressing")
    fields(settings["management"], {"subnet_ipv4": str, "interface": str, "vrf": str, "table": int}, "management")
    fields(settings["mtu"], {"backbone": int, "pe_ce": int, "customer_lan": int}, "mtu")
    require(settings["mtu"] == {"backbone": 1600, "pe_ce": 1500, "customer_lan": 1500}, "Unexpected baseline MTUs")
    tables = fields(settings["tenant_vrfs"], {"tenant-a": int, "tenant-b": int}, "tenant_vrfs")
    require(len({*tables.values(), settings["management"]["table"]}) == 3, "Duplicate VRF table ID")
    runtime = runtime_settings(document=docs["runtime"])
    minimum = tuple(map(int, runtime["python"]["minimum_version"].split(".")))
    require(sys.version_info[:2] >= minimum, f"Python {runtime['python']['minimum_version']} or later is required")
    validate_devices(identity, runtime)
    validate_links(links)
    networks, topology_links = validate_design(identity, links, settings)
    tenants, sites = read_services(devices, links, settings, document=docs["vpn-services"])
    sr = fields(docs["segment-routing"], {"algorithm": int, "srgb": dict, "srlb": dict, "dynamic": dict}, "SR")
    validate_plan(sr, provider_devices(devices))
    catalog = fields(docs["failure-scenarios"], {"defaults": dict, "scenarios": list}, "failure-scenarios")
    for row in catalog["scenarios"]:
        fields(row, {"id": str, "type": str, "targets": list, "path": str, "service": str}, "failure scenario")
        require(all(type(target) is str for target in row["targets"]), f"{row['id']}: targets must be strings")
    fields(catalog["defaults"], {"profiles": list, "prerequisites": str, "recovery": str, "measurement": dict},
           "failure defaults")
    scenarios, measurement = read_catalog(devices, links, catalog)
    require(set(measurement) == set(Parameters.__dataclass_fields__), "Invalid measurement fields")
    Parameters(**measurement)
    profiles, variants = read_profiles(document=docs["profiles"])
    return Inventory(identity["provider_asn"], devices, links, settings, networks, topology_links,
                     tenants, sites, sr, scenarios, measurement, profiles, variants, runtime, sources)
