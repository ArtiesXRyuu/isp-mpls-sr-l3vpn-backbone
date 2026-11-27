"""Validate and seal full, local runtime acceptance evidence for one clean revision."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
from tempfile import NamedTemporaryFile

from automation.generate_configs import Generator
from automation.manifest import BUILD_MANIFEST, digest, json_bytes, safe_path, verify_deployment
from automation.profiles import PROFILES, VPN_PROFILES
from validate_topology import ROOT, require


RECEIPT = "acceptance-receipt.json"
KEY = "runtime/.acceptance-key"
MAX_AGE = timedelta(days=30)
STEPS = ("deploy", "health", "test", "evidence", "cleanup")
PREFIXES = {"isis": "isis-tests-", "ldp": "ldp-tests-", "ldp-vpn": "l3vpn-tests-", "sr-mpls": "l3vpn-tests-"}
PHASES = ("primary", "alternate", "restored")


def git(root, *args):
    return subprocess.check_output(("git", *args), cwd=root, text=True, timeout=15).strip()


def identity(state):
    return {"token": state["token"], "manifest_sha256": state["manifest_sha256"]}


def json_file(root, name):
    path = safe_path(root, name)
    require(path.is_file(), f"Missing evidence: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def date(text):
    value = datetime.fromisoformat(text)
    require(value.utcoffset() == timedelta(0), "Evidence timestamps must use UTC")
    return value


def check_report(report, revision, image, now):
    require(report["evidence_kind"] == "runtime" and report["mode"] == "runtime-all"
            and report["status"] == report["runtime_acceptance"] == "PASS", "Full runtime acceptance has not passed")
    require(report["metadata"]["git_sha"] == revision and report["metadata"]["frr_image"] == image,
            "Acceptance revision or image does not match this checkout")
    stages = {row["id"]: row for row in report["stages"]}
    expected = {"inventory-static", "generate", "drift", "parser-image", "parser", "preflight", "empty",
                "resilience", "final-cleanup"} | {f"{profile}-{step}" for profile in PROFILES for step in STEPS}
    require(len(report["stages"]) == len(expected) and stages.keys() == expected, "Acceptance stage set is incomplete")
    for name, row in stages.items():
        require(row["status"] == "PASS" and row["exit_code"] == row["process_exit_code"] == 0 and row["evidence"],
                f"Stage {name} lacks successful evidence")
        require(date(row["started_at"]) <= date(row["ended_at"]) <= now, f"Invalid stage timestamps for {name}")
        if name.endswith("-cleanup"):
            require(row["cleanup"] == "PASS", f"Missing verified cleanup for {name}")
    start, end = date(stages["inventory-static"]["started_at"]), date(stages["final-cleanup"]["ended_at"])
    require(now - MAX_AGE <= start <= end, "Acceptance report is stale or has inconsistent dates")
    require(all(start <= date(row["started_at"]) <= date(row["ended_at"]) <= end for row in stages.values()),
            "An acceptance stage is outside the campaign time range")
    for profile in PROFILES:
        previous = start
        for step in STEPS:
            row = stages[f"{profile}-{step}"]
            require(row["profile"] == profile and date(row["started_at"]) >= previous, "Wrong profile or stage order")
            previous = date(row["ended_at"])
    return stages, start, end


def deployment(root, reference, profile, generator, revision, start, end, seen):
    token = reference["token"]
    require(re.fullmatch(r"[0-9a-f]{32}", token) and token not in seen, "Bad or reused deployment token")
    seen.add(token)
    directory = safe_path(root, f"runtime/{token}")
    state = {**reference, "profile": profile}
    manifest = verify_deployment(directory, state)
    require(manifest["git_commit"] == revision and manifest["git_dirty"] is False
            and start <= date(manifest["deployed_at"]) <= end, "Stale or dirty deployment evidence")
    build = generator.builds[profile][BUILD_MANIFEST]
    require(manifest["build_manifest_sha256"] == digest(build), f"{profile} inventory, template or configuration drift")
    require(not safe_path(directory, "fault-recovery.json").exists(), "Deployment still has pending recovery")
    return directory


def check_protocol_evidence(directory, profile, hosts):
    if profile == "base":
        return None
    candidates = list(directory.glob(PREFIXES[profile] + "*"))
    require(len(candidates) == 1, f"{profile}: missing or ambiguous protocol evidence")
    evidence = safe_path(directory, candidates[0].name)
    if profile == "isis":
        for phase in PHASES:
            for pe in ("PE1", "PE2"):
                json_file(evidence, f"{phase}/path-{'alternate' if phase == 'alternate' else 'primary'}-{pe}.json")
    elif profile == "ldp":
        for phase in PHASES:
            for names in ("PE1-PE2", "PE2-PE1"):
                data = json_file(evidence, f"{phase}/capture-{names}.json")
                require(data["icmp_identifier_sequence"] and len(data["egress"]) == 3, "Missing correlated MPLS trace")
            require(len(list((evidence / phase).glob("*.pcap"))) >= 6, "Missing LDP PCAPs")
    else:
        for phase in PHASES:
            for host in hosts:
                for kind, count in (("lan-packets", 20), ("df-packets", 2), ("cross-tenant-ingress-packets", 20)):
                    trace = json_file(evidence, f"{phase}/{host}/{kind}.json")
                    require(len(trace["echoes"]) == count, f"Missing {kind} observations for {host}")
                require(any((evidence / phase / host).glob("*.pcap")), f"Missing VPN PCAPs for {host}")
            if profile == "sr-mpls":
                for provider in ("PE1", "PE2", "P1", "P2", "P3", "P4"):
                    data = json_file(evidence, f"{phase}/no-ldp-{provider}.json")
                    require("ldpd=no" in data["daemons"].splitlines() and not data["pid"].strip()
                            and not data["port646"].strip(), "Missing proof of LDP absence")
    return evidence


def check_resilience(directory, profiles, scenarios, revision, image, start, end):
    summary = json_file(directory, "comparison.json")
    require(summary["kind"] == "runtime" and summary["parameters"]["repetitions"] == 3,
            "Full three-repetition runtime comparison is required")
    expected = {(p, s) for p in profiles for s in scenarios}
    groups = {(g["profile"], g["scenario"]): g for g in summary["groups"]}
    require(groups.keys() == expected and len(summary["groups"]) == len(expected), "Invalid resilience scope")
    for (profile, scenario), group in groups.items():
        require(len(group["trials"]) == 3 and {item["repetition"] for item in group["trials"]} == {1, 2, 3},
                f"Missing resilience repetitions for {profile}/{scenario}")
        for trial in group["trials"]:
            number = trial["repetition"]
            path = f"{profile}/{scenario}-{number:02d}"
            raw = json_file(directory, path + "/trial.json")
            require(raw["status"] == trial["status"] == raw["cleanup"]["status"] == trial["cleanup"] == "PASS"
                    and not raw["cleanup"]["pending"] and raw["profile"] == profile and raw["scenario"]["id"] == scenario
                    and raw["repetition"] == number and raw["parameters"] == summary["parameters"],
                    f"Invalid trial scope or recovery result: {path}")
            require(raw["metadata"]["git_sha"] == revision and raw["metadata"]["frr_image_digest"] == image.split("@")[1],
                    f"Trial revision or image mismatch: {path}")
            require(start.timestamp() <= raw["started"]["wall_ns"] / 1e9
                    <= raw["finished"]["wall_ns"] / 1e9 <= end.timestamp(), f"Stale trial: {path}")
            require(raw["isolation"] == dict.fromkeys(("baseline", "fault", "restored", "continuous"), "PASS")
                    and set(raw["phases"]) == {"fault", "restore"}, f"Missing isolation or recovery evidence: {path}")
            for name, phase in trial["phases"].items():
                require(phase["sent_packets"] > 0 and phase["lost_packets"] is not None,
                        f"Missing measured {name} traffic: {path}")
            require(any(safe_path(directory, path).glob("*.pcap")), f"Missing resilience PCAPs: {path}")
    require(set(summary["execution"]) == set(profiles), "Wrong resilience profiles")
    return summary["execution"]


def evidence_files(directory, root, now=None):
    require(not git(root, "status", "--porcelain"), "Release requires a clean checkout")
    revision = git(root, "rev-parse", "HEAD")
    generator = Generator(root)
    image = generator.model.runtime["frrouting"]["image"]
    report = json_file(directory, "report.json")
    stages, start, end = check_report(report, revision, image, now or datetime.now(timezone.utc))
    files = {safe_path(directory, name) for name in ("report.json", "report.md", "stages.xml", "stages.csv")}
    files.update(safe_path(directory, row["evidence"]) for row in stages.values())
    roots = []
    seen = set()
    hosts = [site.host for site in generator.model.sites.values()]
    for profile in PROFILES:
        reference = json_file(directory, f"{profile}-deployment.json")
        health = json_file(directory, f"{profile}-state.json")
        require(health["status"] == health["snapshot_integrity"] == "PASS" and health["profile"] == profile
                and health["deployment"] == reference["token"] and not health["pending_recovery_journal"]
                and len(health["nodes"]) == 14, "Missing verified profile health or snapshot evidence")
        runtime = deployment(root, reference, profile, generator, revision, start, end, seen)
        files.update(safe_path(directory, f"{profile}-{suffix}.json") for suffix in ("deployment", "state"))
        files.update((runtime / "deployment.json", runtime / "topology.clab.yml"))
        roots.append(runtime / "snapshot")
        detail = check_protocol_evidence(runtime, profile, hosts)
        if detail:
            roots.append(detail)
    comparison = safe_path(directory, "comparison-live")
    outcomes = check_resilience(comparison, VPN_PROFILES, generator.model.scenarios, revision, image, start, end)
    for profile, outcome in outcomes.items():
        require(outcome["status"] == outcome["cleanup"] == "PASS", "Comparison cleanup did not pass")
        runtime = deployment(root, outcome["deployment"], profile, generator, revision, start, end, seen)
        files.update((runtime / "deployment.json", runtime / "topology.clab.yml"))
        roots.append(runtime / "snapshot")
    roots.append(comparison)
    for base in roots:
        for candidate in base.rglob("*"):
            name = candidate.relative_to(root).as_posix()
            path = safe_path(root, name)
            require(path.is_file() or path.is_dir(), f"Unexpected evidence resource {name}")
            if path.is_file():
                files.add(path)
    return revision, files


def evidence_key(root, create=False):
    path = safe_path(root, KEY)
    if create and not path.exists():
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as stream:
                stream.write(secrets.token_bytes(32))
                stream.flush()
                os.fsync(stream.fileno())
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600, "Acceptance key must be owner-only")
        key = stream.read(33)
        require(len(key) == 32, "Invalid acceptance key")
    return key


def checksum(path):
    require(path.is_file() and not path.is_symlink(), f"Missing or unsafe receipt file: {path.name}")
    hashed = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            hashed.update(block)
    return hashed.hexdigest()


def write_receipt(directory, root=ROOT):
    revision, files = evidence_files(directory, root)
    payload = {"schema": 1, "scope": "full-live", "git_sha": revision,
               "files": {path.relative_to(root).as_posix(): checksum(path) for path in sorted(files)}}
    key = evidence_key(root, create=True)
    signed = {**payload, "hmac_sha256": hmac.new(key, json_bytes(payload), sha256).hexdigest()}
    with NamedTemporaryFile(dir=directory, delete=False) as stream:
        stream.write(json_bytes(signed))
        pending = Path(stream.name)
    try:
        pending.replace(safe_path(directory, RECEIPT))
    finally:
        pending.unlink(missing_ok=True)


def verify_receipt(directory, root=ROOT):
    document = json_file(directory, RECEIPT)
    tag = document.pop("hmac_sha256")
    actual = hmac.new(evidence_key(root), json_bytes(document), sha256).hexdigest()
    require(hmac.compare_digest(tag, actual) and document["schema"] == 1 and document["scope"] == "full-live",
            "Acceptance receipt signature or scope is invalid")
    revision, files = evidence_files(directory, root)
    require(document["git_sha"] == revision, "Receipt belongs to a different revision")
    expected = {path.relative_to(root).as_posix(): checksum(path) for path in sorted(files)}
    require(document["files"] == expected, "Acceptance evidence files changed after sealing")
