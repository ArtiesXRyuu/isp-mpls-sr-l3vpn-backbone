#!/usr/bin/env python3
"""Run explicit static, offline, or pinned parser test stages."""

from argparse import ArgumentParser
from pathlib import Path
import os
import shutil
import signal
import subprocess
import sys

from test_results import Report, Stage, new_directory, normalize_junit
from validate_topology import ROOT


def make(*targets):
    return ("make", "--no-print-directory", f"PYTHON={sys.executable}", *targets)


def tool(name):
    sibling = Path(sys.executable).with_name(name)
    return str(sibling) if sibling.is_file() else shutil.which(name) or name


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def execute(report, stage, *, timeout=300, expected=(), env=None):
    evidence = stage.id + ".log"
    clock = report.begin(stage.id, evidence)
    try:
        with (report.directory / evidence).open("w", encoding="utf-8") as log:
            try:
                with subprocess.Popen(stage.command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                      start_new_session=True, env=env) as proc:
                    try:
                        code = proc.wait(timeout=timeout)
                    except BaseException:
                        stop(proc)
                        raise
            except FileNotFoundError as exc:
                return report.complete(stage.id, clock, 2, reason=f"Required command unavailable: {exc.filename}")
    except subprocess.TimeoutExpired:
        return report.complete(stage.id, clock, 1, reason=f"Stage timed out after {timeout}s")
    except KeyboardInterrupt:
        report.complete(stage.id, clock, 130, reason="Execution interrupted")
        raise
    junit = report.directory / "pytest.xml"
    if stage.id == "pytest" and junit.is_file():
        try:
            normalize_junit(junit)
        except ValueError as exc:
            junit.replace(report.directory / "pytest.invalid-junit")
            return report.complete(stage.id, clock, 1, process_code=code, reason=str(exc))
    missing = [name for name in expected if not (report.directory / name).is_file()]
    if code == 0 and missing:
        return report.complete(stage.id, clock, 1, process_code=0,
                               reason="Expected evidence missing: " + ", ".join(missing))
    reason = None
    if code:
        reason = "Command failed. See " + evidence
        # Only dedicated prerequisite commands use exit 2 to indicate a blocked stage.
        if code == 2 and stage.id in {"parser-image", "parser-assets", "preflight", "actionlint"}:
            log_text = (report.directory / evidence).read_text(encoding="utf-8", errors="replace")
            reason = next((line.strip() for line in log_text.splitlines() if line.startswith("BLOCKED ")), reason)
        else:
            effective = 1 if code == 2 else code
            return report.complete(stage.id, clock, effective, process_code=code, reason=reason)
    return report.complete(stage.id, clock, code, reason=reason)


def static_plan():
    return [
        Stage("inventory-static", "PART 01–08", "static", make("validate-static")),
        Stage("ruff", "PART 09", "static", (tool("ruff"), "check", "scripts", "tests", "conftest.py")),
        Stage("shellcheck-bash", "PART 09", "static", (tool("shellcheck"), "scripts/preflight.sh")),
        Stage("shellcheck-sh", "PART 09", "static", (tool("shellcheck"), "--shell=sh", *map(str, sorted(
            ROOT.glob("configs/*/*.sh"))))),
        Stage("shellcheck-daemons", "PART 09", "static", (tool("shellcheck"), "--shell=sh", "--exclude=SC2034",
              *map(str, sorted(ROOT.glob("configs/*/daemons*"))))),
        Stage("yamllint", "PART 09", "static", (tool("yamllint"), "-s", "inventory", ".github/workflows",
              "topology.clab.yml", ".yamllint.yml", ".github/actionlint.yaml")),
        Stage("actionlint", "PART 09", "security", (sys.executable, "scripts/validate_ci_assets.py", "workflows")),
        Stage("git-whitespace", "PART 09", "static", (sys.executable, "scripts/validate_ci_assets.py", "whitespace")),
        Stage("mermaid", "PART 09", "static", ("node", "ci/validate_assets.mjs", "diagrams")),
    ]


def offline_plan(directory, mode):
    match = {"unit": "unit", "regression": "regression"}.get(mode, "offline")
    command = [sys.executable, "-m", "pytest", "-m", f"{match} and not runtime and not integration",
               f"--junitxml={directory / 'pytest.xml'}"]
    if mode in {"coverage", "ci", "offline"}:
        command.extend(("--cov=scripts", "--cov-branch", "--cov-report=term-missing",
                        f"--cov-report=xml:{directory / 'coverage.xml'}",
                        f"--cov-report=html:{directory / 'coverage-html'}"))
    return Stage("pytest", "PART 06–09", "offline", tuple(command))


def parser_plan(directory):
    assets = (sys.executable, "scripts/validate_ci_assets.py")
    return [
        Stage("parser-image", "PART 08–09", "parser", (*assets, "verify-image")),
        Stage("frr-parser", "PART 03–09", "parser", make("validate-frr")),
        Stage("frr-negative", "PART 09", "parser", (*assets, "negative")),
        Stage("parser-assets", "PART 02–09", "parser", (*assets, "fetch", str(directory / "tools"))),
        Stage("topology-schema", "PART 02–09", "parser", (*assets, "topologies", str(directory / "tools"))),
    ]


def run_suite(mode):
    directory = new_directory(mode)
    if mode == "parser":
        stages = parser_plan(directory)
    else:
        stages = static_plan() if mode in {"lint", "static", "ci", "offline"} else []
        if mode not in {"lint", "static"}:
            stages.append(offline_plan(directory, mode))
        if mode in {"ci", "offline"}:
            stages.extend((
                Stage("generate", "PART 08–09", "static", make("generate-all")),
                Stage("determinism", "PART 08–09", "offline",
                      (sys.executable, "scripts/validate_ci_assets.py", "determinism")),
                Stage("generated-drift", "PART 08–09", "static", make("check-generated", "REPORT_FORMAT=json")),
            ))
    report = Report(directory, mode, "parser" if mode == "parser" else "offline", stages)
    print(f"Test report: {directory.relative_to(ROOT)}", flush=True)
    for stage in stages:
        if stage.id in {"frr-parser", "frr-negative"} and report.stages["parser-image"].status != "PASS":
            report.skip(stage.id, "Pinned image prerequisite did not pass")
            continue
        if stage.id == "topology-schema" and report.stages["parser-assets"].status != "PASS":
            report.skip(stage.id, "Verified Containerlab assets are unavailable")
            continue
        expected = ()
        if stage.id == "pytest":
            expected = ("pytest.xml",)
            if mode in {"coverage", "ci", "offline"}:
                expected += ("coverage.xml", "coverage-html/index.html")
        env = {**os.environ, "COVERAGE_FILE": str(directory / ".coverage")} if stage.id == "pytest" else None
        execute(report, stage, expected=expected, env=env,
                timeout=420 if stage.id in {"frr-parser", "parser-image"} else 300)
        if stage.id == "pytest" and "coverage.xml" in expected:
            for line in (directory / "pytest.log").read_text(encoding="utf-8").splitlines():
                if line.startswith("TOTAL "):
                    print(line)
    return report.exit_code


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("static", "lint", "unit", "regression", "offline", "coverage", "parser", "ci"))
    try:
        sys.exit(run_suite(parser.parse_args().mode))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"FAIL {exc}")
