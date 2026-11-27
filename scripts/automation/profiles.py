"""Load runtime pins and resolve profile variants and Containerlab mounts."""

import re

from validate_topology import ROOT, load, require


PROFILES = ("base", "isis", "ldp", "ldp-vpn", "sr-mpls")
LDP_PROFILES = ("ldp", "ldp-vpn")
VPN_PROFILES = ("ldp-vpn", "sr-mpls")
MPLS_PROFILES = ("ldp", "ldp-vpn", "sr-mpls")
BASELINE_PROTOCOLS = {"isis_process": "CORE", "isis_area": "49.0001", "isis_level": 2,
                      "isis_loopback_metric": 0, "ldp_fec_filter": "CORE-LDP", "mpls_platform_labels": 65536}
ROLES = ("provider_edge", "provider_core", "customer_edge", "test_host")
BASE_DAEMONS = ("zebra", "mgmtd", "staticd")
OPTIONAL_DAEMONS = ("isisd", "ldpd", "bgpd")
BASE_NETWORK = "configs/base/network.sh"
HOST_GATEWAY = "configs/hosts/gateway.sh"
MPLS_NETWORK = "configs/ldp/network.sh"
START_SCRIPT = "configs/ldp/start.sh"
LABEL_POLICY = "configs/sr-mpls/label-manager.conf"
LABEL_WRAPPER = "configs/sr-mpls/wait-label-manager.sh"
SHARED_SCRIPTS = (BASE_NETWORK, HOST_GATEWAY, MPLS_NETWORK, START_SCRIPT, LABEL_WRAPPER)


def fields(data, types, name):
    require(isinstance(data, dict), f"{name}: expected a mapping")
    missing, unknown = set(types) - data.keys(), data.keys() - set(types)
    require(not missing and not unknown,
            f"{name}: missing fields {sorted(missing)}, unknown fields {sorted(map(str, unknown))}")
    for key, expected in types.items():
        require(type(data[key]) is expected, f"{name}.{key}: expected {expected.__name__}")
    return data


def runtime_settings(root=ROOT, *, document=None):
    data = fields(load(root / "inventory/runtime.yml") if document is None else document, {
        "platform": str, "frrouting": dict, "containerlab": dict, "python": dict, "protocols": dict}, "runtime")
    frr = fields(data["frrouting"], {"version": str, "image": str}, "frrouting")
    clab = fields(data["containerlab"], {"version": str}, "containerlab")
    python = fields(data["python"], {"reference_version": str, "minimum_version": str}, "python")
    for version in (frr["version"], clab["version"], python["reference_version"]):
        require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "Expected a pinned software release")
    require(data["platform"] == "linux/amd64" and re.fullmatch(r"3\.[0-9]+", python["minimum_version"]),
            "Unsupported platform or minimum Python version")
    require(re.fullmatch(rf"quay\.io/frrouting/frr:{re.escape(frr['version'])}@sha256:[a-f0-9]{{64}}",
                         frr["image"]), "FRRouting image must match its exact pinned version and manifest digest")
    protocol = fields(data["protocols"], {"isis_process": str, "isis_area": str, "isis_level": int,
                      "isis_loopback_metric": int, "ldp_fec_filter": str, "mpls_platform_labels": int}, "protocols")
    require(protocol == BASELINE_PROTOCOLS,
            "Unexpected baseline IS-IS, LDP, or platform label settings")
    return data


def read_profiles(root=ROOT, *, document=None):
    data = fields(load(root / "inventory/profiles.yml") if document is None else document, {"variants": dict, "profiles": dict}, "profiles")
    variants, profiles = data["variants"], data["profiles"]
    require(set(profiles) == set(PROFILES), "Missing or unknown lab profiles")
    used = set()
    for profile, roles in profiles.items():
        fields(roles, dict.fromkeys(ROLES, str), f"profile {profile}")
        for role, name in roles.items():
            require(name in variants, f"{profile} {role}: unknown variant {name}")
            item = fields(variants[name], {"components": list, "daemons": list, "staged": bool}, f"variant {name}")
            used.add(name)
            components = [] if role == "test_host" else ["base"]
            provider = role in ROLES[:2]
            if provider and profile != "base":
                components.append("isis")
            if provider and profile in LDP_PROFILES:
                components.append("ldp")
            if provider and profile == "sr-mpls":
                components.append("sr")
            if profile in VPN_PROFILES:
                if role == "provider_edge":
                    components.append("vpn")
                if role == "customer_edge":
                    components.append("ce")
            daemons = [daemon for block, daemon in zip(("isis", "ldp", "vpn"), OPTIONAL_DAEMONS)
                       if block in components]
            staged = any(block in components for block in ("ldp", "sr", "ce"))
            require(name == {(): "host", ("base",): "base", ("base", "isis"): "isis",
                             ("base", "isis", "ldp"): "ldp", ("base", "isis", "ldp", "vpn"): "vpn-pe",
                             ("base", "ce"): "vpn-ce", ("base", "isis", "sr"): "sr-core",
                             ("base", "isis", "sr", "vpn"): "sr-pe"}[tuple(components)]
                    and item == {"components": components, "daemons": daemons, "staged": staged},
                    f"{profile} {role}: incompatible components, daemons, or startup mode")
    require(used == variants.keys(), "Unexpected unused profile variants")
    return {name: profiles[name] for name in PROFILES}, variants


def files_for(variant, runtime_name):
    directory = {"base": "base", "isis": "isis", "ldp": "ldp", "vpn-ce": "l3vpn", "vpn-pe": "l3vpn",
                 "sr-core": "sr-mpls", "sr-pe": "sr-mpls"}[variant]
    daemon = {"vpn-ce": "base/daemons", "sr-core": "sr-mpls/daemons-core", "sr-pe": "sr-mpls/daemons-pe"}.get(
        variant, f"{directory}/daemons")
    filename = "frr" if variant == "base" else runtime_name
    return f"configs/{daemon}", f"configs/{directory}/{filename}.conf"


def node_spec(profile, device, profiles, variants):
    variant = profiles[profile][device["role"]]
    if variant == "host":
        return {"cmd": "sleep infinity"}
    daemon, config = files_for(variant, device["runtime_name"])
    item = variants[variant]
    binds = [f"{daemon}:/etc/frr/daemons:ro", f"{config}:/etc/frr/frr.conf:ro"]
    node = {"binds": binds}
    if item["staged"]:
        binds.append(f"{START_SCRIPT}:/etc/frr/ldp-start.sh:ro")
        node["cmd"] = "sh /etc/frr/ldp-start.sh"
    if "sr" in item["components"]:
        binds.extend((f"{LABEL_POLICY}:/etc/frr/sr-label-manager.conf:ro",
                      f"{LABEL_WRAPPER}:/etc/frr/sr-wait-label-manager.sh:ro"))
    return node
