"""Render runtime trials and profile comparisons without imputing missing samples."""

import csv
from dataclasses import asdict
from statistics import median

from resilience_evidence import storage


def write_csv(path, rows, fields):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def format_number(value):
    return f"{value:.3f}" if value is not None else "—"


def write_campaign(root, results):
    storage(root / "report.json", {"kind": "runtime", "trials": results})
    rows = []
    for trial in results:
        base = {"profile": trial["profile"], "scenario": trial["scenario"]["id"],
                "repetition": trial["repetition"], "status": trial["status"],
                "cleanup": trial["cleanup"]["status"], "error": trial.get("error")}
        if not trial["phases"]:
            rows.append(base)
        for phase, measured in trial["phases"].items():
            for flow, metrics in measured["flows"].items():
                rows.append({**base, "phase": phase, "path": measured["path"], "flow": flow,
                             **{key: metrics[key] for key in ("sent", "received", "lost", "loss_percent",
                                "first_success_ms", "stable_recovery_ms", "interruption",
                                "bracketing_send_window_ms", "max_observed_probe_gap_ms")},
                             **{f"rtt_{key}_ms": value for key, value in metrics["rtt_ms"].items()}})
    fields = ("profile", "scenario", "repetition", "status", "cleanup", "phase", "path", "flow",
              "sent", "received", "lost", "loss_percent", "first_success_ms", "stable_recovery_ms",
              "interruption", "bracketing_send_window_ms", "max_observed_probe_gap_ms", "rtt_min_ms",
              "rtt_mean_ms", "rtt_median_ms", "rtt_max_ms", "rtt_p95_ms", "rtt_p99_ms", "error")
    write_csv(root / "report.csv", rows, fields)
    lines = ["# Resilience run", "", "Elapsed times are in milliseconds. A dash represents unavailable evidence.", "",
             "| Profile | Scenario | Trial | Status | Fault path | Isolation | Cleanup | Evidence |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for trial in results:
        evidence = trial.get("evidence")
        phases = trial["phases"]
        isolation = ", ".join(f"{key} {value}" for key, value in trial.get("isolation", {}).items()) or "—"
        lines.append(f"| {trial['profile']} | {trial['scenario']['id']} | {trial['repetition']} | {trial['status']} | "
                     f"{phases.get('fault', {}).get('path', '—')} | {isolation} | {trial['cleanup']['status']} | "
                     f"{f'[{evidence}]({evidence}/trial.json)' if evidence else '—'} |")
    for trial in results:
        if trial.get("error"):
            lines.extend(("", f"**{trial['scenario']['id']} trial {trial['repetition']}** {trial['error']}"))
    lines += ["", "| Scenario | Trial | Phase | Flow | Lost/sent | First success (ms) | Stable recovery (ms) | Interruption |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        if "phase" in row:
            loss = f"{row['lost']}/{row['sent']}" if row.get("lost") is not None else "—"
            lines.append(f"| {row['scenario']} | {row['repetition']} | {row['phase']} | {row['flow']} | {loss} | "
                         f"{format_number(row['first_success_ms'])} | {format_number(row['stable_recovery_ms'])} | "
                         f"{row['interruption']} |")
    (root / "report.md").write_text("\n".join(lines) + "\n")


def trial_summary(trial):
    identity = {"repetition": trial["repetition"], "status": trial["status"],
                "cleanup": trial["cleanup"]["status"], "isolation": trial.get("isolation"),
                "error": trial.get("error"), "evidence": trial.get("evidence")}
    phases = {}
    for name, phase in trial["phases"].items():
        # Aggregate the four primary LAN flows. Leave unique-address probes in the per-trial records.
        flows = [flow for key, flow in phase["flows"].items() if key.endswith("-lan")]
        recovery = [flow["stable_recovery_ms"] for flow in flows]
        loss = [flow["lost"] for flow in flows]
        gaps = [flow["max_observed_probe_gap_ms"] for flow in flows]
        interruption = [flow["bracketing_send_window_ms"] for flow in flows]
        by_router = phase["control"]["nodes"]
        phases[name] = {"path": phase["path"],
                        "worst_stable_recovery_ms": max(recovery) if len(flows) == 4 and None not in recovery else None,
                        "lost_packets": sum(loss) if len(flows) == 4 and None not in loss else None,
                        "sent_packets": sum(flow["sent"] for flow in flows) if flows else None,
                        "max_probe_gap_ms": max((gap for gap in gaps if gap is not None), default=None),
                        "max_interruption_bracket_ms": max((v for v in interruption if v is not None), default=None),
                        "interruption": [flow["interruption"] for flow in flows],
                        "control": phase["control"],
                        "bgp_observations": {node: data["bgp_observations"] for node, data in by_router.items()
                                             if "bgp_observations" in data}}
    return {**identity, "phases": phases}


def write_comparison(root, scenarios, profiles, results, parameters, execution):
    groups = []
    rows = []
    for scenario in scenarios:
        for profile in profiles:
            trials = [trial_summary(r) for r in results.get(profile, []) if r["scenario"]["id"] == scenario]
            groups.append({"scenario": scenario, "profile": profile, "trials": trials})
            if not trials:
                rows.append({"scenario": scenario, "profile": profile, "status": execution[profile]["status"]})
            for trial in trials:
                for name, phase in trial["phases"].items() or [(None, {})]:
                    rows.append({"scenario": scenario, "profile": profile, "repetition": trial["repetition"],
                                 "phase": name, "status": trial["status"], "cleanup": trial["cleanup"],
                                 "isolation": (trial["isolation"] or {}).get("restored" if name == "restore" else name),
                                 **{key: phase.get(key) for key in ("path", "worst_stable_recovery_ms", "lost_packets",
                                    "sent_packets", "max_probe_gap_ms", "max_interruption_bracket_ms")}})
    storage(root / "comparison.json", {"kind": "runtime", "parameters": asdict(parameters), "execution": execution,
                                        "groups": groups})
    fields = ("scenario", "profile", "repetition", "phase", "status", "cleanup", "isolation", "path",
              "worst_stable_recovery_ms", "lost_packets", "sent_packets", "max_probe_gap_ms", "max_interruption_bracket_ms")
    write_csv(root / "comparison.csv", rows, fields)
    lines = ["# LDP and SR-MPLS resilience comparison", "",
             f"Probe interval {parameters.interval * 1000:g} ms. Requested poll interval {parameters.poll_interval * 1000:g} ms.",
             "Recovery is the median across complete passing trials of the slowest of the four LAN flows.",
             "The loss column sums transmissions scored in the fixed fault window.",
             "See the per-profile and JSON reports for routing bounds, BGP observations, isolation, and each repetition.", "",
             "| Scenario | Profile | Passing trials | Fault recovery (ms) | Restoration (ms) | Lost/sent |",
             "| --- | --- | --- | --- | --- | --- |"]
    for group in groups:
        passed = [trial for trial in group["trials"] if trial["status"] == "PASS"]
        complete = len(passed) == parameters.repetitions

        def recovery(phase):
            samples = [trial["phases"].get(phase, {}).get("worst_stable_recovery_ms") for trial in passed]
            return format_number(median(samples) if complete and None not in samples else None)

        loss = [trial["phases"].get("fault", {}).get("lost_packets") for trial in passed]
        sent = [trial["phases"].get("fault", {}).get("sent_packets") for trial in passed]
        counts = f"{sum(loss)}/{sum(sent)}" if complete and None not in loss + sent else "—"
        lines.append(f"| {group['scenario']} | {group['profile']} | {len(passed)}/{parameters.repetitions} | "
                     f"{recovery('fault')} | {recovery('restore')} | {counts} |")
    for profile, state in execution.items():
        lines.extend(("", f"**{profile}** {state['status']}" + (f" — {state['error']}" if state.get("error") else "")))
    (root / "comparison.md").write_text("\n".join(lines) + "\n")
