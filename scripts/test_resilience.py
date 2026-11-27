#!/usr/bin/env python3
"""Exercise reversible failures on an owned VPN lab and retain measurement evidence."""

from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
import platform
from shutil import which
import subprocess
import sys
from tempfile import mkdtemp
import time

import yaml

from convergence_metrics import changes, probe_metrics, probe_samples, stable_sequence, transition_bounds
from fault_injection import (FaultJournal, Interrupted, checked_deployment, handle_signals,
                             stamp)
from lab import containerlab_binary, active, deployment_inventory, locked, local_docker, output, test_base_network, topology_path
from mpls_capture import CaptureUnavailable, namespace_command
from resilience_evidence import Evidence, IsolationFailure, Poller, command, storage
from mpls_forwarding import verify_kernel_scope
from test_isis import address, verify_steady_state
from traffic_probe import Parameters, continuous, ensure_running, flows_for
from validate_isis import PROFILES
from validate_l3vpn import PES, opposite_pe
from validate_topology import require


class Blocked(ValueError):
    """The host or deployment cannot support the requested run."""


def runtime_tools(host):
    tools = {}
    for binary, args, signature in (
        ("nsenter", ["--version"], "util-linux"), ("ping", ["-V"], "iputils"),
        ("tcpdump", ["--version"], "tcpdump"),
    ):
        if not which(binary):
            raise Blocked(f"host {binary} is required")
        result = subprocess.run([binary, *args], capture_output=True, text=True, timeout=5)
        if result.returncode or signature not in result.stdout + result.stderr:
            raise Blocked(f"{binary} compatibility check failed ({signature} required)")
        tools[binary] = (result.stdout or result.stderr).splitlines()[0]
    qualify = subprocess.run(namespace_command(host, sys.executable, "-c",
                             "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_RAW,socket.IPPROTO_ICMP)"),
                             capture_output=True, text=True, timeout=10)
    if qualify.returncode:
        raise Blocked(f"Cannot open a raw ICMP socket in the owned lab namespace: {qualify.stderr.strip()}")
    return tools


def versions(evidence, tools):
    pe = evidence.nodes[PES[0]]
    image = pe["Config"]["Image"]
    require("@sha256:" in image, "PE image does not record a pinned digest")
    return {"git_sha": output("git", "rev-parse", "HEAD"), "os": platform.platform(),
            "kernel": platform.release(), "docker": output("docker", "version", "--format", "{{.Server.Version}}"),
            "containerlab": output(containerlab_binary(), "version"),
            "frr": command(pe, "vtysh", "-c", "show version", decode=False).splitlines()[0],
            "frr_image_digest": image.split("@", 1)[1], "tools": tools}


def matchers(evidence, path, cut):
    expected, metric = evidence.expected(path)
    checks = {(name, "adjacency"): lambda value, want=evidence.adjacency(name, cut): value == want
              for name in evidence.routers}
    if not evidence.sr:
        for name, peers in evidence.wire.items():
            live_ports = evidence.adjacency(name, cut)
            expected_sessions = {address(evidence.providers[peer]["loopback_ipv4"])
                                 for port, (peer, _) in peers.items() if port in live_ports}
            checks[name, "ldp"] = lambda value, want=expected_sessions: {
                peer for peer, state in value if state == "OPERATIONAL"} == want
    for pe in PES:
        far = opposite_pe(pe)
        if path == "disconnected":
            checks[pe, "rib"] = lambda value, far=far: far not in value
            checks[pe, "fib"] = lambda value, far=far: value.get(far) == []
            checks[pe, "lfib"] = lambda value, far=far: (far not in value or (
                not (value[far]["frr"] or {}).get("installed") and not value[far]["linux"]))
        else:
            checks[pe, "bgp"] = lambda value: (value.get("state"), value.get("pfxRcd"), value.get("pfxSnt")) == (
                "Established", 4, 4)
    for (name, far), (port, gateway, _) in expected.items():
        def check_rib(value, name=name, far=far, hop=(port, gateway)):
            entry = value.get(far)
            return bool(entry and [tuple(h) for h in entry["hops"]] == [hop]
                        and (name not in PES or entry["metric"] == metric))

        def check_fib(value, far=far, hop=(port, gateway)):
            return [(row.get("dev"), row.get("gateway")) for row in value.get(far, [])] == [hop]

        def check_lfib(value, far=far, hop=(port, gateway)):
            entry = value.get(far)
            return bool(entry and len(entry["linux"]) == 1 and entry["frr"] and entry["frr"].get("installed")
                        and [(r.get("interface", hop[0]), r.get("nexthop")) for r in entry["frr"]["nexthops"]
                             if r.get("installed")] == [hop]
                        and [(r.get("dev"), r.get("via", {}).get("host")) for r in entry["linux"]] == [hop])

        # A transit router has distinct destinations in each direction.
        for field, check in (("rib", check_rib), ("fib", check_fib), ("lfib", check_lfib)):
            previous = checks.get((name, field))
            checks[name, field] = check if previous is None else (
                lambda value, left=previous, right=check: left(value) and right(value))
    return checks


def ready_samples(stream, params, start, now):
    samples, _ = probe_samples(stream.events(), params.probe_timeout)
    return [sample for sample in samples if start <= sample[1] <= now - params.probe_timeout * 1e9]


def phase_ready(poller, streams, path, cut, start, params, duration=0):
    checks = matchers(poller.evidence, path, cut)
    deadline = start + int(params.recovery_window * 1e9)
    reasons = ["no polling sample"]
    while time.monotonic_ns() < deadline:
        ensure_running(streams)
        frame = poller.latest()
        now = time.monotonic_ns()
        if frame and frame["started"]["mono_ns"] >= start:
            reasons = [f"{name}:{field}" for (name, field), match in checks.items()
                       if (value := frame["nodes"][name]["state"].get(field)) is None or not match(value)]
            if not reasons and now - start >= duration * 1e9:
                for name, stream in streams.items():
                    latest = ready_samples(stream, params, start, now)[-params.stable_probes:]
                    if path == "disconnected":
                        good = len(latest) == params.stable_probes and all(s[2] is None for s in latest)
                    else:
                        good = stable_sequence(latest, params.stable_probes)[0] is not None
                    if not good:
                        reasons.append(name)
                if not reasons:
                    return stamp()
        time.sleep(min(params.interval, 0.1))
    raise ValueError(f"{path} failed to qualify within {params.recovery_window}s: {', '.join(reasons)}")


def control_metrics(poller, path, cut, start, end):
    checks = matchers(poller.evidence, path, cut)
    begin = start["mono_ns"]
    observations = {}
    detect = []
    for name in poller.evidence.routers:
        states = {}
        raw = [frame["nodes"][name] for frame in poller.frames]
        for field in ("adjacency", "rib", "fib", "lfib", "bgp", "ldp"):
            samples = [{**sample["observed"][field], "state": sample["state"]}
                       for sample in raw if field in sample["observed"]
                       and sample["observed"][field]["finished"]["mono_ns"] <= end["mono_ns"]]
            older = [sample for sample in samples if sample["finished"]["mono_ns"] <= begin
                     and field in sample["state"]]
            during = [sample for sample in samples if sample["finished"]["mono_ns"] > begin]
            relevant = older[-1:] + during
            if field in ("bgp", "ldp"):
                states[f"{field}_observations"] = changes(relevant, field, begin)
            match = checks.get((name, field))
            if match is None:
                continue
            old_matches = bool(older and match(older[-1]["state"][field]))
            bounds = transition_bounds(relevant, field, match, begin) if not old_matches else None
            states[field] = {"status": "observed" if bounds else
                             "already-matched-at-baseline" if old_matches else "not-observed",
                             "bounds": bounds}
            if field == "adjacency" and cut and older:
                old = older[-1]["state"][field]
                found = transition_bounds(relevant, field, lambda value: bool(set(old) - set(value)), begin)
                if found is not None:
                    detect.append({"router": name, **found})
        observations[name] = states
    return {"nodes": observations, "fault_detection": sorted(detect, key=lambda d: d["upper_ms"]),
            "requested_poll_interval_ms": poller.interval * 1000}


def phase_metrics(poller, streams, path, cut, start, end, observed, params):
    return {"path": path, "start": start, "end": end, "observed": observed,
            "flows": {name: probe_metrics(stream.events(), start["mono_ns"], end["mono_ns"],
                                          observed["mono_ns"], params) for name, stream in streams.items()},
            "control": control_metrics(poller, path, cut, start, end)}


def close_window(poller, streams, params, started, qualified, path, *, preserve_path=False):
    # Every comparison uses the same monotonic send window, even when evidence capture takes longer.
    ended = {"mono_ns": started["mono_ns"] + int(params.recovery_window * 1e9),
             "wall_ns": None}
    deadline = ended["mono_ns"] + int(params.probe_timeout * 1e9)
    while time.monotonic_ns() < deadline:
        ensure_running(streams)
        time.sleep(max(0, min(0.1, (deadline - time.monotonic_ns()) / 1e9)))
    ensure_running(streams)
    now = stamp()
    for name, stream in streams.items():
        full = ready_samples(stream, params, started["mono_ns"], now["mono_ns"])
        scored = [sample for sample in full if sample[1] < ended["mono_ns"]]
        require(scored and len(scored) >= params.stable_probes, f"{name}: insufficient scored traffic")
        if path == "disconnected":
            partition = [sample for sample in full if sample[1] >= qualified["mono_ns"]]
            require(len(partition) >= params.stable_probes and all(sample[2] is None for sample in partition),
                    f"{name}: incomplete partition observations or an Echo reply crossed the partition")
        else:
            require(all(stable_sequence(samples[-params.stable_probes:], params.stable_probes)[0] is not None
                        for samples in (scored, full)),
                    f"{name}: stable service not present at the end of the measurement window or phase")
    if preserve_path:
        checks = matchers(poller.evidence, "primary", frozenset())
        for frame in poller.frames:
            if not started["mono_ns"] <= frame["started"]["mono_ns"] < ended["mono_ns"]:
                continue
            for (node, field), match in checks.items():
                value = frame["nodes"][node]["state"].get(field)
                if field in {"rib", "fib", "lfib"} and value is not None:
                    require(match(value), f"{node} {field}: primary forwarding changed during an alternate-path cut")
    return ended, now


def run_trial(evidence, journal, scenario, repetition, params, root, metadata):
    directory = root / f"{scenario.id}-{repetition:02d}"
    directory.mkdir()
    result = {"metadata": metadata, "profile": evidence.profile, "scenario": asdict(scenario),
              "repetition": repetition, "started": stamp(), "status": "FAIL", "parameters": asdict(params),
              "phases": {}, "operations": {}, "cleanup": {"status": "NOT RUN"},
              "isolation": {"baseline": "NOT RUN", "fault": "NOT RUN", "restored": "NOT RUN",
                            "continuous": "NOT RUN"}}
    result["scenario"]["cut"] = sorted(scenario.cut)
    failure = None
    isolation_phase = "baseline"
    try:
        verify_kernel_scope(evidence.runtime_nodes, evidence.devices, evidence.backbone, directory)
        verify_steady_state(evidence.routers, evidence.providers, evidence.backbone, directory)
        with continuous(list(flows_for(evidence.sites)), evidence.nodes, directory, params.interval) as streams, \
                evidence.guard_access(streams, directory), \
                Poller(evidence, params.poll_interval, directory / "routing-polls.jsonl") as poller:
            result["probe_identities"] = {name: stream.identity for name, stream in streams.items()}
            start = stamp()
            phase_ready(poller, streams, "primary", frozenset(), start["mono_ns"], params, params.warmup)
            evidence.phase("primary", frozenset(), directory / "baseline", streams, journal, params.interval)
            phase_ready(poller, streams, "primary", frozenset(), stamp()["mono_ns"], params)
            result["isolation"]["baseline"] = "PASS"
            isolation_phase = "fault"
            injected = stamp()
            result["operations"]["fault"] = {"initiated": injected, "completed": None}
            fault_end = None
            try:
                journal.inject(scenario)
                result["operations"]["fault"]["completed"] = stamp()
                observed = phase_ready(poller, streams, scenario.fault_path, scenario.cut, injected["mono_ns"], params)
                evidence.phase(scenario.fault_path, scenario.cut, directory / "fault", streams, journal, params.interval)
                result["isolation"]["fault"] = "PASS"
                fault_end, fault_observed = close_window(
                    poller, streams, params, injected, observed, scenario.fault_path,
                    preserve_path=scenario.fault_path == "primary")
                result["phases"]["fault"] = phase_metrics(
                    poller, streams, scenario.fault_path, scenario.cut, injected, fault_end, fault_observed, params)
                result["operations"]["fault"]["qualified"] = observed
            finally:
                # Return administered interfaces before waiting on reporting or next-phase checks.
                restored = stamp()
                result["operations"]["restore"] = {"initiated": restored, "completed": None}
                journal.restore()
                result["operations"]["restore"]["completed"] = stamp()
                if fault_end is None:
                    result["phases"]["fault"] = phase_metrics(
                        poller, streams, scenario.fault_path, scenario.cut, injected, restored, restored, params)
            isolation_phase = "restored"
            ended = None
            try:
                normal = phase_ready(poller, streams, "primary", frozenset(), restored["mono_ns"], params)
                result["operations"]["restore"]["qualified"] = normal
                evidence.phase("primary", frozenset(), directory / "restored", streams, journal, params.interval)
                result["isolation"]["restored"] = "PASS"
                ended, observed = close_window(poller, streams, params, restored, normal, "primary")
            finally:
                now = stamp()
                result["phases"]["restore"] = phase_metrics(
                    poller, streams, "primary", frozenset(), restored, ended or now, observed if ended else now, params)
            isolation_phase = "continuous"
        result["isolation"]["continuous"] = "PASS"
        result["status"] = "PASS"
    except IsolationFailure as exc:
        result["isolation"][isolation_phase] = "FAIL"
        failure = exc
    except (Blocked, CaptureUnavailable) as exc:
        result["status"] = "BLOCKED"
        failure = exc
    except Exception as exc:
        failure = exc
    finally:
        try:
            journal.restore()
            result["cleanup"] = {"status": "PASS", "pending": []}
        except Exception as exc:
            result["cleanup"] = {"status": "FAIL", "error": str(exc), "pending": journal.entries}
            result["status"] = "FAIL"
        result["finished"] = stamp()
        result["error"] = str(failure) if failure is not None else None
        result["evidence"] = str(directory.relative_to(root))
        storage(directory / "trial.json", result)
    if isinstance(failure, Interrupted):
        raise failure
    return result


def configured(defaults, overrides):
    return Parameters(**{**defaults, **{key: value for key, value in overrides.items() if value is not None}})


def add_parameters(parser):
    for flag in ("interval", "probe-timeout", "warmup", "recovery-window", "poll-interval"):
        parser.add_argument("--" + flag, type=float)
    for flag in ("stable-probes", "repetitions"):
        parser.add_argument("--" + flag, type=int)


def options(args):
    return {key: getattr(args, key) for key in Parameters.__dataclass_fields__}


def run_campaign(profile, scenario_ids, params, root=None):
    from resilience_reports import write_campaign

    model = deployment_inventory(active(profile))
    devices, links, settings = model.devices, model.links, model.settings
    scenarios = model.scenarios
    require(scenario_ids and all(s in scenarios for s in scenario_ids), "Unknown or empty scenario selection")
    state, nodes, net = checked_deployment(profile, devices)
    profile = state["profile"]
    runtime = topology_path(state).parent
    evidence = Evidence(profile, nodes, devices, links, settings, net, inventory=model)
    journal = FaultJournal(state, nodes, links, evidence.sites, command)
    require(not journal.entries, "Pending fault recovery. Run make recover-fault first.")
    if root is None:
        root = Path(mkdtemp(prefix="resilience-live-", dir=runtime))
    else:
        root.mkdir()
    print(f"Resilience evidence: {root}", flush=True)
    results = []
    metadata = {"git_sha": output("git", "rev-parse", "HEAD"), "os": platform.platform(),
                "kernel": platform.release(), "docker": None, "containerlab": None, "frr": None,
                "frr_image_digest": None, "tools": None}
    pending = [(sid, repetition) for sid in scenario_ids for repetition in range(1, params.repetitions + 1)]
    blocker = None
    try:
        with handle_signals():
            metadata.update(versions(evidence, {}))
            metadata["tools"] = runtime_tools(nodes[next(iter(evidence.sites.values())).host])
            test_base_network(state, devices, links, settings)
            for sid, repetition in pending:
                result = run_trial(evidence, journal, scenarios[sid], repetition, params, root, metadata)
                results.append(result)
                print(f"{result['status']} {profile} {sid} repetition {repetition}"
                      + (f" — {result['error']}" if result["error"] else ""), flush=True)
                if result["status"] != "PASS":
                    break
    except (Exception, KeyboardInterrupt) as exc:
        blocker = {"message": str(exc), "status": "BLOCKED" if isinstance(exc, (Blocked, CaptureUnavailable)) else "FAIL"}
    finally:
        present = {(r["scenario"]["id"], r["repetition"]) for r in results}
        for sid, repetition in pending:
            if (sid, repetition) in present:
                continue
            observed = root / f"{sid}-{repetition:02d}" / "trial.json"
            results.append(json.loads(observed.read_text()) if observed.exists() else {
                "profile": profile, "scenario": {"id": sid}, "repetition": repetition,
                "status": blocker["status"] if blocker and not results else "NOT RUN", "parameters": asdict(params),
                "metadata": metadata, "error": blocker["message"] if blocker else "Previous trial did not pass",
                "cleanup": {"status": "NOT RUN"}, "phases": {}, "evidence": None})
        write_campaign(root, results)
    return results


def recover(profile=None):
    model = deployment_inventory(active(profile))
    state, nodes, _ = checked_deployment(profile, model.devices, allowed_profiles=PROFILES)
    journal = FaultJournal(state, nodes, model.links, model.sites, command)
    if not journal.entries:
        print("No fault recovery entries for the active deployment.")
        return
    journal.restore()
    print("PASS original interface flags restored and temporary CE routes removed.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--scenario", nargs="+", metavar="ID")
    parser.add_argument("--recover", action="store_true")
    add_parameters(parser)
    args = parser.parse_args()
    try:
        local_docker()
        with locked():
            if args.recover:
                recover(args.profile)
                return 0
            model = deployment_inventory(active(args.profile))
            scenarios, defaults = model.scenarios, model.measurement
            selected = args.scenario or list(scenarios)
            require(len(selected) == len(set(selected)), "Duplicate scenario selection")
            results = run_campaign(args.profile, selected, configured(defaults, options(args)))
        return 0 if all(row["status"] == "PASS" for row in results) else 1
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        print(f"{'BLOCKED' if isinstance(exc, Blocked) else 'FAIL'} {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
