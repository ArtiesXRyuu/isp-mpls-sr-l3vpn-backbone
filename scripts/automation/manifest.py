"""Hash deterministic builds and manage immutable deployment snapshots."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess

from validate_topology import require


BUILD_MANIFEST = "build-manifest.json"
DEPLOYMENT_MANIFEST = "deployment.json"
TOPOLOGY = "topology.clab.yml"
SNAPSHOT = "snapshot"


def digest(content):
    return sha256(content).hexdigest()


def hashes(files):
    return {name: digest(data) for name, data in sorted(files.items())}


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def safe_path(root, name):
    relative = PurePosixPath(name)
    require(name == relative.as_posix() and not relative.is_absolute() and relative.parts
            and all(re.fullmatch(r"[a-zA-Z0-9_.-]+", part) and part not in (".", "..")
                    for part in relative.parts), f"Unsafe output path {name!r}")
    # Check all ancestors, including the root supplied by the caller.
    path = root.absolute()
    for parent in (*reversed(path.parents), path):
        require(not parent.is_symlink(), f"Symlink in output path {parent}")
    for part in relative.parts:
        path = path / part
        require(not path.is_symlink(), f"Symlink in output path {path}")
    return path


def add_file(files, name, content):
    require(name not in files, f"Duplicate output path {name}")
    files[name] = content


def write_tree(root, files, *, readonly=False):
    for name, data in sorted(files.items()):
        path = safe_path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
        if readonly:
            path.chmod(0o444)


def tree_files(root):
    require(not root.is_symlink() and root.is_dir(), f"Build directory missing or unsafe: {root}")
    files = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        safe_path(root, name)
        require(path.is_file() or path.is_dir(), f"Unexpected non-regular build path {name}")
        if path.is_file():
            files[name] = path.read_bytes()
    return files


def build_manifest(profile, model, template_sources, helper_sources, files):
    return {
        "schema": 1, "profile": profile, "device_count": len(model.devices), "link_count": len(model.links),
        "image": model.runtime["frrouting"]["image"], "frrouting": model.runtime["frrouting"]["version"],
        "containerlab": model.runtime["containerlab"]["version"], "platform": model.runtime["platform"],
        "inventory_sha256": hashes(model.sources), "template_sha256": hashes(template_sources),
        "build_input_sha256": hashes(helper_sources), "generated_sha256": hashes(files),
    }


def verify_build(files, profile):
    require(BUILD_MANIFEST in files, "Missing build manifest")
    doc = json.loads(files[BUILD_MANIFEST])
    require(doc["schema"] == 1 and doc["profile"] == profile, "Build manifest schema or profile mismatch")
    actual = hashes({name: data for name, data in files.items() if name != BUILD_MANIFEST})
    expected = doc["generated_sha256"]
    mismatched = sorted(name for name in actual.keys() | expected.keys() if actual.get(name) != expected.get(name))
    require(not mismatched, "Build snapshot hash mismatch: " + ", ".join(mismatched))
    inventory = doc["inventory_sha256"]
    require(inventory == {name: value for name, value in actual.items() if name.startswith("inventory/")},
            "Inventory snapshot hash mismatch")
    return doc


def deployment_metadata(root, state, subnet, files, topology):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    content = verify_build(files, state["profile"])
    return {
        **content, "token": state["token"],
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")),
        "management_subnet": subnet, "python": platform.python_version(),
        "deployed_at": datetime.now(timezone.utc).isoformat(),
        "image_digest": content["image"].split("@", 1)[1], "runtime_validation": "NOT RUN",
        "build_manifest_sha256": digest(files[BUILD_MANIFEST]), "runtime_topology_sha256": digest(topology),
    }


def verify_deployment(directory, state):
    manifest_path = safe_path(directory, DEPLOYMENT_MANIFEST)
    raw = manifest_path.read_bytes()
    require(digest(raw) == state["manifest_sha256"], "Deployment manifest hash mismatch")
    doc = json.loads(raw)
    require(doc["token"] == state["token"] and doc["profile"] == state["profile"],
            "Deployment manifest ownership or profile mismatch")
    files = tree_files(safe_path(directory, SNAPSHOT))
    verified = verify_build(files, state["profile"])
    require(digest(files[BUILD_MANIFEST]) == doc["build_manifest_sha256"]
            and all(doc[key] == value for key, value in verified.items()),
            "Deployment build manifest hash mismatch")
    topology = safe_path(directory, TOPOLOGY)
    require(digest(topology.read_bytes()) == doc["runtime_topology_sha256"], "Runtime topology hash mismatch")
    return doc
