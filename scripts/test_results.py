"""Persist test-stage results without treating absent evidence as success."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import csv
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic
import xml.etree.ElementTree as ET

from automation.manifest import safe_path
from automation.profiles import PROFILES, runtime_settings
from validate_topology import ROOT, require


SUITE_VERSION = "part09.1"
SUMMARY = ("report.json", "report.md", "stages.xml", "stages.csv")


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def metadata():
    runtime = runtime_settings()
    git = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    return {"git_sha": git, "test_suite": SUITE_VERSION, "python": platform.python_version(),
            "os": platform.system(), "kernel": platform.release(),
            "execution_context": "github-actions" if os.getenv("GITHUB_ACTIONS") == "true" else "local",
            "frrouting": runtime["frrouting"]["version"],
            "frr_image": runtime["frrouting"]["image"],
            "frr_image_digest": runtime["frrouting"]["image"].split("@", 1)[1],
            "containerlab": runtime["containerlab"]["version"]}


@dataclass
class Stage:
    id: str
    phase: str
    category: str
    command: tuple
    profile: str | None = None
    required: bool = True
    status: str = "NOT RUN"
    started_at: str | None = None
    ended_at: str | None = None
    elapsed_seconds: float | None = None
    exit_code: int | None = None
    process_exit_code: int | None = None
    reason: str | None = "Stage has not executed"
    evidence: str | None = None
    cleanup: str | None = None


class Report:
    def __init__(self, directory, mode, evidence_kind, stages, *, suite_metadata=None):
        require(evidence_kind in {"offline", "parser", "runtime"}, "Unknown evidence category")
        self.directory, self.mode, self.evidence_kind = directory, mode, evidence_kind
        self.stages = {stage.id: stage for stage in stages}
        require(stages and len(self.stages) == len(stages), "Empty stage set or duplicate test stage ID")
        self.metadata = suite_metadata if suite_metadata is not None else metadata()
        self.created_at = timestamp()
        self.runtime_acceptance = "OPEN"
        self.write()

    @property
    def status(self):
        statuses = {stage.status for stage in self.stages.values() if stage.required}
        for status in ("FAIL", "BLOCKED", "NOT RUN"):
            if status in statuses:
                return status
        return "PASS"

    @property
    def exit_code(self):
        return {"PASS": 0, "FAIL": 1, "BLOCKED": 2, "NOT RUN": 2}[self.status]

    def begin(self, stage_id, evidence=None):
        stage = self.stages[stage_id]
        stage.started_at, stage.evidence = timestamp(), evidence
        stage.reason = "Stage was interrupted before recording a result"
        self.write()
        return monotonic()

    def complete(self, stage_id, clock, code, *, reason=None, process_code=None, cleanup=None):
        stage = self.stages[stage_id]
        stage.ended_at, stage.elapsed_seconds = timestamp(), round(monotonic() - clock, 6)
        stage.exit_code, stage.process_exit_code = code, code if process_code is None else process_code
        stage.status = "PASS" if code == 0 else "BLOCKED" if code == 2 else "FAIL"
        stage.reason = reason if stage.status != "PASS" else None
        require(stage.status == "PASS" or bool(reason), "Unsuccessful stages require a reason")
        stage.cleanup = cleanup
        self.write()
        print(f"{stage.status} {stage.id}" + (f" — {stage.reason}" if stage.reason else ""), flush=True)
        return stage.status == "PASS"

    def skip(self, stage_id, reason):
        stage = self.stages[stage_id]
        require(stage.started_at is None, "Cannot skip an executed stage")
        stage.reason = reason
        self.write()

    def write(self):
        rows = [asdict(stage) for stage in self.stages.values()]
        for row in rows:
            row["command"] = tuple(redact(argument) for argument in row["command"])
            if row["reason"] is not None:
                row["reason"] = redact(row["reason"])
        document = {"metadata": self.metadata, "created_at": self.created_at, "mode": self.mode, "status": self.status,
                    "runtime_acceptance": self.runtime_acceptance, "evidence_kind": self.evidence_kind,
                    "stages": rows}
        self.save("report.json", json.dumps(document, indent=2) + "\n")
        lines = [f"# Test run — {self.mode}", "", f"**Status** {self.status}  ",
                 f"**Runtime acceptance** {self.runtime_acceptance}  ",
                 f"**Evidence** {self.evidence_kind}", "",
                 "| Stage | Profile | Status | Seconds | Cleanup | Evidence | Reason |",
                 "| --- | --- | --- | --- | --- | --- | --- |"]
        for row in rows:
            fields = [row[key] for key in ("id", "profile", "status", "elapsed_seconds", "cleanup", "evidence", "reason")]
            lines.append("| " + " | ".join(str(value).replace("|", "\\|").replace("\n", " ")
                                            if value is not None else "—" for value in fields) + " |")
        self.save("report.md", "\n".join(lines) + "\n")
        suite = ET.Element("testsuite", name=f"backbone.{self.mode}", tests=str(len(rows)),
                           failures=str(sum(row["status"] == "FAIL" for row in rows)),
                           skipped=str(sum(row["status"] in {"BLOCKED", "NOT RUN"} for row in rows)),
                           errors="0")
        for row in rows:
            attributes = {"classname": f"{row['phase']}.{row['category']}", "name": row["id"]}
            if row["elapsed_seconds"] is not None:
                attributes["time"] = str(row["elapsed_seconds"])
            case = ET.SubElement(suite, "testcase", attributes)
            if row["status"] != "PASS":
                element = ET.SubElement(case, "failure" if row["status"] == "FAIL" else "skipped",
                                        {"type": row["status"], "message": row["reason"]})
                element.text = row["reason"]
        self.save("stages.xml", ET.tostring(suite, encoding="unicode") + "\n")
        pending = self.directory / "stages.tmp"
        with pending.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(Stage.__dataclass_fields__))
            writer.writeheader()
            writer.writerows(rows)
        pending.replace(self.directory / "stages.csv")

    def save(self, name, content):
        pending = self.directory / (name + ".tmp")
        pending.write_text(content, encoding="utf-8")
        pending.replace(self.directory / name)


def redact(value):
    return (value.replace(sys.executable, "<python>").replace(str(ROOT), "<checkout>")
            .replace(str(Path.home()), "<home>"))


def normalize_junit(path):
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid JUnit XML: {exc}") from exc
    suites = list(tree.iter("testsuite"))
    require(suites, "JUnit report contains no test suite")
    for suite in suites:
        suite.attrib.pop("hostname", None)
    tree.write(path, encoding="utf-8", xml_declaration=True)


def new_directory(kind, root=ROOT):
    base = safe_path(root, "test-results")
    base.mkdir(exist_ok=True)
    return Path(mkdtemp(prefix=f"{kind}-", dir=base))


def acceptance_reports(root):
    base = safe_path(root, "test-results")
    paths = [path for path in base.glob("acceptance-*/report.json")
             if not path.is_symlink() and not path.parent.is_symlink()]
    return sorted(paths, key=lambda path: (path.stat().st_mtime_ns, path.as_posix()), reverse=True)


def read_acceptance(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report["evidence_kind"] == "runtime", "Acceptance report has the wrong evidence category")
    return report


def latest_acceptance(root=ROOT):
    paths = acceptance_reports(root)
    require(paths, "No acceptance report exists")
    read_acceptance(paths[0])
    return paths[0].parent


def latest_full_acceptance(root=ROOT):
    """Choose the newest full attempt. The caller verifies it without falling back."""
    candidates = []
    for path in acceptance_reports(root):
        report = read_acceptance(path)
        mode = report["mode"]
        if mode != "runtime-all":
            require(mode in {f"runtime-{profile}" for profile in PROFILES},
                    "Unknown runtime report mode")
            continue
        comparison = [row["command"] for row in report["stages"] if row["id"] == "resilience"]
        require(len(comparison) == 1 and len(comparison[0]) == 2
                and comparison[0][0] == "compare_resilience.compare"
                and comparison[0][1] in {"none", "smoke", "full"}, "Cannot determine acceptance report scope")
        if comparison[0][1] == "full":
            created = report.get("created_at")
            if created is None:
                created = next((row.get("started_at") for row in report["stages"] if row["id"] == "inventory-static"), None)
            if created is None:  # A legacy report may have been interrupted before its first stage.
                started = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
            else:
                started = datetime.fromisoformat(created)
                require(started.utcoffset() is not None, "Acceptance report lacks a timezone")
            candidates.append((started, path.as_posix(), path.parent))
    require(candidates, "No full runtime acceptance report exists")
    return max(candidates)[2]
