"""Versioned outputs. Only a completed run gets a manifest."""
from pathlib import Path
import csv
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from . import __version__
from .project import read_config, check_location


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


class Run:
    def __init__(self, course, stage):
        self.root = Path(course).resolve()
        check_location(self.root)
        self.cfg = read_config(self.root)
        folder = self.root / {"glossary":"glossary","edit":"manuscript","validation":"reports","publish":"dist"}.get(stage,"indexes")
        if folder.resolve() != folder or not folder.is_dir():
            raise ValueError("输出目录不存在或指向其他位置")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.path = folder / f"{stage}-{stamp}-{uuid4().hex[:8]}"
        self.path.mkdir()
        self.issues = []
        self.inputs = {}
        self.record(self.root / "project.yaml")
        if stage=="audio" and (self.root/"configs/audio.json").is_file():
            self.record(self.root/"configs/audio.json")

    def record(self, path):
        self.inputs[str(path.resolve())] = sha(path)
        return path

    def issue(self, kind, **fields):
        self.issues.append(dict(kind=kind, **fields))

    def finish(self, **summary):
        write(self.path / "issues.json", self.issues)
        summary.update(issues=len(self.issues), course_id=self.cfg["course_id"], version=__version__)
        write(self.path / "manifest.json", dict(summary=summary, inputs=self.inputs))
        return dict(output=str(self.path), **summary)
