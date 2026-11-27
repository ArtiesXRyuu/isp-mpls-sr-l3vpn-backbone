"""Regression checks for host setup, fault handling, and the live release gate."""

from contextlib import contextmanager, nullcontext
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation.inventory_model import read_inventory
from automation.profiles import PROFILES
import host_setup
from release_evidence import KEY, RECEIPT, check_report, evidence_key, verify_receipt, write_receipt
import run_acceptance
from test_isis import primary_link_fault
import test_l3vpn as vpn


pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression, pytest.mark.security]


@pytest.mark.parametrize("action", ["modules", "system-packages", "docker-service"])
def test_no_host_admin_without_authorization(monkeypatch, action):
    monkeypatch.setattr(host_setup.os, "geteuid", lambda: 0)
    run = Mock()
    monkeypatch.setattr(host_setup, "run", run)
    with pytest.raises(host_setup.SetupBlocked, match="Explicit authorization"):
        host_setup.administrator(action, False)
    run.assert_not_called()


def test_refuses_unsupported_host_and_unverified_python(monkeypatch):
    monkeypatch.setattr(host_setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(host_setup.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(host_setup, "os_release", lambda: {"ID": "debian", "VERSION_ID": "13"})
    with pytest.raises(host_setup.SetupBlocked, match="Ubuntu 24.04"):
        host_setup.supported_host()
    with pytest.raises(host_setup.SetupBlocked, match="wheel lock"):
        host_setup.check_series((3, 13))


def test_os_release_reads_values_without_execution(tmp_path):
    path = tmp_path / "os-release"
    path.write_text('ID=ubuntu\nVERSION_ID="24.04"\nUNRELATED="$(touch unwanted)"\n', encoding="utf-8")
    assert host_setup.os_release(path) == {"ID": "ubuntu", "VERSION_ID": "24.04"}
    assert not (tmp_path / "unwanted").exists()


def test_missing_and_wrong_node_version(monkeypatch, tmp_path):
    monkeypatch.setattr(host_setup, "TOOLS", tmp_path)
    monkeypatch.setattr(host_setup.shutil, "which", lambda name: None)
    assert host_setup.node_folder() is None
    binaries = tmp_path / "node/bin"
    binaries.mkdir(parents=True)
    for name in ("node", "npm"):
        (binaries / name).touch()
    node_version = Mock(side_effect=["v24.1.0", "v22.11.0", "v22.12.0"])
    monkeypatch.setattr(host_setup, "version", node_version)
    npm_version = Mock(return_value="10.9.0")
    monkeypatch.setattr(host_setup, "run", npm_version)
    for _ in range(2):
        with pytest.raises(ValueError, match="wrong version"):
            host_setup.node_folder()
    npm_version.assert_not_called()
    assert host_setup.node_folder() == binaries
    npm_version.assert_called_once()


def test_repeated_node_install_preserves_existing_version(monkeypatch, tmp_path):
    monkeypatch.setattr(host_setup, "node_folder", lambda: tmp_path)
    download = Mock(side_effect=AssertionError("should not download"))
    monkeypatch.setattr(host_setup, "verified_bytes", download)
    assert host_setup.install_node() == host_setup.install_node() == tmp_path
    download.assert_not_called()


def test_download_hash_mismatch(monkeypatch):
    monkeypatch.setattr(host_setup, "urlopen", lambda *_args, **_kwargs: io.BytesIO(b"altered"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        host_setup.verified_bytes("https://example.invalid/asset", "a" * 64)


def passing_report(now):
    rows = []
    start = now - timedelta(minutes=5)
    for step in run_acceptance.plan(PROFILES, "full"):
        rows.append({"id": step.id, "profile": step.profile, "status": "PASS", "exit_code": 0, "process_exit_code": 0,
                     "evidence": step.id + ".log", "started_at": start.isoformat(), "ended_at": start.isoformat(),
                     "cleanup": "PASS" if step.id.endswith("-cleanup") else None})
    return {"mode": "runtime-all", "evidence_kind": "runtime", "status": "PASS", "runtime_acceptance": "PASS",
            "metadata": {"git_sha": "revision", "frr_image": "image"}, "stages": rows}


@pytest.mark.parametrize("change, message", [
    ({"mode": "runtime-sr-mpls"}, "Full runtime"),
    ({"evidence_kind": "offline"}, "Full runtime"),
    ({"metadata": {"git_sha": "different", "frr_image": "image"}}, "revision"),
    ({"stages": []}, "stage set"),
])
def test_release_rejects_non_full_or_wrong_revision(change, message):
    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match=message):
        check_report({**passing_report(now), **change}, "revision", "image", now)


def test_release_rejects_old_report_and_missing_cleanup():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="stale"):
        check_report(passing_report(now - timedelta(days=31)), "revision", "image", now)
    report = passing_report(now)
    assert check_report(report, "revision", "image", now)[0]["final-cleanup"]["cleanup"] == "PASS"
    modified = deepcopy(report)
    modified["stages"][-1]["cleanup"] = None
    with pytest.raises(ValueError, match="verified cleanup"):
        check_report(modified, "revision", "image", now)


def test_receipt_rejects_modified_evidence_and_forged_manifest(monkeypatch, tmp_path):
    (tmp_path / "runtime").mkdir()
    report = tmp_path / "report"
    report.mkdir()
    file = report / "trial.json"
    file.write_text("original", encoding="utf-8")
    monkeypatch.setattr("release_evidence.evidence_files", lambda *_: ("identity", {file}))
    write_receipt(report, tmp_path)
    assert (tmp_path / KEY).stat().st_mode & 0o777 == 0o600
    verify_receipt(report, tmp_path)
    file.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="changed after sealing"):
        verify_receipt(report, tmp_path)
    receipt = report / RECEIPT
    data = json.loads(receipt.read_text(encoding="utf-8"))
    data["scope"] = "full-live-other"
    receipt.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="signature or scope"):
        verify_receipt(report, tmp_path)


def test_symlink_cannot_be_acceptance_key(tmp_path):
    (tmp_path / "runtime").mkdir()
    outside = tmp_path / "outside"
    outside.write_bytes(b"t" * 32)
    (tmp_path / KEY).symlink_to(outside)
    with pytest.raises(ValueError, match="Symlink"):
        evidence_key(tmp_path)


def test_legacy_fault_uses_recovery_journal_even_if_injection_fails():
    model = read_inventory()
    journal = Mock()
    journal.inject.side_effect = RuntimeError("partial mutation")
    restored = Mock()
    with pytest.raises(RuntimeError, match="partial mutation"):
        with primary_link_fault({}, model.links, restored, journal=journal):
            pytest.fail("fault should not have yielded")
    assert journal.inject.call_args.args[0].endpoints == (("P1", "eth2"),)
    journal.restore.assert_called_once()
    restored.assert_called_once()


def test_ldp_vpn_requires_source_to_ingress_correlation(tmp_path, monkeypatch):
    model = read_inventory()
    run = Mock()
    monkeypatch.setattr(vpn, "run_vpn_tests", run)
    vpn.test_l3vpn({}, {}, [], tmp_path)
    assert run.call_args.kwargs["force_ingress"] is True

    @contextmanager
    def route(*_):
        try:
            yield
        finally:
            removed.append("route")

    removed = []
    routers = {"PE1": {}, "PE2": {}}
    nodes = {device["runtime_name"]: {} for device in model.devices.values()}
    labels = dict.fromkeys(model.sites, 24000)
    paths = {("PE1", "PE2"): [], ("PE2", "PE1"): []}
    monkeypatch.setattr(vpn, "capture", lambda *_a, **_kw: nullcontext())
    monkeypatch.setattr(vpn, "check_ping", lambda *_a, **_kw: None)
    monkeypatch.setattr(vpn, "verify_vpn_trace", lambda *_a, **_kw: [])
    monkeypatch.setattr(vpn, "check_ingress_isolation", lambda *_a, **_kw: None)
    monkeypatch.setattr(vpn, "echo_requests", lambda file, *_: [(1, n, ()) for n in range(20)] if "sent" in file.name else [])
    monkeypatch.setattr(vpn, "correlate_captures", lambda *_: [])
    with pytest.raises(ValueError, match="did not reach the ingress PE"):
        vpn.check_service_data(nodes, routers, model.devices, model.sites, labels, paths, tmp_path,
                               capture_enabled=True, df_enabled=False, force_ingress=True,
                               journal=SimpleNamespace(isolation_route=route))
    assert removed == ["route"]


def test_lock_rejects_symlink(tmp_path, monkeypatch):
    lab = run_acceptance.lab
    monkeypatch.setattr(lab, "RUNTIME", tmp_path)
    outside = Path(tmp_path / "foreign")
    outside.write_text("protected", encoding="utf-8")
    (tmp_path / ".lock").symlink_to(outside)
    with pytest.raises(OSError):
        with lab.locked():
            pytest.fail("unexpected lock acquisition")
    assert outside.read_text(encoding="utf-8") == "protected"


def test_docker_preflight_reads_output_and_checks_dedicated_data_disk(monkeypatch):
    lab = run_acceptance.lab
    info = {"ServerVersion": "test-version", "SecurityOptions": [], "DockerRootDir": "/docker-data"}
    monkeypatch.setattr(lab, "run", lambda *_a, **_kw: SimpleNamespace(stdout=json.dumps(info)))
    check_disk = Mock(return_value=SimpleNamespace(free=3 * 1024 ** 3))
    monkeypatch.setattr(lab.shutil, "disk_usage", check_disk)
    lab.check_docker_host()
    check_disk.assert_called_once_with("/docker-data")
    info["SecurityOptions"].append("name=rootless")
    with pytest.raises(ValueError, match="rootless Docker"):
        lab.check_docker_host()
    assert check_disk.call_count == 1


def test_wheel_lock_pins_coverage_extra_for_python310_resolver():
    lock = (host_setup.ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "coverage[toml]==7.10.7" in lock
    pins310 = host_setup.wheel_pins(lock, (3, 10))
    pins312 = host_setup.wheel_pins(lock, (3, 12))
    assert pins310["coverage"] == pins312["coverage"] == "7.10.7"
    assert "tomli" in pins310 and "tomli" not in pins312


def test_incomplete_raw_capture_prevents_receipt_creation(monkeypatch, tmp_path):
    import struct

    root = tmp_path / "repo"
    root.mkdir()
    campaign = root / "campaign"
    campaign.mkdir()
    capture_root = root / "ldp-tests-fixture" / "primary"
    capture_root.mkdir(parents=True)
    fixture = passing_report(datetime.now(timezone.utc))
    (campaign / "report.json").write_text(json.dumps(fixture))
    monkeypatch.setattr("release_evidence.git", lambda _, action, *a: "revision" if action == "rev-parse" else "")
    model = read_inventory()
    model.runtime["frrouting"]["image"] = "image"
    monkeypatch.setattr("release_evidence.Generator", lambda _: SimpleNamespace(model=model))
    monkeypatch.setattr("release_evidence.PROFILES", ("ldp",))
    fixture["stages"] = [row for row in fixture["stages"] if row["profile"] in (None, "ldp")]
    (campaign / "report.json").write_text(json.dumps(fixture))
    (campaign / "ldp-deployment.json").write_text('{"token":"fixture"}')
    (campaign / "ldp-state.json").write_text(json.dumps({
        "status": "PASS", "snapshot_integrity": "PASS", "profile": "ldp", "deployment": "fixture",
        "pending_recovery_journal": False, "nodes": list(range(14)),
    }))
    monkeypatch.setattr("release_evidence.deployment", lambda *a: root)
    monkeypatch.setattr("release_evidence.observed_paths", lambda *a: {
        ("PE1", "PE2"): [("PE1", "eth1", 17)]})
    bad = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 160, 1) + b"truncated"
    (capture_root / "PE1-PE2-PE1-eth1.pcap").write_bytes(bad)
    with pytest.raises(ValueError, match="truncated pcap record"):
        write_receipt(campaign, root)
    assert not (campaign / RECEIPT).exists() and not (root / KEY).exists()
