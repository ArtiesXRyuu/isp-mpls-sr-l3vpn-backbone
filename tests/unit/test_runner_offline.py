"""Orchestration checks that never call Docker, Containerlab or network administration."""

from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from automation.generate_configs import Generator
from automation.manifest import DEPLOYMENT_MANIFEST
from fault_injection import Interrupted
import lab
from resilience_evidence import Evidence
import run_acceptance as runner
from test_results import Report, Stage
from validate_ci_assets import verify_image


pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression, pytest.mark.security]


@pytest.fixture
def fake_lab(tmp_path, monkeypatch):
    output = tmp_path / "acceptance-fixture"
    output.mkdir()
    state = SimpleNamespace(active=None, profiles=[], destroyed=[], failures={})
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "new_directory", lambda _: output)
    monkeypatch.setattr(runner, "capture_log", lambda *_: nullcontext())
    monkeypatch.setattr(lab, "locked", nullcontext)
    monkeypatch.setattr(lab, "local_docker", lambda: None)
    monkeypatch.setattr(lab, "active", lambda: state.active)
    monkeypatch.setattr(lab, "topology_path", lambda _: tmp_path / "topology.clab.yml")
    monkeypatch.setattr(lab, "status", lambda _: None)
    monkeypatch.setattr(runner, "tagged_resources", lambda: ([], []))
    monkeypatch.setattr(lab, "prepare_test", lambda _: None)
    monkeypatch.setattr(runner, "inspect_deployment", lambda _: {"status": "PASS"})
    monkeypatch.setattr(runner, "write_receipt", lambda _: None)  # Full receipt contract is tested separately.

    def execute(report, stage, **_):
        code = state.failures.get(stage.id, 0)
        return report.complete(stage.id, report.begin(stage.id), code, reason="Fixture prerequisite failure" if code else None)

    def deploy(*, profile, token):
        state.profiles.append(profile)
        state.active = {"token": token, "profile": profile}
        if profile in state.failures:
            raise state.failures[profile]

    def destroy(recorded):
        state.destroyed.append(recorded["profile"])
        if "cleanup" in state.failures:
            raise state.failures["cleanup"]
        assert recorded is state.active
        state.active = None

    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(lab, "deploy", deploy)
    monkeypatch.setattr(lab, "destroy", destroy)
    monkeypatch.setattr(runner, "qualify_profile", lambda profile, token: runner.owned_trial(profile, token))
    state.report = lambda: json.loads((output / "report.json").read_text())
    return state


def test_blocked_preflight_leaves_profiles_not_run(fake_lab):
    fake_lab.failures["preflight"] = 2
    assert runner.run_acceptance(runner.PROFILES, "full", False) == 2
    assert not fake_lab.profiles
    report = fake_lab.report()
    assert report["status"] == "BLOCKED" and report["runtime_acceptance"] == "OPEN"
    assert next(row for row in report["stages"] if row["id"] == "base-deploy")["status"] == "NOT RUN"


def test_preexisting_deployment_is_never_adopted(fake_lab):
    fake_lab.active = {"token": "a" * 32, "profile": "base"}
    assert runner.run_acceptance(("base",), "none", True) == 2
    assert fake_lab.active and not fake_lab.destroyed and not fake_lab.profiles


@pytest.mark.parametrize("continue_on_failure, expected", [(False, ["base"]), (True, ["base", "isis"])])
def test_partial_deployment_cleanup_and_explicit_continuation(fake_lab, continue_on_failure, expected):
    fake_lab.failures["base"] = ValueError("Partial deployment")
    assert runner.run_acceptance(("base", "isis"), "none", continue_on_failure) == 1
    assert fake_lab.profiles == fake_lab.destroyed == expected
    assert fake_lab.active is None


def test_cleanup_failure_prevents_later_profiles_even_with_continue(fake_lab):
    fake_lab.failures["cleanup"] = OSError("Teardown failed")
    assert runner.run_acceptance(("base", "isis"), "none", True) == 1
    assert fake_lab.profiles == ["base"]
    row = next(row for row in fake_lab.report()["stages"] if row["id"] == "base-cleanup")
    assert row["cleanup"] == "FAIL"


def test_interrupted_profile_still_cleans_up_and_writes_report(fake_lab):
    fake_lab.failures["base"] = Interrupted("Operator signal")
    assert runner.run_acceptance(("base",), "none", True) == 130
    assert fake_lab.destroyed == ["base"] and fake_lab.active is None
    row = next(row for row in fake_lab.report()["stages"] if row["id"] == "base-deploy")
    assert row["exit_code"] == 130 and row["status"] == "FAIL"


def test_profile_success_returns_pass_with_overall_acceptance_open(fake_lab):
    assert runner.run_acceptance(("base",), "none", False) == 0
    report = fake_lab.report()
    assert report["status"] == "PASS" and report["runtime_acceptance"] == "OPEN"
    assert next(row for row in report["stages"] if row["id"] == "resilience")["status"] == "NOT RUN"


@pytest.mark.parametrize("mode, expected, repetitions", [("smoke", ["F02"], 1), ("full", [f"F{i:02d}" for i in range(1, 13)], 3)])
def test_resilience_modes_and_acceptance_scope(fake_lab, monkeypatch, mode, expected, repetitions):
    def compare(parameters, scenarios, root):
        assert scenarios == expected
        assert parameters.repetitions == repetitions
        root.mkdir()
        outcomes = {profile: {"status": "PASS", "cleanup": "PASS"} for profile in runner.VPN_PROFILES}
        groups = []
        for scenario in scenarios:
            for profile in runner.VPN_PROFILES:
                trials = []
                for repetition in range(1, repetitions + 1):
                    evidence = f"{scenario}-{repetition:02d}"
                    path = root / profile / evidence
                    path.mkdir(parents=True)
                    payload = {"status": "PASS", "profile": profile, "scenario": {"id": scenario}, "repetition": repetition}
                    (path / "trial.json").write_text(json.dumps(payload))
                    samples = {"sent_packets": 4, "lost_packets": 0}
                    trials.append({**payload, "cleanup": "PASS", "isolation": {"fixture": "PASS"}, "evidence": evidence,
                                   "phases": {"fault": samples, "restore": samples}})
                groups.append({"scenario": scenario, "profile": profile, "trials": trials})
        (root / "comparison.json").write_text(json.dumps({"kind": "runtime", "execution": outcomes, "groups": groups}))
        return True
    monkeypatch.setattr(runner, "compare", compare)
    assert runner.run_acceptance(runner.PROFILES, mode, False) == 0
    assert fake_lab.report()["runtime_acceptance"] == ("PASS" if mode == "full" else "OPEN")


def test_central_comparison_refuses_synthetic_or_missing_runtime_evidence(tmp_path, monkeypatch):
    report = SimpleNamespace(directory=tmp_path)
    def mocked_compare(_parameters, _scenarios, root):
        root.mkdir()
        (root / "comparison.json").write_text('{"kind": "offline"}')
        return True
    monkeypatch.setattr(runner, "compare", mocked_compare)
    with pytest.raises(ValueError, match="runtime campaign"):
        runner.comparison(report, "smoke")
    monkeypatch.setattr(runner, "compare", lambda *_args, **_kwargs: True)
    with pytest.raises(FileNotFoundError):
        runner.comparison(SimpleNamespace(directory=tmp_path / "missing"), "smoke")


def test_mismatched_token_is_rejected_before_cleanup(fake_lab):
    fake_lab.active = {"profile": "base", "token": "a" * 32}
    with pytest.raises(ValueError, match="not created"):
        runner.clean_profile("base", "b" * 32)
    assert not fake_lab.destroyed


def test_missing_deployment_manifest_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "RUNTIME", tmp_path)
    monkeypatch.setattr(lab, "ACTIVE", tmp_path / "active.json")
    g = Generator()
    profile = "base"
    from automation.render_topology import parse_topology
    files = g.builds[profile]
    state = {"profile": profile, "schema": 2, "token": "a" * 32}
    lab.prepare_snapshot(state, files, parse_topology(files["topology.clab.yml"]), "10.254.250.0/27")
    lab.topology_path(state).with_name(DEPLOYMENT_MANIFEST).unlink()
    with pytest.raises(FileNotFoundError, match="deployment.json"):
        lab.deployment_inventory(state)


def test_image_manifest_digest_mismatch_fails(monkeypatch):
    monkeypatch.setattr("validate_ci_assets.local_docker", lambda: None)
    monkeypatch.setattr("validate_ci_assets.subprocess.run", lambda *_args, **_kwargs: None)
    fake = [{"Architecture": "amd64", "Os": "linux", "RepoDigests": ["quay.io/frrouting/frr@sha256:" + "a" * 64]}]
    monkeypatch.setattr("validate_ci_assets.subprocess.check_output", lambda *_args, **_kwargs: json.dumps(fake))
    with pytest.raises(ValueError, match="digest did not match"):
        verify_image()


@pytest.mark.isolation
def test_no_wrong_delivery_without_source_ingress_correlation_fails(tmp_path, monkeypatch):
    node = {}
    local = SimpleNamespace(host="HOST-A1", pe="PE1", host_port="eth1", pe_port="eth3", probe="172.31.101.11/32")
    wrong = SimpleNamespace(host="HOST-B2", host_port="eth1", probe="172.31.102.12/32")
    subject = SimpleNamespace(routers={local.pe: node}, nodes={local.host: node, wrong.host: node})
    monkeypatch.setattr("resilience_evidence.check_ingress_isolation", lambda *_: None)
    monkeypatch.setattr("resilience_evidence.capture", lambda *_args, **_kwargs: nullcontext())
    monkeypatch.setattr("resilience_evidence.check_ping", lambda *_: None)
    monkeypatch.setattr("resilience_evidence.correlate_captures", lambda *_: [])
    monkeypatch.setattr("resilience_evidence.echo_requests", lambda *_: [])
    with pytest.raises(ValueError, match="did not reach ingress"):
        Evidence.prove_negative(subject, local, wrong, SimpleNamespace(isolation_route=lambda *_: nullcontext()), tmp_path)


def test_offline_plan_uses_explicit_acceptance_gate():
    from run_tests import offline_plan
    command = offline_plan(Path("/tmp/part09-unit"), "ci").command
    assert "offline and not runtime and not integration" in command
    assert "--cov-branch" in command


def test_wrong_profile_is_rejected_by_owned_trial(fake_lab):
    fake_lab.active = {"profile": "base", "token": "a" * 32}
    with pytest.raises(ValueError, match="not created"):
        runner.owned_trial("isis", "a" * 32)


def test_report_runtime_metadata_cannot_be_implicitly_completed(tmp_path):
    report = Report(tmp_path, "fixture", "runtime", [Stage("pending", "PART 09", "runtime", ())], suite_metadata={})
    assert report.runtime_acceptance == "OPEN"


def test_comparison_success_without_trial_evidence_is_rejected(tmp_path):
    outcomes = {profile: {"status": "PASS", "cleanup": "PASS"} for profile in runner.VPN_PROFILES}
    with pytest.raises(ValueError, match="Missing resilience scenario"):
        runner.verify_comparison({"execution": outcomes, "groups": []}, tmp_path, ["F02"], 1)
