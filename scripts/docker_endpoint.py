"""Resolve Docker CLI context metadata before connecting to the lab daemon."""

import os
import re
import subprocess


def local_docker():
    context = os.environ.get("DOCKER_CONTEXT")
    endpoint = os.environ.get("DOCKER_HOST")
    if context or not endpoint:
        # DOCKER_CONTEXT takes precedence over DOCKER_HOST. Inspect local
        # context metadata without contacting the daemon or honoring a host override.
        env = os.environ.copy()
        env.pop("DOCKER_HOST", None)
        command = ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]
        if context:
            command.extend(("--", context))
        endpoint = subprocess.check_output(command, env=env, text=True, timeout=15).strip()
    if not re.fullmatch(r"unix:///[^\s?#]+", endpoint):
        raise ValueError("The lab requires a local Docker Unix socket")
    # Containerlab and subsequent Docker commands must use the same endpoint.
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = endpoint
