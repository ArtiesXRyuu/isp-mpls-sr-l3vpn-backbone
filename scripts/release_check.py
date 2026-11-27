#!/usr/bin/env python3
"""Run release checks without deploying or publishing anything."""

import subprocess
import sys

from release_evidence import git, verify_receipt
from run_tests import make
from test_results import latest_full_acceptance
from validate_topology import ROOT, require


def gate(name, action):
    try:
        action()
    except (ValueError, OSError, KeyError, AttributeError, TypeError, subprocess.SubprocessError) as exc:
        status = "BLOCKED" if name == "runtime-acceptance" else "FAIL"
        print(f"{status} {name} — {exc}", flush=True)
        return False
    print(f"PASS {name}", flush=True)
    return True


def code_readiness():
    require((ROOT / "VERSION").read_text(encoding="utf-8").strip() == "v1.0.0-rc.1", "Unexpected candidate version")
    require(not git(ROOT, "status", "--porcelain"), "Release requires a clean checkout")
    subprocess.run(make("validate-static"), cwd=ROOT, check=True, timeout=420)


def run():
    code = gate("code-readiness", code_readiness)
    offline = gate("offline-validation", lambda: subprocess.run(make("test-ci"), cwd=ROOT, check=True, timeout=600))
    parser = gate("pinned-parser", lambda: subprocess.run(make("test-parser"), cwd=ROOT, check=True, timeout=900))
    live = gate("runtime-acceptance", lambda: verify_receipt(latest_full_acceptance()))
    passed = code and offline and parser and live
    print(("PASS" if passed else "OPEN") + " stable-release-readiness")
    return 0 if passed else 2 if code and offline and parser else 1


if __name__ == "__main__":
    sys.exit(run())
