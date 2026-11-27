"""Collect profile-scoped operational observations from the recorded lab."""

import json
from pathlib import Path
import subprocess

from automation.profiles import BASE_DAEMONS, OPTIONAL_DAEMONS
from lab import json_ip, node_exec
from test_isis import show


def protocols_for(variant):
    blocks = variant["components"]
    return tuple(protocol for protocol in ("isis", "ldp", "vpn", "sr") if protocol in blocks)


def collect_node(node, variant, settings):
    report = {"running": node["State"]["Running"],
              "image": node["Config"]["Image"],
              "networks": sorted(node["NetworkSettings"]["Networks"]),
              "mounts": {mount["Destination"]: {"source": mount["Source"], "read_only": not mount["RW"]}
                         for mount in node.get("Mounts", [])
                         if mount["Destination"] in {"/etc/frr/daemons", "/etc/frr/frr.conf", "/etc/frr/ldp-start.sh",
                                                     "/etc/frr/sr-label-manager.conf", "/etc/frr/sr-wait-label-manager.sh"}},
              "state": {}, "errors": {}}
    if not report["running"]:
        return report

    def record(name, read):
        try:
            report["state"][name] = read()
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
            stderr = getattr(exc, "stderr", "")
            report["errors"][name] = stderr.strip() if stderr else str(exc)

    daemons = ("watchfrr", *BASE_DAEMONS, *OPTIONAL_DAEMONS, "bfdd")
    probe = "for name in " + " ".join(daemons) + '; do if pidof "$name" >/dev/null; then echo "$name"; fi; done'
    record("daemons", lambda: sorted(node_exec(node, "sh", "-c", probe, capture=True).split()))
    record("interfaces", lambda: json_ip(node, "-d", "link", "show"))
    record("addresses", lambda: json_ip(node, "-4", "address", "show"))
    record("routing_tables", lambda: json_ip(node, "-d", "-4", "route", "show", "table", "all"))

    protocols = protocols_for(variant)
    if "isis" in protocols:
        record("isis", lambda: show(node, "show isis neighbor"))
    if "ldp" in protocols:
        record("ldp_sessions", lambda: show(node, "show mpls ldp neighbor"))
        record("ldp_bindings", lambda: show(node, "show mpls ldp ipv4 binding"))
    if "vpn" in protocols:
        record("bgp_vpnv4", lambda: show(node, "show bgp summary"))
        record("vpn_nlri", lambda: json.loads(node_exec(node, "vtysh", "-c", "show bgp ipv4 vpn json detail", capture=True)))
        for vrf in settings["tenant_vrfs"]:
            record(f"vpn_imports_{vrf}", lambda vrf=vrf: show(node, f"show bgp vrf {vrf} ipv4 unicast"))
    if "ldp" in protocols or "sr" in protocols:
        record("zebra_lfib", lambda: show(node, "show mpls table"))
        record("linux_lfib", lambda: json_ip(node, "-f", "mpls", "route", "show"))
    if "sr" in protocols:
        record("sr_database", lambda: show(node, "show isis database detail"))
        record("sr_reservations", lambda: show(node, "show debugging label-table"))
    return report


def resilience_status(directory):
    summaries = []
    for path in sorted(directory.glob("resilience-live-*/report.json")):
        if path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))["trials"]
            counts = {status: sum(row["status"] == status for row in rows)
                      for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN")}
            summaries.append({"report": path.relative_to(directory).as_posix(), "results": counts})
        except (ValueError, OSError, KeyError, TypeError) as exc:
            summaries.append({"report": str(Path(path.parent.name, path.name)), "error": str(exc)})
    return summaries
