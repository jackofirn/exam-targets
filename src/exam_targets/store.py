"""Courses in one SQLite file, each stored as the JSON described in docs/FORMAT.md."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from importlib import resources
from pathlib import Path

from .model import Course

SCHEMA = """CREATE TABLE IF NOT EXISTS courses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  data TEXT NOT NULL,
  sample INTEGER NOT NULL DEFAULT 0
)"""


def default_path() -> Path:
    return Path(os.environ.get("EXAM_TARGETS_DB") or Path.home() / ".exam-targets" / "courses.db").expanduser()


def samples() -> list[dict]:
    """The made-up courses that ship with the app."""
    folder = resources.files("exam_targets") / "samples"
    files = sorted((f for f in folder.iterdir() if f.name.endswith(".json")), key=lambda f: f.name)
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._open()) as con, con:
            new = not con.execute("SELECT 1 FROM sqlite_master WHERE name='courses'").fetchone()
            con.execute(SCHEMA)
        if new:
            self.add_samples()

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def all(self) -> list[tuple[int, Course, bool]]:
        with closing(self._open()) as con:
            rows = con.execute("SELECT id, data, sample FROM courses ORDER BY id").fetchall()
        return [(i, Course.from_dict(json.loads(d)), bool(s)) for i, d, s in rows]

    def get(self, course_id: int) -> Course | None:
        with closing(self._open()) as con:
            row = con.execute("SELECT data FROM courses WHERE id=?", (course_id,)).fetchone()
        return Course.from_dict(json.loads(row[0])) if row else None

    def add(self, course: Course, sample: bool = False) -> int:
        with closing(self._open()) as con, con:
            return con.execute("INSERT INTO courses (data, sample) VALUES (?, ?)",
                               (json.dumps(course.as_dict()), int(sample))).lastrowid

    def save(self, course_id: int, course: Course) -> None:
        with closing(self._open()) as con, con:
            con.execute("UPDATE courses SET data=? WHERE id=?", (json.dumps(course.as_dict()), course_id))

    def delete(self, course_id: int) -> None:
        with closing(self._open()) as con, con:
            con.execute("DELETE FROM courses WHERE id=?", (course_id,))

    def add_samples(self) -> None:
        for d in samples():
            self.add(Course.from_dict(d), sample=True)

    def remove_samples(self) -> None:
        with closing(self._open()) as con, con:
            con.execute("DELETE FROM courses WHERE sample=1")
