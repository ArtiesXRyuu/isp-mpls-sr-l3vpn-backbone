"""Compare published builds and report drift without updating files."""

from difflib import unified_diff
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from automation.generate_configs import BUILD_MARKER, BUILD_MARKER_CONTENT, BUILD_ROOT, REFERENCE_DIRS
from automation.manifest import safe_path, tree_files, verify_build
from validate_topology import require


def differences(expected, actual, scope):
    changes = []
    for name in sorted(expected.keys() | actual.keys()):
        old, new = actual.get(name), expected.get(name)
        if old == new:
            continue
        kind = "missing" if old is None else "unexpected" if new is None else "modified"
        lines = unified_diff((old or b"").decode("utf-8", errors="replace").splitlines(),
                             (new or b"").decode("utf-8", errors="replace").splitlines(),
                             fromfile=f"{scope}/{name}" if old is not None else "/dev/null",
                             tofile=f"expected/{name}" if new is not None else "/dev/null", lineterm="")
        changes.append({"scope": scope, "file": name, "kind": kind, "diff": "\n".join(lines)})
    return changes


def reference_files(generator):
    root = generator.root
    files = {}
    topology = safe_path(root, "topology.clab.yml")
    if topology.is_file():
        files[topology.name] = topology.read_bytes()
    for directory in REFERENCE_DIRS:
        path = safe_path(root, f"configs/{directory}")
        if not path.exists():
            continue
        for child in path.iterdir():
            name = child.relative_to(root).as_posix()
            # Shared Linux-shell helpers remain maintained source files.
            if child.name.endswith(".conf") or child.name.startswith("daemons"):
                require(safe_path(root, name).is_file(), f"Unsafe reference file {name}")
                files[name] = child.read_bytes()
    return files


def check_references(generator):
    return differences(generator.references(), reference_files(generator), "tracked")


def check_generated(generator, profiles):
    directory = safe_path(generator.root, BUILD_ROOT)
    changes = check_references(generator)
    if directory.exists():
        marker = safe_path(directory, BUILD_MARKER)
        if not marker.is_file() or marker.read_bytes() != BUILD_MARKER_CONTENT:
            changes.append({"scope": BUILD_ROOT, "file": BUILD_MARKER,
                            "kind": "modified" if marker.exists() else "missing", "diff": ""})
        for child in sorted(directory.iterdir()):
            if child.name not in {BUILD_MARKER, *generator.builds}:
                changes.append({"scope": BUILD_ROOT, "file": child.name, "kind": "unexpected", "diff": ""})
    for profile in profiles:
        path = safe_path(directory, profile)
        actual = tree_files(path) if path.exists() else {}
        expected = generator.builds[profile]
        changes.extend(differences(expected, actual, f"{BUILD_ROOT}/{profile}"))
        if actual == expected:
            verify_build(actual, profile)
    return changes


def emit_drift(rows, machine=False):
    if machine:
        print(json.dumps({"status": "FAIL" if rows else "PASS", "drift": rows}, indent=2))
    elif rows:
        for row in rows:
            print(f"{row['kind'].upper()} {row['scope']}/{row['file']}")
            if row["diff"]:
                print(row["diff"])
    else:
        print("PASS generated configurations and tracked references match")


def sync_references(generator):
    """Update only generated reference paths, with rollback on publication errors."""
    expected = generator.references()
    current = reference_files(generator)
    changes = differences(expected, current, "tracked")
    require(not any(change["kind"] == "unexpected" for change in changes),
            "Unexpected reference paths exist. Remove or relocate them before synchronization.")
    published = []
    with TemporaryDirectory(prefix=".reference-sync-", dir=generator.root) as scratch:
        stage = Path(scratch)
        for change in changes:
            name = change["file"]
            target = safe_path(generator.root, name)
            pending = safe_path(stage, name)
            require(target.parent.is_dir(), f"Missing reference directory {target.parent}")
            pending.parent.mkdir(parents=True, exist_ok=True)
            pending.write_bytes(expected[name])
        try:
            for change in changes:
                name = change["file"]
                safe_path(stage, name).replace(safe_path(generator.root, name))
                published.append(name)
        except BaseException:
            for name in reversed(published):
                target = safe_path(generator.root, name)
                if name in current:
                    undo = stage / "undo"
                    undo.write_bytes(current[name])
                    os.replace(undo, target)
                else:
                    target.unlink()
            raise
    return len(changes)
