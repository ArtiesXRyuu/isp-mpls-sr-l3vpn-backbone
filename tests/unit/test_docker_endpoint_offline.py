import os
from pathlib import Path
import subprocess

import pytest

import docker_endpoint
from validate_isis import check_frr_parser

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression]


@pytest.fixture
def clean_docker_env(monkeypatch):
    for name in ("DOCKER_CONTEXT", "DOCKER_HOST"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.usefixtures("clean_docker_env")
def test_local_unix_endpoint_uses_explicit_host(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "unix:///var/run/docker.sock")
    monkeypatch.setattr(docker_endpoint.subprocess, "check_output", lambda *a, **kw: pytest.fail("context inspection"))
    docker_endpoint.local_docker()
    assert os.environ["DOCKER_HOST"] == "unix:///var/run/docker.sock"


@pytest.mark.usefixtures("clean_docker_env")
def test_named_context_precedes_conflicting_environment(monkeypatch):
    monkeypatch.setenv("DOCKER_CONTEXT", "local")
    monkeypatch.setenv("DOCKER_HOST", "tcp://remote.invalid:2375")
    def inspect(command, *, env, **kwargs):
        assert command[:3] == ["docker", "context", "inspect"] and command[-2:] == ["--", "local"]
        assert "DOCKER_HOST" not in env
        return "unix:///run/user/1000/docker.sock\n"
    monkeypatch.setattr(docker_endpoint.subprocess, "check_output", inspect)
    docker_endpoint.local_docker()
    assert "DOCKER_CONTEXT" not in os.environ and os.environ["DOCKER_HOST"].endswith("docker.sock")


@pytest.mark.usefixtures("clean_docker_env")
@pytest.mark.parametrize("host,context,output", [
    ("tcp://remote.invalid:2375", None, None),
    ("unix:///var/run/docker.sock", "remote", "ssh://example.invalid"),
    (None, "missing", None),
])
def test_parser_rejects_unsafe_endpoints_before_daemon_operation(monkeypatch, host, context, output):
    if host:
        monkeypatch.setenv("DOCKER_HOST", host)
    if context:
        monkeypatch.setenv("DOCKER_CONTEXT", context)
    calls = []
    def inspect(command, **_):
        calls.append(command[:3])
        if output is None:
            raise subprocess.CalledProcessError(1, command)
        return output
    monkeypatch.setattr(docker_endpoint.subprocess, "check_output", inspect)
    monkeypatch.setattr("validate_isis.subprocess.run", lambda *a, **kw: pytest.fail("called a Docker daemon"))
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        check_frr_parser("fixture", {"config": Path("should-not-be-read")})
    assert calls == ([["docker", "context", "inspect"]] if context else [])
