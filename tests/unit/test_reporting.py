"""Report classification and evidence contracts with isolated synthetic fixtures."""

import json
import sys
import xml.etree.ElementTree as ET

import pytest

from pathlib import Path

from run_tests import execute
from test_results import Report, Stage, latest_acceptance, normalize_junit


pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression, pytest.mark.security]


def saved(tmp_path, stage_id="subject", command=(), *, evidence_kind="offline", required=True):
    return Report(tmp_path, "fixture", evidence_kind, [
        Stage(stage_id, "PART 09", "offline", command, required=required)], suite_metadata={"fixture": True})


def test_blocked_and_not_run_are_not_success_and_preserve_reasons(tmp_path):
    report = Report(tmp_path, "fixture", "offline", [
        Stage("blocked", "PART 09", "parser", ()), Stage("dependent", "PART 09", "offline", ())],
        suite_metadata={"fixture": True})
    report.complete("blocked", report.begin("blocked", "blocked.log"), 2, reason="Pinned image unavailable")
    report.skip("dependent", "Image prerequisite did not pass")
    data = json.loads((tmp_path / "report.json").read_text())
    assert report.exit_code == 2
    assert data["status"] == "BLOCKED" and data["runtime_acceptance"] == "OPEN"
    assert data["stages"][1]["exit_code"] is None
    assert data["stages"][1]["elapsed_seconds"] is None
    skipped = ET.parse(tmp_path / "stages.xml").getroot().findall(".//skipped")
    assert [row.get("type") for row in skipped] == ["BLOCKED", "NOT RUN"]
    assert "Pinned image unavailable" in (tmp_path / "report.md").read_text()


def test_optional_unrequested_stage_does_not_convert_requested_pass_to_failure(tmp_path):
    report = saved(tmp_path, required=False)
    report.skip("subject", "Optional feature was not requested")
    assert report.status == "PASS" and report.exit_code == 0
    assert report.stages["subject"].status == "NOT RUN"
    assert report.runtime_acceptance == "OPEN"


def test_process_exit_two_is_failure_for_regular_test_command(tmp_path):
    stage = Stage("pytest", "PART 09", "offline", (sys.executable, "-c", "raise SystemExit(2)"))
    report = saved(tmp_path, stage.id, stage.command)
    assert not execute(report, stage)
    result = report.stages["pytest"]
    assert (report.exit_code, result.process_exit_code, result.status) == (1, 2, "FAIL")


def test_missing_junit_evidence_cannot_pass(tmp_path):
    stage = Stage("pytest", "PART 09", "offline", (sys.executable, "-c", "pass"))
    report = saved(tmp_path, stage.id, stage.command)
    assert not execute(report, stage, expected=("pytest.xml",))
    result = report.stages["pytest"]
    assert (result.exit_code, result.process_exit_code) == (1, 0)
    assert "evidence missing" in result.reason


def test_timeout_is_recorded_as_failure(tmp_path):
    stage = Stage("sleep", "PART 09", "offline", (sys.executable, "-c", "import time; time.sleep(30)"))
    report = saved(tmp_path, stage.id, stage.command)
    assert not execute(report, stage, timeout=0.05)
    assert "timed out" in report.stages["sleep"].reason


def test_acceptance_reader_rejects_offline_fixture_in_runtime_report_location(tmp_path):
    fixture = tmp_path / "test-results" / "acceptance-fixture"
    fixture.mkdir(parents=True)
    saved(fixture)
    with pytest.raises(ValueError, match="wrong evidence category"):
        latest_acceptance(tmp_path)


def test_duplicate_stage_ids_are_invalid(tmp_path):
    stage = Stage("same", "PART 09", "offline", ())
    with pytest.raises(ValueError, match="duplicate test stage"):
        Report(tmp_path, "fixture", "offline", [stage, stage], suite_metadata={})


def test_reports_redact_absolute_interpreter_and_home_paths(tmp_path):
    stage = Stage("sensitive", "PART 09", "offline", (sys.executable, str(Path.home() / "local" / "script.py")))
    report = saved(tmp_path, stage.id, stage.command)
    report.complete(stage.id, report.begin(stage.id), 1, reason=f"Failed at {Path.home() / 'local'}")
    row = json.loads((tmp_path / "report.json").read_text())["stages"][0]
    assert row["command"] == ["<python>", "<home>/local/script.py"]
    assert row["reason"] == "Failed at <home>/local"

    junit = tmp_path / "pytest.xml"
    junit.write_text('<testsuites><testsuite hostname="private-host" tests="1" /></testsuites>')
    normalize_junit(junit)
    assert "private-host" not in junit.read_text()
    junit.write_text("<malformed")
    with pytest.raises(ValueError, match="Invalid JUnit XML"):
        normalize_junit(junit)
