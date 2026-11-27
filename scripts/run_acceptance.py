#!/usr/bin/env python3
"""Run an explicitly authorized Linux acceptance campaign under the lab lock."""

from argparse import ArgumentParser
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import json
import math
import os
import signal
import subprocess
import sys
import time
from uuid import uuid4

from automation.healthcheck import inspect_deployment
from automation.inventory_model import read_inventory
from automation.manifest import safe_path
from automation.profiles import PROFILES, VPN_PROFILES
import lab
from compare_resilience import compare
from fault_injection import Interrupted, finish_cleanup, handle_signals
from release_evidence import identity, write_receipt
from run_tests import execute, make
from test_isis import test_isis
from test_ldp import test_ldp
from test_l3vpn import test_l3vpn
from test_resilience import configured, recover
from test_results import Report, Stage, latest_acceptance, new_directory
from test_sr_mpls import test_sr_mpls
from validate_topology import ROOT, require


PHASES = {"base": "PART 02", "isis": "PART 03", "ldp": "PART 04", "ldp-vpn": "PART 05", "sr-mpls": "PART 06"}
PROFILE_TESTS = {"isis": test_isis, "ldp": test_ldp, "ldp-vpn": test_l3vpn, "sr-mpls": test_sr_mpls}
STEPS = ("deploy", "health", "test", "evidence", "cleanup")
READINESS_TIMEOUT = 120.0
READINESS_INTERVAL = 2.0


class RuntimeBlocked(ValueError):
    """A live acceptance prerequisite cannot be satisfied."""


def plan(profiles, resilience):
    assets = (sys.executable, "scripts/validate_ci_assets.py")
    rows = [
        Stage("inventory-static", "PART 01–08", "static", make("validate-static")),
        Stage("generate", "PART 08", "static", make("generate-all")),
        Stage("drift", "PART 08", "static", make("check-generated", "REPORT_FORMAT=json")),
        Stage("parser-image", "PART 08", "parser", (*assets, "verify-image")),
        Stage("parser", "PART 02–08", "parser", make("validate-frr")),
        Stage("preflight", "PART 02", "integration", ("bash", "scripts/preflight.sh")),
        Stage("empty", "PART 02", "security", ("run_acceptance.ensure_empty",)),
    ]
    for profile in profiles:
        for step in STEPS:
            action = {"deploy": "lab.deploy", "health": "automation.healthcheck.inspect_deployment",
                      "test": PROFILE_TESTS[profile].__module__ if profile in PROFILE_TESTS else "lab.prepare_test",
                      "evidence": "lab.status", "cleanup": "lab.destroy"}[step]
            rows.append(Stage(f"{profile}-{step}", PHASES[profile], "runtime", (action, profile), profile))
    rows.append(Stage("resilience", "PART 07", "resilience", ("compare_resilience.compare", resilience),
                      required=resilience != "none"))
    rows.append(Stage("final-cleanup", "PART 02–09", "security", ("run_acceptance.ensure_empty",)))
    return rows


@contextmanager
def capture_log(path, seconds):
    def timed_out(_number, _frame):
        raise TimeoutError(f"Stage timed out after {seconds}s")

    sys.stdout.flush()
    sys.stderr.flush()
    previous = signal.signal(signal.SIGALRM, timed_out)
    saved = [os.dup(fd) for fd in (1, 2)]
    try:
        with path.open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
            for fd in (1, 2):
                os.dup2(log.fileno(), fd)
            signal.setitimer(signal.ITIMER_REAL, seconds)
            try:
                yield
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
    finally:
        signal.signal(signal.SIGALRM, previous)
        for fd, original in enumerate(saved, 1):
            os.dup2(original, fd)
            os.close(original)


def invoke(report, key, operation, *, timeout=900, cleanup=False, evidence=None):
    path = report.directory / (key + ".log")
    clock = report.begin(key, evidence or path.name)
    code, reason = 0, None
    try:
        with capture_log(path, timeout):
            operation()
    except RuntimeBlocked as exc:
        code, reason = 2, str(exc)
    except (Interrupted, KeyboardInterrupt):
        report.complete(key, clock, 130, reason="Execution interrupted")
        raise
    except Exception as exc:
        # Keep failed profile diagnostics for the operator and continue through ownership-checked cleanup.
        code, reason = 1, str(exc) or type(exc).__name__
    return report.complete(key, clock, code, reason=reason, cleanup=("PASS" if code == 0 else "FAIL") if cleanup else None)


def tagged_resources():
    return (
        lab.output("docker", "ps", "-a", "--filter", f"label={lab.OWNER}", "--format", "{{.Names}}").splitlines(),
        lab.output("docker", "network", "ls", "--filter", f"label={lab.OWNER}", "--format", "{{.Name}}").splitlines(),
    )


def ensure_empty(*, initial=False):
    if initial:
        try:
            lab.local_docker()
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            raise RuntimeBlocked(f"Local Docker unavailable: {exc}") from exc
    state = lab.active()
    containers, networks = tagged_resources()
    if state or containers or networks:
        detail = f"active record={bool(state)}, lab containers={containers}, lab networks={networks}"
        if initial:
            raise RuntimeBlocked(f"Pre-existing lab resources remain untouched: {detail}")
        raise ValueError(f"Lab resources remain after cleanup: {detail}")
    print("PASS no active deployment record or labeled lab resources")


def owned_trial(profile, token, *, required=True):
    state = lab.active()
    require(not state or state["token"] == token and state["profile"] == profile,
            "Refusing to operate on a deployment not created by this test stage")
    require(state is not None or not required, "Trial deployment record is missing")
    return state


def qualify_profile(profile, token):
    owned_trial(profile, token)
    args = lab.prepare_test(profile)
    if profile not in PROFILE_TESTS:
        return
    blockers = PROFILE_TESTS[profile](*args)
    if blockers:
        blocked = [blockers] if isinstance(blockers, str) else blockers
        raise RuntimeBlocked("; ".join(blocked))


def clean_profile(profile, token):
    state = owned_trial(profile, token, required=False)
    if state:
        if lab.topology_path(state).with_name(lab.FAULT_JOURNAL).exists():
            recover(profile)
        lab.destroy(state)
    ensure_empty()


def wait_for_readiness(report, profile, token, timeout, interval):
    name = f"{profile}-state.json"
    path = report.directory / name
    deadline = time.monotonic() + timeout
    attempts = 0
    while True:
        attempts += 1
        try:
            outcome = inspect_deployment(owned_trial(profile, token))
        except Interrupted:
            raise
        except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
            # Preserve the last completed observation if the next sample was interrupted by the alarm.
            if not path.exists() or not isinstance(exc, TimeoutError):
                report.save(name, json.dumps({"status": "FAIL", "reason": str(exc), "attempts": attempts}) + "\n")
            raise
        outcome["attempts"] = attempts
        report.save(name, json.dumps(outcome, indent=2) + "\n")
        if outcome["status"] == "PASS":
            return
        require(outcome.get("readiness") == "PENDING", f"{profile} structural health failure. See {path.name}")
        remaining = deadline - time.monotonic()
        require(remaining > 0, f"{profile} readiness timed out after {attempts} observations. See {path.name}")
        time.sleep(min(interval, remaining))


def run_profile(report, profile, readiness_timeout=READINESS_TIMEOUT, readiness_interval=READINESS_INTERVAL):
    token = uuid4().hex
    success = False

    def evidence():
        state = owned_trial(profile, token, required=False)
        if state:
            print(f"Deployment evidence: {lab.topology_path(state).parent.relative_to(ROOT)}")
            lab.status(state)
            if state.get("schema") == 2:
                (report.directory / f"{profile}-deployment.json").write_text(
                    json.dumps(identity(state)) + "\n", encoding="utf-8")
        else:
            raise RuntimeBlocked("No trial deployment was created")

    try:
        success = invoke(report, f"{profile}-deploy", lambda: lab.deploy(profile=profile, token=token))
        if success:
            success = invoke(report, f"{profile}-health",
                             lambda: wait_for_readiness(report, profile, token, readiness_timeout, readiness_interval),
                             timeout=readiness_timeout)
            if success:
                success = invoke(report, f"{profile}-test", lambda: qualify_profile(profile, token))
            else:
                report.skip(f"{profile}-test", "Profile health did not pass")
        else:
            for step in ("health", "test"):
                report.skip(f"{profile}-{step}", "Profile deployment did not pass")
    finally:
        with finish_cleanup():
            try:
                evidence_ok = invoke(report, f"{profile}-evidence", evidence)
            finally:
                cleanup_ok = invoke(report, f"{profile}-cleanup", lambda: clean_profile(profile, token),
                                    timeout=240, cleanup=True)
    return success and evidence_ok, cleanup_ok


def comparison(report, mode):
    catalog = read_inventory()
    scenarios = ["F02"] if mode == "smoke" else list(catalog.scenarios)
    params = configured(catalog.measurement, {"repetitions": 1} if mode == "smoke" else {})
    directory = report.directory / "comparison-live"
    ok = compare(params, scenarios, root=directory)
    summary = json.loads((directory / "comparison.json").read_text(encoding="utf-8"))
    require(summary["kind"] == "runtime", "Comparison evidence was not produced by a runtime campaign")
    if not ok:
        outcomes = [item["status"] for item in summary["execution"].values()]
        if "FAIL" not in outcomes and "BLOCKED" in outcomes:
            raise RuntimeBlocked("Comparison prerequisite blocked. See comparison-live/comparison.json")
        raise ValueError("Resilience comparison failed. See comparison-live/comparison.json")
    verify_comparison(summary, directory, scenarios, params.repetitions)


def verify_comparison(summary, directory, scenarios, repetitions):
    outcomes = summary["execution"]
    require(set(outcomes) == set(VPN_PROFILES) and all(
        item["status"] == item["cleanup"] == "PASS" for item in outcomes.values()),
        "Incomplete resilience profile or cleanup evidence")
    groups = summary["groups"]
    expected = {(scenario, profile) for scenario in scenarios for profile in VPN_PROFILES}
    require(len(groups) == len(expected) and {(g["scenario"], g["profile"]) for g in groups} == expected,
            "Missing resilience scenario/profile evidence")
    for group in groups:
        trials = group["trials"]
        require(len(trials) == repetitions and {trial["repetition"] for trial in trials} == set(range(1, repetitions + 1)),
                "Missing resilience repetition evidence")
        for trial in trials:
            require(trial["status"] == trial["cleanup"] == "PASS" and set(trial["isolation"].values()) == {"PASS"}
                    and trial.get("evidence"), "Incomplete resilience trial or isolation evidence")
            path = safe_path(directory, f"{group['profile']}/{trial['evidence']}/trial.json")
            recorded = json.loads(path.read_text(encoding="utf-8"))
            require(recorded["status"] == "PASS" and recorded["profile"] == group["profile"]
                    and recorded["scenario"]["id"] == group["scenario"] and recorded["repetition"] == trial["repetition"],
                    "Mismatched recorded resilience trial")
            require(set(trial["phases"]) == {"fault", "restore"} and all(
                phase.get("sent_packets") and phase.get("lost_packets") is not None
                for phase in trial["phases"].values()), "Missing resilience measurements")


def run_acceptance(profiles, resilience, continue_on_failure, *,
                   readiness_timeout=READINESS_TIMEOUT, readiness_interval=READINESS_INTERVAL):
    require(math.isfinite(readiness_timeout) and math.isfinite(readiness_interval)
            and 0 < readiness_interval <= readiness_timeout, "Readiness requires 0 < interval <= finite timeout")
    mode = "runtime-all" if tuple(profiles) == PROFILES else f"runtime-{profiles[0]}"
    report = Report(new_directory("acceptance"), mode, "runtime", plan(profiles, resilience))
    print(f"Acceptance report: {report.directory.relative_to(ROOT)}", flush=True)
    if resilience == "none":
        report.skip("resilience", "Resilience mode was not requested or is outside this single-profile run")
    for item in ("inventory-static", "generate", "drift", "parser-image", "parser", "preflight"):
        stage = report.stages[item]
        if item == "preflight":
            # The preflight distinguishes a host blocker from failed test assertions.
            script = "bash scripts/preflight.sh || exit 2"
            env = {**os.environ, "LAB_PYTHON": sys.executable}
            stage.command = ("bash", "-c", script)
            good = execute(report, stage, timeout=90, env=env)
        else:
            good = execute(report, stage, timeout=420)
        if not good:
            for row in report.stages.values():
                if row.started_at is None and row.id != "resilience":
                    report.skip(row.id, f"Prerequisite {item} did not pass")
            if resilience != "none":
                report.skip("resilience", f"Prerequisite {item} did not pass")
            return report.exit_code

    try:
        with lab.locked(), handle_signals():
            if not invoke(report, "empty", lambda: ensure_empty(initial=True)):
                for row in report.stages.values():
                    if row.started_at is None and row.id != "resilience":
                        report.skip(row.id, "The empty deployment guard did not pass")
                if resilience != "none":
                    report.skip("resilience", "The empty deployment guard did not pass")
                return report.exit_code
            all_pass, safe_to_continue = True, True
            try:
                for profile in profiles:
                    if not safe_to_continue or not all_pass and not continue_on_failure:
                        for step in STEPS:
                            report.skip(f"{profile}-{step}", "Stopped after profile or cleanup failure")
                        continue
                    ok, safe_to_continue = run_profile(report, profile, readiness_timeout, readiness_interval)
                    all_pass = all_pass and ok
                if resilience != "none":
                    if all_pass and safe_to_continue:
                        invoke(report, "resilience", lambda: comparison(report, resilience),
                               timeout=14400 if resilience == "full" else 1800,
                               evidence="comparison-live/comparison.json")
                    else:
                        report.skip("resilience", "Both VPN profile baselines and safe cleanup must pass")
            finally:
                with finish_cleanup():
                    invoke(report, "final-cleanup", ensure_empty, timeout=60, cleanup=True)
    except (Interrupted, KeyboardInterrupt):
        for stage in report.stages.values():
            if stage.started_at is None and stage.id != "resilience":
                report.skip(stage.id, "Campaign was interrupted")
        return 130
    if tuple(profiles) == PROFILES and resilience == "full" and report.status == "PASS":
        report.runtime_acceptance = "PASS"
        report.write()
        try:
            write_receipt(report.directory)
        except (ValueError, KeyError, AttributeError, TypeError, OSError, subprocess.SubprocessError) as exc:
            report.runtime_acceptance = "OPEN"
            key = "evidence-seal"
            report.stages[key] = Stage(key, "PART 10", "security", ("release_evidence.write_receipt",))
            report.complete(key, report.begin(key), 1, reason=str(exc))
    return report.exit_code


def main():
    parser = ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--profile", choices=PROFILES)
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--report", action="store_true")
    parser.add_argument("--authorized", action="store_true", help="explicitly authorize deployment on this lab host")
    parser.add_argument("--resilience", choices=("none", "smoke", "full"), default="none")
    parser.add_argument("--continue-on-failure", action="store_true")
    parser.add_argument("--readiness-timeout", type=float, default=READINESS_TIMEOUT, help="seconds per profile")
    parser.add_argument("--readiness-interval", type=float, default=READINESS_INTERVAL, help="seconds between samples")
    args = parser.parse_args()
    try:
        if args.report:
            print((latest_acceptance() / "report.md").read_text(encoding="utf-8"), end="")
            return 0
        if not args.authorized:
            print("BLOCKED runtime requires explicit authorization via the runtime Make target or --authorized",
                  file=sys.stderr)
            return 2
        require(args.all or args.resilience == "none", "Resilience comparison requires --all")
        return run_acceptance(PROFILES if args.all else (args.profile,), args.resilience, args.continue_on_failure,
                              readiness_timeout=args.readiness_timeout, readiness_interval=args.readiness_interval)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"FAIL {exc}")


if __name__ == "__main__":
    sys.exit(main())
