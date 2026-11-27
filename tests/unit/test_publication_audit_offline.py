import os
import subprocess
import sys

import pytest

from automation.manifest import tree_files
from validate_topology import ROOT

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression]


PUBLISH_CHILD = """
import os
from pathlib import Path
import sys
from unittest.mock import patch
from automation import generate_configs
import lab

root, mode = Path(sys.argv[1]), sys.argv[2]
lab.RUNTIME = root / "runtime"
publish = generate_configs.exchange_trees
def stop(staged, target):
    if mode == "after":
        publish(staged, target)
    os._exit(36)

with lab.locked():
    if mode in {"before", "after"}:
        with patch.object(generate_configs, "exchange_trees", side_effect=stop):
            generate_configs.publish_tree(root, "output", {"generation": b"new"}, replace=True)
    else:
        generate_configs.publish_tree(root, "output", {"generation": mode.encode()}, replace=True)
"""


def publisher(tmp_path, mode):
    return subprocess.Popen([sys.executable, "-c", PUBLISH_CHILD, str(tmp_path), mode], cwd=ROOT,
                            env={**os.environ, "PYTHONPATH": str(ROOT / "scripts")})


@pytest.mark.parametrize("mode,expected", [("before", b"old"), ("after", b"new")])
def test_publication_process_exit_never_hides_current_build(tmp_path, mode, expected):
    target = tmp_path / "output"
    target.mkdir()
    (target / "generation").write_bytes(b"old")
    orphan = tmp_path / ".build-unexpected"
    orphan.mkdir()
    (orphan / "keep").write_text("unrelated staging")
    assert publisher(tmp_path, mode).wait(timeout=20) == 36
    assert tree_files(target) == {"generation": expected}
    assert publisher(tmp_path, "next").wait(timeout=20) == 0
    assert tree_files(target) == {"generation": b"next"}
    assert (orphan / "keep").read_text() == "unrelated staging"


def test_concurrent_publishers_leave_a_complete_tree(tmp_path):
    workers = [publisher(tmp_path, mode) for mode in ("one", "two")]
    try:
        assert [worker.wait(timeout=20) for worker in workers] == [0, 0]
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
                worker.wait(timeout=20)
    result = tree_files(tmp_path / "output")
    assert result in ({"generation": b"one"}, {"generation": b"two"})
