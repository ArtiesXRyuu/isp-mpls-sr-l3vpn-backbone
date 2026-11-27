#!/usr/bin/env python3
"""Run identical resilience trials in isolated LDP and SR-MPLS deployments."""

from argparse import ArgumentParser
from pathlib import Path
import os
import subprocess
import sys
from tempfile import mkdtemp

import yaml

from automation.generate_configs import Generator
from automation.inventory_model import read_inventory
from fault_injection import Interrupted, handle_signals
from lab import RUNTIME, active, deploy, destroy, local_docker, locked
from resilience_reports import write_comparison
from test_resilience import add_parameters, configured, options, run_campaign
from validate_isis import VPN_PROFILES
from validate_topology import ROOT, require


def compare(params, scenarios):
    require(active() is None, "Comparison requires no active deployment. Finish or destroy the current lab first.")
    root = Path(mkdtemp(prefix="resilience-comparison-", dir=RUNTIME))
    print(f"Comparison evidence: {root}", flush=True)
    results = {}
    execution = {profile: {"status": "NOT RUN"} for profile in VPN_PROFILES}
    try:
        with handle_signals():
            preflight = subprocess.run(["bash", "scripts/preflight.sh"], cwd=ROOT, text=True,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90,
                                       env={**os.environ, "LAB_PYTHON": sys.executable})
            (root / "preflight.txt").write_text(preflight.stdout)
            if preflight.returncode:
                print("BLOCKED host preflight failed. See preflight.txt in the comparison directory.", flush=True)
                execution = {profile: {"status": "BLOCKED", "error": "Host preflight failed. See preflight.txt."}
                             for profile in VPN_PROFILES}
            else:
                generator = Generator()
                for profile in VPN_PROFILES:
                    cleanup_error = None
                    try:
                        deploy(profile=profile, generator=generator)
                        reports = run_campaign(profile, scenarios, params, root / profile)
                        results[profile] = reports
                        statuses = {report["status"] for report in reports}
                        status = "PASS" if statuses == {"PASS"} else "FAIL" if "FAIL" in statuses else "BLOCKED"
                        execution[profile] = {"status": status}
                    except Interrupted:
                        execution[profile] = {"status": "FAIL", "error": "Interrupted"}
                        raise
                    except Exception as exc:
                        execution[profile] = {"status": "FAIL", "error": str(exc)}
                    finally:
                        try:
                            destroy(active(profile))
                        except Exception as exc:
                            cleanup_error = str(exc)
                            execution[profile].update(status="FAIL", cleanup=cleanup_error)
                        else:
                            execution[profile]["cleanup"] = "PASS"
                    if cleanup_error or execution[profile]["status"] != "PASS":
                        break
    finally:
        write_comparison(root, scenarios, VPN_PROFILES, results, params, execution)
    return all(outcome["status"] == "PASS" for outcome in execution.values())


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", nargs="+", metavar="ID")
    add_parameters(parser)
    args = parser.parse_args()
    try:
        local_docker()
        with locked():
            model = read_inventory()
            catalog, defaults = model.scenarios, model.measurement
            scenarios = args.scenario or [f"F{i:02d}" for i in range(1, 11)]
            require(len(set(scenarios)) == len(scenarios) and all(s in catalog for s in scenarios),
                    "Invalid comparison scenario selection")
            return 0 if compare(configured(defaults, options(args)), scenarios) else 1
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
