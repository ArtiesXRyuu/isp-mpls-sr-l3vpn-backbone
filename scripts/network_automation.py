#!/usr/bin/env python3
"""Validate, generate, compare, and inspect the network automation inputs and outputs."""

from argparse import ArgumentParser
import json
import subprocess
import sys

import yaml

from automation.inventory_model import read_inventory
from automation.profiles import runtime_settings
from lab import ACTIVE, active, local_docker, locked, require_no_pending_recovery
from validate_topology import require


def main(args):
    if args.action == "containerlab-version":
        print(runtime_settings()["containerlab"]["version"])
        return 0
    if args.action == "validate-inventory":
        model = read_inventory()
        print(f"PASS {len(model.sources)} inventories, {len(model.devices)} devices, {len(model.links)} links, "
              f"{len(model.profiles)} profiles, and {len(model.scenarios)} fault scenarios")
        return 0
    if args.action in {"collect-state", "healthcheck"}:
        from automation.healthcheck import inspect_deployment

        local_docker()
        with locked():
            try:
                result = inspect_deployment(active(args.profile))
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
                result = {"status": "FAIL", "reason": str(exc), "runtime_acceptance": "NOT RUN"}
        if args.action == "collect-state" or args.format == "json":
            print(json.dumps(result, indent=2))
        else:
            print(f"{result['status']} {result.get('reason', result.get('profile', 'health check'))}")
            if "snapshot_integrity" in result:
                print(f"Configuration snapshot integrity: {result['snapshot_integrity']}")
                print(f"Pending recovery journal: {result['pending_recovery_journal']}")
                if not result["management"]["internal_owned_membership"]:
                    print(f"FAIL management network membership: {result['management']}")
                for node, row in result["nodes"].items():
                    for key, check in row["checks"].items():
                        if check["status"] == "FAIL":
                            print(f"FAIL {node} {key}: expected {check['expected']}, observed {check['observed']}")
        return int(result["status"] != "PASS")

    from automation.generate_configs import Generator, publish_generated
    from automation.report import check_generated, check_references, emit_drift, sync_references

    with locked():
        if args.action == "sync-generated":
            require(not ACTIVE.exists() and not ACTIVE.is_symlink(),
                    "Destroy the active deployment before synchronizing tracked configurations")
            require_no_pending_recovery()
        generator = Generator()
        profiles = list(generator.builds) if args.profile is None else [args.profile]
        require(all(profile in generator.builds for profile in profiles), f"Unknown profile {args.profile}")
        with generator.validated_references(parser=args.action == "validate-frr"):
            if args.action == "generate":
                publish_generated(generator, profiles)
                print(f"PASS generated {', '.join(profiles)} under generated/")
            elif args.action == "sync-generated":
                require(args.profile is None, "Reference synchronization always includes all profiles")
                print(f"PASS synchronized {sync_references(generator)} allowlisted files")
            elif args.action in {"check-generated", "check-references"}:
                drift = (check_generated(generator, profiles) if args.action == "check-generated"
                         else check_references(generator))
                emit_drift(drift, machine=args.format == "json")
                return int(bool(drift))
    return 0


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate-inventory", "generate", "check-generated", "check-references",
                        "sync-generated", "validate-frr", "collect-state", "healthcheck", "containerlab-version"))
    parser.add_argument("--profile")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    try:
        sys.exit(main(args))
    except ModuleNotFoundError as exc:
        sys.exit(f"FAIL missing {exc.name}. Install the pinned requirements in the selected Python environment.")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if args.format == "json" or args.action == "collect-state":
            print(json.dumps({"status": "FAIL", "error": str(exc)}))
            sys.exit(1)
        sys.exit(f"FAIL {exc}")
