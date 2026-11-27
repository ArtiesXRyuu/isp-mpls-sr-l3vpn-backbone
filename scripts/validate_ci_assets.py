#!/usr/bin/env python3
"""Validate independently pinned CI tools, generated topologies and parser controls."""

from argparse import ArgumentParser
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from automation.generate_configs import Generator, publish_generated
from automation.manifest import TOPOLOGY, digest, safe_path, tree_files, write_tree
from automation.profiles import runtime_settings
from automation.render_topology import parse_topology
from docker_endpoint import local_docker
from validate_topology import ROOT, require


class Unavailable(ValueError):
    """A runner or download prerequisite is unavailable."""


def pins():
    return json.loads((ROOT / "ci/assets.json").read_text(encoding="utf-8"))


def download(url, checksum, override=None):
    try:
        if override:
            data = Path(override).read_bytes()
        else:
            with urlopen(url, timeout=45) as response:
                data = response.read(80 * 1024 * 1024 + 1)
    except (URLError, TimeoutError, OSError) as exc:
        raise Unavailable(f"Cannot obtain {url}: {exc}") from exc
    require(digest(data) == checksum, f"SHA-256 mismatch for {url}")
    print(f"PASS checksum {url} {checksum}", flush=True)
    return data


def binary(archive, name):
    with tarfile.open(fileobj=BytesIO(archive), mode="r:gz") as tar:
        found = [member for member in tar.getmembers() if member.name in {name, "./" + name}]
        require(len(found) == 1 and found[0].isfile(), f"Missing or ambiguous {name} in verified archive")
        with tar.extractfile(found[0]) as stream:
            return stream.read()


def fetch_clab(directory):
    spec = pins()["containerlab"]
    require(spec["version"] == runtime_settings()["containerlab"]["version"], "Containerlab tool pin differs from inventory")
    archive = download(spec["url"], spec["sha256"], os.environ.get("CLAB_ARCHIVE"))
    schema = download(spec["schema_url"], spec["schema_sha256"], os.environ.get("CLAB_SCHEMA"))
    executable = binary(archive, "containerlab")
    require(digest(executable) == spec["binary_sha256"], "Unexpected Containerlab executable checksum")
    directory.mkdir()
    write_tree(directory, {"containerlab": executable, "clab.schema.json": schema})
    (directory / "containerlab").chmod(0o755)
    version = subprocess.check_output([str(directory / "containerlab"), "version"], text=True, timeout=15)
    require(re.search(rf"^\s*version:\s*{re.escape(spec['version'])}\s*$", version, re.M), "Unexpected Containerlab version")
    print(f"PASS Containerlab {spec['version']} release executable")


def validate_workflows(*, install=True):
    spec = pins()["actionlint"]
    directory = safe_path(ROOT, "artifacts/ci-tools")
    directory.mkdir(parents=True, exist_ok=True)
    executable = safe_path(directory, "actionlint")
    if not executable.exists():
        if not install:
            raise Unavailable("Verified actionlint is missing. Run make setup.")
        archive = download(spec["url"], spec["sha256"], os.getenv("ACTIONLINT_ARCHIVE"))
        content = binary(archive, "actionlint")
        require(digest(content) == spec["binary_sha256"], "Unexpected actionlint executable digest")
        with TemporaryDirectory(prefix="actionlint-", dir=directory) as staging:
            temporary = Path(staging) / "actionlint"
            temporary.write_bytes(content)
            temporary.chmod(0o755)
            temporary.replace(executable)
    require(digest(executable.read_bytes()) == spec["binary_sha256"], "Cached actionlint checksum mismatch")
    sibling = Path(sys.executable).with_name("shellcheck")
    shellcheck = str(sibling) if sibling.is_file() else shutil.which("shellcheck")
    if not shellcheck:
        raise Unavailable("ShellCheck is required for workflow shell validation")
    version = subprocess.check_output((str(executable), "-version"), text=True, timeout=15)
    print(version.strip(), flush=True)
    subprocess.run((str(executable), "-shellcheck", shellcheck), cwd=ROOT, timeout=60, check=True)
    print("PASS actionlint workflow validation")


def verify_image():
    image = runtime_settings()["frrouting"]["image"]
    repository, manifest = image.split("@")
    expected = repository.rsplit(":", 1)[0] + "@" + manifest
    try:
        local_docker()
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", image], check=True, timeout=180)
        detail = json.loads(subprocess.check_output(["docker", "image", "inspect", image], text=True, timeout=30))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise Unavailable(f"Pinned FRRouting image unavailable: {exc}") from exc
    state, = detail
    require(state["Architecture"] == "amd64" and state["Os"] == "linux"
            and expected in state["RepoDigests"], "Docker image platform or manifest digest did not match the pin")
    print(f"PASS FRRouting linux/amd64 manifest {expected}")


def parser_negative():
    local_docker()
    image = runtime_settings()["frrouting"]["image"]
    invalid = "part09-invalid-command"
    result = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "none", "--entrypoint", "/bin/sh",
         image, "-c", "cat >/tmp/underlay.conf && touch /etc/frr/vtysh.conf && exec vtysh -C -f /tmp/underlay.conf"],
        input=f"frr defaults traditional\n{invalid}\n", text=True, capture_output=True, timeout=60)
    diagnostics = result.stdout + result.stderr
    print(diagnostics.strip())
    require(result.returncode != 0 and "Unknown command" in diagnostics and invalid in diagnostics,
            "FRR did not reject the deliberate invalid configuration")
    print("PASS parser rejected the invalid command")


def topologies(directory):
    schema = directory / "clab.schema.json"
    require(digest(schema.read_bytes()) == pins()["containerlab"]["schema_sha256"], "Unexpected schema digest")
    generator = Generator()
    with TemporaryDirectory(prefix="clab-offline-") as scratch:
        root = Path(scratch)
        for profile, files in generator.builds.items():
            current = root / profile
            write_tree(current, files)
            topology = parse_topology(files[TOPOLOGY])
            expected = {frozenset(endpoint.split(":")[0] for endpoint in link["endpoints"])
                        for link in topology["topology"]["links"]}
            require(len(topology["topology"]["nodes"]) == len(expected) == 14, f"{profile}: expected 14 nodes and links")
            topology_json = current / "topology.json"
            topology_json.write_text(json.dumps(topology), encoding="utf-8")
            subprocess.run(["node", "ci/validate_assets.mjs", "topology", str(schema), str(topology_json)],
                           cwd=ROOT, timeout=45, check=True)
            subprocess.run([str(directory / "containerlab"), "graph", "--offline", "--mermaid",
                            "--topo", str(current / TOPOLOGY)], cwd=ROOT, timeout=45, check=True,
                           env={**os.environ, "CLAB_LABDIR_BASE": str(current)})
            graph = current / f"clab-{topology['name']}" / "graph/topology.clab.mermaid"
            edges = re.findall(r"^\s+([a-z0-9-]+)---([a-z0-9-]+)$", graph.read_text(encoding="utf-8"), re.M)
            require(len(edges) == 14 and {frozenset(edge) for edge in edges} == expected,
                    f"{profile}: Containerlab graph differs from inventory")
            print(f"PASS {profile} schema and Containerlab graph (14 devices, 14 links)", flush=True)


def determinism():
    with TemporaryDirectory(prefix="determinism-fixture-") as scratch:
        outputs = []
        for number in (1, 2):
            root = Path(scratch) / str(number)
            root.mkdir()
            for path in ("inventory", "configs", "templates"):
                shutil.copytree(ROOT / path, root / path)
            shutil.copyfile(ROOT / "requirements.txt", root / "requirements.txt")
            generated = Generator(root)
            with generated.validated_references():
                publish_generated(generated, list(generated.builds))
            outputs.append(tree_files(root / "generated"))
        require(outputs[0] == outputs[1], "Independent profile builds differ")
    print(f"PASS independent builds match byte for byte ({len(outputs[0])} files)")


def whitespace():
    for args in (("diff", "--check"), ("diff", "--cached", "--check")):
        subprocess.run(("git", *args), cwd=ROOT, check=True, timeout=30)
    sha = os.getenv("CI_BASE_SHA", "")
    if sha and sha != "0" * 40:
        require(re.fullmatch(r"[0-9a-f]{40}", sha), "Invalid CI base SHA")
        subprocess.run(("git", "diff", "--check", sha, "HEAD", "--"), cwd=ROOT, check=True, timeout=30)
    elif subprocess.run(("git", "rev-parse", "--verify", "origin/main"), cwd=ROOT, timeout=15,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        subprocess.run(("git", "diff", "--check", "origin/main...HEAD", "--"), cwd=ROOT, check=True, timeout=30)
    print("PASS Git whitespace checks")


if __name__ == "__main__":
    flags = ArgumentParser(description=__doc__)
    actions = {"workflows": validate_workflows, "verify-workflows": lambda: validate_workflows(install=False), "verify-image": verify_image, "negative": parser_negative,
               "determinism": determinism, "whitespace": whitespace, "fetch": fetch_clab, "topologies": topologies}
    flags.add_argument("action", choices=actions)
    flags.add_argument("directory", type=Path, nargs="?")
    args = flags.parse_args()
    try:
        if args.action in {"fetch", "topologies"}:
            require(args.directory is not None, "An artifact directory is required")
            actions[args.action](args.directory)
        else:
            actions[args.action]()
    except Unavailable as exc:
        print(f"BLOCKED {exc}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        sys.exit(f"FAIL {exc}")
