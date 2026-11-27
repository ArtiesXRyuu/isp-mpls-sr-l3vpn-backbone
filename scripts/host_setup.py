#!/usr/bin/env python3
"""Inspect or set up repository dependencies on an explicitly supported Linux host."""

from argparse import ArgumentParser
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import venv


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "artifacts/setup"
VENV = ROOT / ".venv"
WHEEL_SERIES = {(3, 10), (3, 12)}
PACKAGES = ("git", "make", "bash", "python3", "python3-venv", "iproute2", "util-linux", "procps",
            "iputils-ping", "tcpdump", "ca-certificates", "coreutils", "tar", "xz-utils", "kmod")
COMMANDS = ("git", "make", "bash", "ip", "unshare", "nsenter", "sysctl", "ping", "tcpdump",
            "sha256sum", "tar", "xz", "docker")


class SetupBlocked(ValueError):
    """A host or authorization prerequisite is missing."""


def os_release(path=Path("/etc/os-release")):
    output = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key in {"ID", "VERSION_ID"}:
            tokens = shlex.split(value, comments=True)
            if len(tokens) == 1:
                output[key] = tokens[0]
    return output


def supported_host():
    release = os_release()
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise SetupBlocked("Setup requires Linux amd64")
    if (release.get("ID"), release.get("VERSION_ID")) != ("ubuntu", "24.04"):
        raise SetupBlocked(f"Bootstrap qualified for Ubuntu 24.04 LTS only (observed {release.get('ID')} {release.get('VERSION_ID')})")
    return release


def check_series(version=None):
    version = sys.version_info[:2] if version is None else version
    if version not in WHEEL_SERIES:
        raise SetupBlocked("Use CPython 3.10 or 3.12 for the verified wheel lock")


def pins():
    return json.loads((ROOT / "ci/assets.json").read_text(encoding="utf-8"))


def run(*command, capture=False, timeout=300, env=None):
    return subprocess.run(command, cwd=ROOT, check=True, text=True, capture_output=capture,
                          timeout=timeout, env=env).stdout


def version(path):
    return run(str(path), "--version", capture=True, timeout=15).strip()


def no_links(path):
    for parent in (*reversed(path.absolute().parents), path.absolute()):
        if parent.is_symlink():
            raise ValueError(f"Symlink in setup output path: {parent}")
    return path


@contextmanager
def setup_lock():
    no_links(TOOLS).mkdir(parents=True, exist_ok=True)
    fd = os.open(TOOLS / ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "w") as lock:
        entry = os.fstat(lock.fileno())
        if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
            raise ValueError("Setup lock must be an ordinary file")
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def verified_bytes(url, expected):
    with urlopen(url, timeout=60) as response:
        data = response.read(100 * 1024 * 1024 + 1)
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {url}")
    return data


def usable_node(folder):
    node, npm = folder / "node", folder / "npm"
    if not (node.is_file() and npm.is_file()):
        return False
    env = {**os.environ, "PATH": str(folder) + os.pathsep + os.environ.get("PATH", "")}
    release = re.fullmatch(r"v22\.(\d+)\.\d+", version(node))
    return (release is not None and int(release[1]) >= 12
            and bool(re.fullmatch(r"\d+\.\d+\.\d+", run(str(npm), "--version", capture=True, timeout=15, env=env).strip())))


def node_folder():
    configured = TOOLS / "node/bin"
    if configured.parent.exists():
        no_links(configured)
        if usable_node(configured):
            return configured
        raise ValueError("The local Node installation is incomplete or has the wrong version (requires Node.js 22.12+ within 22.x)")
    system = shutil.which("node")
    npm = shutil.which("npm")
    if system and npm and Path(system).parent == Path(npm).parent and usable_node(Path(system).parent):
        return Path(system).parent
    return None


def install_node():
    existing = node_folder()
    if existing:
        return existing
    pin = pins()["node"]
    data = verified_bytes(pin["url"], pin["sha256"])
    if not hasattr(tarfile, "data_filter"):
        raise SetupBlocked("Install an up-to-date CPython security patch with tarfile data filtering")
    with TemporaryDirectory(prefix="node-stage-", dir=TOOLS) as scratch:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as archive:
            archive.extractall(scratch, filter="data")
        staged = Path(scratch) / f"node-v{pin['version']}-linux-x64"
        if version(staged / "bin/node") != f"v{pin['version']}" or not usable_node(staged / "bin"):
            raise ValueError("Verified Node archive did not provide Node.js 22.12+ within 22.x and npm")
        staged.rename(TOOLS / "node")
    return TOOLS / "node/bin"


def ensure_venv():
    no_links(VENV)
    if not VENV.exists():
        venv.EnvBuilder(with_pip=True, symlinks=True).create(VENV)
    interpreter = VENV / "bin/python"
    if (not (VENV / "pyvenv.cfg").is_file() or not interpreter.is_file()
            or run(str(interpreter), "-c", "import sys; print(sys.prefix)", capture=True, timeout=15).strip() != str(VENV)):
        raise ValueError(".venv is not an isolated project environment")
    expected = f"{sys.version_info.major}.{sys.version_info.minor}"
    provided = run(str(interpreter), "-c", "import sys; print('%d.%d' % sys.version_info[:2])", capture=True, timeout=15)
    if provided.strip() != expected:
        raise SetupBlocked(f"Existing .venv uses Python {provided.strip()}, expected {expected}")
    return interpreter


def install_user():
    supported_host()
    check_series()
    if os.geteuid() == 0:
        raise SetupBlocked("Run repository setup as an unprivileged user")
    with setup_lock():
        python = ensure_venv()
        run(str(python), "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "-r", "requirements-dev.txt")
        run(str(python), "-m", "pip", "check")
        node = install_node()
        env = {**os.environ, "PATH": str(node) + os.pathsep + os.environ.get("PATH", "")}
        run(str(node / "npm"), "ci", "--prefix", "ci", "--ignore-scripts", "--no-audit", "--no-fund", env=env)
        destination = no_links(TOOLS / "containerlab")
        if not destination.exists():
            with TemporaryDirectory(prefix="clab-stage-", dir=TOOLS) as scratch:
                candidate = Path(scratch) / "release"
                run(str(python), "scripts/validate_ci_assets.py", "fetch", str(candidate))
                candidate.rename(destination)
        clab_verification()
        run(str(python), "scripts/validate_ci_assets.py", "workflows", env=env)
    print("PASS repository dependencies installed with no system package changes")


def clab_verification():
    path = no_links(TOOLS / "containerlab")
    pin = pins()["containerlab"]
    executable = no_links(path / "containerlab")
    schema = no_links(path / "clab.schema.json")
    if not executable.is_file() or not schema.is_file():
        raise SetupBlocked("Pinned Containerlab executable or schema missing. Run make setup.")
    if sha256(schema.read_bytes()).hexdigest() != pin["schema_sha256"]:
        raise ValueError("Installed Containerlab schema checksum mismatch")
    if sha256(executable.read_bytes()).hexdigest() != pin["binary_sha256"]:
        raise ValueError("Installed Containerlab executable checksum mismatch")
    release = run(str(executable), "version", capture=True, timeout=15)
    if not re.search(rf"^\s*version:\s*{re.escape(pin['version'])}\s*$", release, re.M):
        raise ValueError("Installed Containerlab version mismatch")


def wheel_pins(lock, series):
    specs = re.findall(r"^([A-Za-z0-9_.-]+)(?:\[[A-Za-z0-9_,.-]+\])?==([^; \\]+)([^\n]*)", lock, re.M)
    return {name: pin for name, pin, marker in specs if ";" not in marker or series < (3, 11)}


def verify_wheels(python):
    from importlib.metadata import version as _version

    lock = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    expected = wheel_pins(lock, sys.version_info[:2])
    if Path(sys.executable) == python:
        observed = {name: _version(name) for name in expected}
    else:
        code = "import json,sys; from importlib.metadata import version; print(json.dumps({n:version(n) for n in sys.argv[1:]}))"
        observed = json.loads(run(str(python), "-c", code, *expected, capture=True, timeout=30))
    if not expected or observed != expected:
        raise ValueError("Installed Python packages do not match the verified wheel lock")


def verify_installation():
    supported_host()
    check_series()
    python = VENV / "bin/python"
    if not python.is_file() or not (VENV / "pyvenv.cfg").is_file():
        raise SetupBlocked("Project virtual environment missing. Run make setup.")
    node = node_folder()
    if node is None:
        raise SetupBlocked("Node.js 22.12+ within 22.x and npm are required")
    clab_verification()
    env = {**os.environ, "PATH": str(node) + os.pathsep + os.environ.get("PATH", "")}
    verify_wheels(python)
    run(str(python), "-m", "pip", "check")
    run(str(python), "scripts/network_automation.py", "validate-inventory")
    run(str(node / "npm"), "ls", "--prefix", "ci", "--all", "--omit=dev", "--json", capture=True, env=env)
    run(str(python), "scripts/validate_ci_assets.py", "verify-workflows", env=env)
    print("PASS project virtual environment, Node lock installation, Containerlab, and Actionlint")


def inspect():
    errors = []
    try:
        supported_host()
        print("PASS Ubuntu 24.04, Linux amd64")
    except SetupBlocked as exc:
        errors.append(str(exc))
    try:
        check_series()
        print(f"PASS Python {platform.python_version()} matches a verified wheel series")
    except SetupBlocked as exc:
        errors.append(str(exc))
    for tool in COMMANDS:
        path = shutil.which(tool)
        print(f"{'PASS' if path else 'BLOCKED'} {tool}" + (f" {path}" if path else " missing"))
        if not path:
            errors.append(f"{tool} missing")
    node = node_folder()
    print(f"{'PASS' if node else 'BLOCKED'} Node.js 22.12+ within 22.x and npm")
    if node is None:
        errors.append("Compatible Node.js 22.12+ within 22.x and npm missing")
    try:
        clab_verification()
        print("PASS verified Containerlab 0.72.0")
    except SetupBlocked as exc:
        errors.append(str(exc))
    if not (VENV / "pyvenv.cfg").is_file():
        errors.append("Project virtual environment missing")
    for error in errors:
        print(f"BLOCKED {error}")
    return 2 if errors else 0


def plan():
    print("User setup: create .venv, install hash-locked Python packages, npm dependencies, and verified local tools.")
    print("System packages, only with explicit authorization: " + " ".join(PACKAGES))
    print("Docker installation: follow the official Ubuntu Engine instructions for an authorized fresh host.")
    print("Docker service and kernel modules: independent, gated setup targets.")
    print("Deployment and live acceptance remain separate.")
    supported_host()
    check_series()


def administrator(action, authorized):
    if not authorized or os.geteuid() != 0:
        raise SetupBlocked("Explicit authorization and an administrative shell are required")
    supported_host()
    if action == "system-packages":
        run("apt-get", "install", "--no-install-recommends", *PACKAGES, timeout=1800)
    elif action == "docker-service":
        if not shutil.which("dockerd"):
            raise SetupBlocked("Install an authorized Docker Engine first")
        run("systemctl", "start", "docker.service", timeout=90)
    else:
        for module in ("veth", "vrf", "mpls_router", "mpls_iptunnel"):
            run("modprobe", module, timeout=30)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "plan", "user", "doctor", "verify",
                                         "system-packages", "docker-service", "modules"))
    parser.add_argument("--authorized", action="store_true")
    args = parser.parse_args()
    try:
        if args.mode == "check":
            return inspect()
        if args.mode == "doctor":
            result = inspect()
            command = ("bash", "scripts/preflight.sh")
            return result or subprocess.run(command, cwd=ROOT, timeout=120).returncode
        if args.mode == "plan":
            plan()
        elif args.mode == "user":
            install_user()
        elif args.mode == "verify":
            verify_installation()
        else:
            administrator(args.mode, args.authorized)
    except SetupBlocked as exc:
        print(f"BLOCKED {exc}", file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
