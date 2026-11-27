"""Inventory-scoped administrative faults and persistent, ownership-checked rollback."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
import re
import signal
import time

from lab import FAULT_JOURNAL, active, owned, topology_path
from validate_isis import VPN_PROFILES, backbone_links, provider_devices
from validate_l3vpn import PES
from validate_topology import ROOT, load, require


CATALOG = ROOT / "inventory/failure-scenarios.yml"
ROUTE_PROTOCOL = "99"


@dataclass(frozen=True)
class Scenario:
    id: str
    kind: str
    targets: tuple
    endpoints: tuple
    cut: frozenset
    fault_path: str
    expected_path: str
    service: str


def path_names(backbone, path):
    if path == "disconnected":
        return []
    pairs = [{end["device"] for end in link["endpoints"]}
             for link in backbone if link["backbone_path"] == path]
    names = [PES[0]]
    while pairs:
        pair, = [pair for pair in pairs if names[-1] in pair]
        pairs.remove(pair)
        names.append(next(iter(pair - {names[-1]})))
    require(names[-1] == PES[1], f"Invalid {path} PE path")
    return names


def read_catalog(devices, links, document=None):
    document = load(CATALOG) if document is None else document
    require(set(document) == {"defaults", "scenarios"}, "Invalid failure catalog sections")
    defaults = document["defaults"]
    require(set(defaults) == {"profiles", "prerequisites", "recovery", "measurement"}
            and defaults["profiles"] == list(VPN_PROFILES)
            and defaults["prerequisites"] == "owned-steady-state"
            and defaults["recovery"] == "restore-recorded-interface-state-and-verify-primary",
            "Invalid failure catalog defaults")
    backbone = backbone_links(links)
    by_id = {link["id"]: link for link in backbone}
    providers = provider_devices(devices)
    paths = {path: {link["id"] for link in backbone if link["backbone_path"] == path}
             for path in ("primary", "alternate")}
    scenarios = {}
    for row in document["scenarios"]:
        require(set(row) == {"id", "type", "targets", "path", "service"}, "Invalid scenario fields")
        sid, kind, targets = row["id"], row["type"], tuple(row["targets"])
        require(isinstance(sid, str) and re.fullmatch(r"F(?:0[1-9]|1[0-2])", sid)
                and sid not in scenarios, f"Invalid or duplicate scenario ID {sid}")
        require(len(targets) == len(set(targets)), f"{sid}: duplicate targets")
        if kind == "restoration":
            require(sid == "F12" and targets == ("F11",) and "F11" in scenarios,
                    "F12 must stage F11 before measuring restoration")
            staged = scenarios["F11"]
            scenario = Scenario(sid, kind, targets, staged.endpoints, staged.cut,
                                staged.fault_path, "primary", "available")
        else:
            if kind == "router-isolation":
                require(len(targets) == 1 and targets[0] in providers and targets[0] not in PES,
                        f"{sid}: expected one core router")
                cut = [link for link in backbone if any(end["device"] == targets[0] for end in link["endpoints"])]
                endpoints = [end for link in cut for end in link["endpoints"] if end["device"] == targets[0]]
            else:
                require((kind, len(targets)) in {("link", 1), ("dual-link", 2)}
                        and all(target in by_id for target in targets), f"{sid}: invalid backbone link target")
                cut = [by_id[target] for target in targets]
                endpoints = [end for link in cut for end in link["endpoints"]]
            for end in endpoints:
                require(end["device"] in providers and re.fullmatch(r"eth[1-9][0-9]*", end["interface"]),
                        f"{sid}: invalid data-plane endpoint {end}")
            cut_ids = frozenset(link["id"] for link in cut)
            path = next((path for path, ids in paths.items() if not ids & cut_ids), "disconnected")
            require(kind != "dual-link" or path == "disconnected", f"{sid}: dual fault must cut both paths")
            require(kind != "router-isolation" or len(endpoints) == 2, f"{sid}: missing core interface")
            scenario = Scenario(sid, kind, targets, tuple((e["device"], e["interface"]) for e in endpoints),
                                cut_ids, path, path, "unavailable" if path == "disconnected" else "available")
        require((row["path"], row["service"]) == (scenario.expected_path, scenario.service),
                f"{sid}: expected routing or service contradicts inventory")
        scenarios[sid] = scenario
    require(set(scenarios) == {f"F{i:02d}" for i in range(1, 13)}
            and [s.kind for s in sorted(scenarios.values(), key=lambda item: item.id)] ==
            ["link"] * 6 + ["router-isolation"] * 4 + ["dual-link", "restoration"]
            and len({s.targets for s in scenarios.values() if s.kind == "link"}) == len(backbone)
            and {s.targets[0] for s in scenarios.values() if s.kind == "router-isolation"} == providers.keys() - set(PES),
            "Failure catalog must cover all six backbone links, four core routers, dual failure, and restoration")
    for i, link in enumerate(backbone, 1):
        require(scenarios[f"F{i:02d}"].targets == (link["id"],), "Link scenario IDs must follow inventory order")
    for i, core in enumerate(sorted(set(providers) - set(PES)), 7):
        require(scenarios[f"F{i:02d}"].targets == (core,), "Router scenario IDs must follow core router order")
    return scenarios, defaults["measurement"]


def checked_deployment(profile, devices, *, allowed_profiles=VPN_PROFILES):
    label = "A VPN profile is required" if allowed_profiles == VPN_PROFILES else "An eligible lab profile is required"
    require(profile is None or profile in allowed_profiles, label)
    state = active(profile)
    require(state is not None and state["profile"] in allowed_profiles, "No eligible recorded VPN deployment")
    expected = {d["runtime_name"] for d in devices.values()}
    require(set(state["nodes"]) == expected, "Recorded nodes do not match inventory")
    nodes, net = owned(state)
    require(nodes.keys() == expected and all(node["State"]["Running"] for node in nodes.values())
            and net and net["Internal"] and net["Driver"] == "bridge"
            and set(net.get("Containers") or {}) == {n["Id"] for n in nodes.values()},
            "Missing or unexpected owned lab resources")
    return state, {name: nodes[d["runtime_name"]] for name, d in devices.items()}, net


def stamp():
    return {"mono_ns": time.monotonic_ns(), "wall_ns": time.time_ns()}


class Interrupted(ValueError):
    """A signal requested the normal cleanup path."""


@contextmanager
def handle_signals():
    previous = {}
    interrupted = False

    def stop(signum, _frame):
        nonlocal interrupted
        if not interrupted:
            interrupted = True
            raise Interrupted(f"Interrupted by {signal.Signals(signum).name}")

    try:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[signum] = signal.signal(signum, stop)
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


@contextmanager
def finish_cleanup():
    """Let journal updates and rollback finish even if the operator repeats a signal."""
    previous = {sig: signal.signal(sig, signal.SIG_IGN)
                for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


class FaultJournal:
    """Write each undo record before the corresponding mutation."""

    def __init__(self, state, nodes, links, sites, command):
        self.state, self.nodes, self.command = state, nodes, command
        self.path = topology_path(state).with_name(FAULT_JOURNAL)
        self.links = {(e["device"], e["interface"]): e["ipv4"]
                      for link in backbone_links(links) for e in link["endpoints"]}
        self.routes = {(site.ce, other.probe): site.pe_ip
                       for site in sites.values() for other in sites.values()
                       if site.pe != other.pe and site.vrf != other.vrf}
        self.entries = []
        require(not self.path.parent.is_symlink() and not self.path.is_symlink(),
                "Invalid journal path inside deployment")
        if self.path.exists():
            record = json.loads(self.path.read_text())
            require((record["token"], record["profile"], record["daemon"])
                    == (state["token"], state["profile"], state["daemon"]), "Journal ownership mismatch")
            self.entries = record["entries"]
            require(isinstance(self.entries, list), "Invalid journal entries")

    def persist(self):
        temporary = self.path.with_suffix(".tmp")
        if self.entries:
            require(not temporary.is_symlink(), "Unsafe temporary journal path")
            with temporary.open("w") as stream:
                json.dump({**{key: self.state[key] for key in ("token", "profile", "daemon")},
                           "entries": self.entries}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        else:
            self.path.unlink(missing_ok=True)
        descriptor = os.open(self.path.parent, os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def link(self, name, port, *, expected_index=None):
        require((name, port) in self.links, f"Unauthorized fault endpoint {name}:{port}")
        row, = self.command(self.nodes[name], "ip", "-d", "-j", "address", "show", "dev", port)
        require(row["ifname"] == port and row["linkinfo"]["info_kind"] == "veth" and not row.get("master")
                and {f"{a['local']}/{a['prefixlen']}" for a in row["addr_info"] if a["family"] == "inet"}
                == {self.links[name, port]}, f"{name}:{port} does not match the owned backbone endpoint")
        require(expected_index is None or row["ifindex"] == expected_index, f"{name}:{port} was recreated")
        return row

    def identity(self, name):
        node = self.nodes[name]
        return {"container": node["Id"], "namespace": node["NetworkSettings"]["SandboxKey"],
                "started": node["State"]["StartedAt"]}

    def inject(self, scenario):
        require(not self.entries, "Finish pending recovery before injecting a fault")
        rows = [(name, port, self.link(name, port)) for name, port in scenario.endpoints]
        # Journal the complete original state before the first mutation.
        for name, port, row in rows:
            self.entries.append({"type": "link", "device": name, "resource": port,
                                 "identity": self.identity(name), "ifindex": row["ifindex"],
                                 "was_up": "UP" in row["flags"]})
        self.persist()
        changes = [entry for entry in self.entries if entry["was_up"]]
        if scenario.kind == "router-isolation" and changes:
            name = changes[0]["device"]
            require(all(e["device"] == name for e in changes), "Router isolation crossed namespaces")
            batch = "".join(f"link set dev {entry['resource']} down\n" for entry in changes)
            self.command(self.nodes[name], "ip", "-batch", "-", decode=False, data=batch)
        else:
            for entry in changes:
                self.command(self.nodes[entry["device"]], "ip", "link", "set", "dev", entry["resource"],
                             "down", decode=False)
        for name, port, row in rows:
            require("UP" not in self.link(name, port, expected_index=row["ifindex"])["flags"],
                    f"{name}:{port} remained administratively up")

    def exact_routes(self, name, destination):
        return self.command(self.nodes[name], "ip", "-4", "-j", "route", "show", "table", "main", "exact", destination)

    @contextmanager
    def isolation_route(self, site, other):
        name, destination, gateway = site.ce, other.probe, site.pe_ip
        require(self.routes.get((name, destination)) == gateway and not self.exact_routes(name, destination),
                f"{name}: ambiguous temporary route to {destination}")
        entry = {"type": "route", "device": name, "resource": destination, "identity": self.identity(name),
                 "gateway": gateway}
        try:
            self.entries.append(entry)
            self.persist()
            self.command(self.nodes[name], "ip", "-4", "route", "add", destination,
                         "via", gateway, "proto", ROUTE_PROTOCOL, decode=False)
            yield
        finally:
            self.restore(entries=[entry] if entry in self.entries else [])

    def undo(self, entry):
        name, resource = entry["device"], entry["resource"]
        require(name in self.nodes and entry["identity"] == self.identity(name),
                f"{name} container or namespace changed since the fault")
        if entry["type"] == "link":
            require(type(entry["was_up"]) is bool and type(entry["ifindex"]) is int, "Invalid link journal entry")
            up = entry["was_up"]
            row = self.link(name, resource, expected_index=entry["ifindex"])
            if up != ("UP" in row["flags"]):
                self.command(self.nodes[name], "ip", "link", "set", "dev", resource,
                             "up" if up else "down", decode=False)
            require(up == ("UP" in self.link(name, resource, expected_index=entry["ifindex"])["flags"]),
                    "Interface flag did not restore")
        else:
            gateway = entry.get("gateway")
            require(entry["type"] == "route" and gateway is not None and self.routes.get((name, resource)) == gateway,
                    f"Unauthorized route recovery for {name}:{resource}")
            present = self.exact_routes(name, resource)
            if present:
                require(len(present) == 1 and present[0].get("gateway") == gateway
                        and str(present[0].get("protocol")) == ROUTE_PROTOCOL,
                        f"{name}:{resource} no longer matches the journalled route")
                self.command(self.nodes[name], "ip", "-4", "route", "del", resource,
                             "via", gateway, "proto", ROUTE_PROTOCOL, decode=False)
                require(not self.exact_routes(name, resource), "Temporary CE route remains")

    def restore(self, entries=None):
        errors = []
        with finish_cleanup():
            for entry in reversed(list(self.entries if entries is None else entries)):
                try:
                    self.undo(entry)
                except Exception as exc:
                    errors.append(f"{entry.get('device')}:{entry.get('resource')}: {exc}")
                else:
                    self.entries.remove(entry)
                    self.persist()
        require(not errors, f"Recovery incomplete. Pending resources in {self.path}: " + "; ".join(errors))
