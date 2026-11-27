"""Render and structurally verify a complete Containerlab topology."""

import yaml

from automation.profiles import node_spec
from validate_topology import LAB, UniqueKeys, require


def topology_context(model, profile):
    require(profile in model.profiles, f"Unknown profile {profile}")
    return {
        "lab": LAB, "image": model.runtime["frrouting"]["image"], "links": model.topology_links,
        "nodes": {device["runtime_name"]: node_spec(profile, device, model.profiles, model.variants)
                  for device in model.devices.values()},
    }


def parse_topology(content):
    return yaml.load(content.decode("utf-8"), Loader=UniqueKeys)


def validate_topology(content, context, files):
    expected = {
        "name": LAB, "mgmt": {"network": f"{LAB}-mgmt", "external-access": False},
        "topology": {"defaults": {"kind": "linux", "image": context["image"],
                                  "image-pull-policy": "IfNotPresent", "restart-policy": "no"},
                     "nodes": context["nodes"], "links": context["links"]},
    }
    actual = parse_topology(content)
    require(actual == expected, "Generated topology differs from the validated profile and inventory")
    for name, node in actual["topology"]["nodes"].items():
        for bind in node.get("binds", []):
            source, _, mode = bind.split(":")
            require(source in files and mode == "ro", f"{name}: invalid or missing read-only bind {bind}")
    return actual
