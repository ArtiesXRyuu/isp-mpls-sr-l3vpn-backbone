import json
import os

import pytest

import release_check
from release_evidence import check_report
from test_results import latest_full_acceptance

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression]


def report(root, name, mtime, mode, **fields):
    directory = root / "test-results" / f"acceptance-{name}"
    directory.mkdir(parents=True)
    path = directory / "report.json"
    path.write_text(json.dumps({"evidence_kind": "runtime", "mode": "runtime-all",
                                "stages": [{"id": "resilience", "command": ["compare_resilience.compare", mode]}],
                                **fields}))
    os.utime(path, (mtime, mtime))
    return directory


def test_newer_smoke_does_not_hide_full_acceptance(tmp_path):
    full = report(tmp_path, "full", 10, "full")
    report(tmp_path, "smoke", 20, "smoke")
    assert latest_full_acceptance(tmp_path) == full


@pytest.mark.parametrize("reason", ["newer failed full run", "wrong Git revision", "wrong image digest",
                                    "missing scenario", "invalid receipt"])
def test_gate_does_not_fall_back_past_newest_full_attempt(tmp_path, monkeypatch, capsys, reason):
    report(tmp_path, "old", 10, "full")
    latest = report(tmp_path, "new", 20, "full", status="FAIL")
    monkeypatch.setattr(release_check, "latest_full_acceptance", lambda: latest_full_acceptance(tmp_path))
    monkeypatch.setattr(release_check, "code_readiness", lambda: None)
    monkeypatch.setattr(release_check.subprocess, "run", lambda *a, **kw: None)
    def reject(directory):
        assert directory == latest
        raise ValueError(reason)
    monkeypatch.setattr(release_check, "verify_receipt", reject)
    assert release_check.run() == 2
    assert reason in capsys.readouterr().out


def test_full_selector_fails_closed_on_corrupt_or_missing_report(tmp_path):
    smoke = report(tmp_path, "smoke", 10, "smoke")
    with pytest.raises(ValueError, match="No full"):
        latest_full_acceptance(tmp_path)
    (smoke / "report.json").write_text("{")
    with pytest.raises(json.JSONDecodeError):
        latest_full_acceptance(tmp_path)


def test_release_rejects_report_from_other_image_or_revision():
    from datetime import datetime, timezone
    candidate = {"evidence_kind": "runtime", "mode": "runtime-all", "status": "PASS", "runtime_acceptance": "PASS",
                 "metadata": {"git_sha": "other", "frr_image": "image"}}
    for revision, image in (("expected", "image"), ("other", "different-image")):
        with pytest.raises(ValueError, match="revision or image"):
            check_report(candidate, revision, image, datetime.now(timezone.utc))


def test_copying_old_full_report_does_not_supersede_newer_failed_run(tmp_path):
    report(tmp_path, "old", 30, "full", created_at="2026-11-27T03:00:00+00:00")
    latest = report(tmp_path, "failed", 20, "full", created_at="2026-11-27T03:30:00+00:00", status="FAIL")
    assert latest_full_acceptance(tmp_path) == latest


def test_newest_full_report_with_invalid_hmac_blocks_gate(tmp_path, monkeypatch, capsys):
    from release_evidence import RECEIPT, evidence_key, verify_receipt
    report(tmp_path, "old", 10, "full")
    latest = report(tmp_path, "new", 20, "full")
    (tmp_path / "runtime").mkdir()
    evidence_key(tmp_path, create=True)
    (latest / RECEIPT).write_text(json.dumps({"schema": 1, "scope": "full-live", "hmac_sha256": "0" * 64}))
    monkeypatch.setattr(release_check, "latest_full_acceptance", lambda: latest_full_acceptance(tmp_path))
    monkeypatch.setattr(release_check, "verify_receipt", lambda directory: verify_receipt(directory, tmp_path))
    monkeypatch.setattr(release_check, "code_readiness", lambda: None)
    monkeypatch.setattr(release_check.subprocess, "run", lambda *a, **kw: None)
    assert release_check.run() == 2
    assert "Acceptance receipt signature or scope is invalid" in capsys.readouterr().out
