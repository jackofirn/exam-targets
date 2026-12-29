"""What a course is: a grading plan plus the scores so far.

A course is plain JSON (see samples/), read by Course.from_dict, which checks
every value and raises ValueError with a sentence a person can act on.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date

MODES = ("weighted", "points")
KINDS = ("work", "exam", "extra")
DEFAULT_SCALE = [("A", 93), ("A-", 90), ("B+", 87), ("B", 83), ("B-", 80), ("C+", 77),
                 ("C", 73), ("C-", 70), ("D", 60), ("F", 0)]

# Rows a gradebook lists among the exams that are not exams: "Exam 1 feedback
# survey", "Practice final", "Exam total points". Used only inside an exam
# category, and only when the item doesn't say itself whether it counts.
_NOT_AN_EXAM = re.compile(r"\b(survey|questionnaire|feedback|practice|mock|sample|review|total|sum|average)\b", re.I)


def _number(value, what: str, low: float | None = None, high: float | None = None) -> float | None:
    """A finite number, or None when the box is empty."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{what} must be a number")
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number, not {value!r}") from None
    if not math.isfinite(n):
        raise ValueError(f"{what} must be a finite number")
    if low is not None and n < low:
        raise ValueError(f"{what} can't be below {low:g}")
    if high is not None and n > high:
        raise ValueError(f"{what} can't be above {high:g}")
    return n


def _whole(value, what: str) -> int:
    n = _number(value, what, 0, 500)
    if n is None:
        return 0
    if n != int(n):
        raise ValueError(f"{what} must be a whole number")
    return int(n)


def _text(value, what: str, longest: int = 120) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        raise ValueError(f"{what} is missing")
    if len(text) > longest:
        raise ValueError(f"{what} is longer than {longest} characters")
    return text


def _rows(value, what: str) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise ValueError(f"{what} must be a list of objects")
    if len(value) > 500:
        raise ValueError(f"{what}: too many rows")
    return value


@dataclass(frozen=True)
class Item:
    """One row of the gradebook. No score yet means it is still to come."""
    name: str
    score: float | None = None
    out_of: float | None = None
    due: str | None = None
    counts: bool | None = None          # None: decided from the category and the name

    @classmethod
    def from_dict(cls, d: dict, kind: str) -> "Item":
        name = _text(d.get("name"), "An item's name")
        score = _number(d.get("score"), f"{name}: score", 0, 1e6)
        out_of = _number(d.get("out_of"), f"{name}: out of", 0, 1e6)
        if kind != "extra":
            out_of = 100.0 if out_of is None else out_of
            if out_of == 0:
                raise ValueError(f"{name}: out of 0 points only works in an extra credit category")
        due = str(d.get("due") or "").strip() or None
        if due:
            try:
                due = date.fromisoformat(due).isoformat()
            except ValueError:
                raise ValueError(f"{name}: the date must look like 2030-05-14") from None
        counts = d.get("counts")
        if counts not in (None, True, False):
            raise ValueError(f"{name}: counts must be true, false or null")
        return cls(name, score, out_of, due, counts)

    def as_dict(self) -> dict:
        return {"name": self.name, "score": self.score, "out_of": self.out_of, "due": self.due, "counts": self.counts}


@dataclass(frozen=True)
class Category:
    name: str
    kind: str = "work"                  # work, exam or extra (credit)
    weight: float = 0.0                 # weighted courses: percent of the final grade
    points: float | None = None         # points courses: what the category adds up to; extra: the most it can add
    count: int = 0                      # how many items there will be, 0 = only the ones listed
    drop_lowest: int = 0
    equal: bool = False                 # average the percentages instead of adding up the points
    assume: float | None = None         # percent to expect on what's left, instead of the average so far
    items: tuple[Item, ...] = ()

    @classmethod
    def from_dict(cls, d: dict, mode: str) -> "Category":
        name = _text(d.get("name"), "A category's name", 80)
        kind = d.get("kind") or "work"
        if kind not in KINDS:
            raise ValueError(f"{name}: kind must be one of {', '.join(KINDS)}")
        weight = _number(d.get("weight"), f"{name}: weight", 0, 1000)
        if mode == "weighted" and kind != "extra" and weight is None:
            raise ValueError(f"{name}: a weighted course needs a weight for every category")
        count, drop = _whole(d.get("count"), f"{name}: count"), _whole(d.get("drop_lowest"), f"{name}: drop lowest")
        if count and drop >= count:
            raise ValueError(f"{name}: can't drop {drop} of {count}, at least one has to count")
        return cls(name, kind, weight or 0.0, _number(d.get("points"), f"{name}: points", 0, 1e6), count, drop,
                   bool(d.get("equal")), _number(d.get("assume"), f"{name}: expected percent", 0, 100),
                   tuple(Item.from_dict(i, kind) for i in _rows(d.get("items"), f"{name}: items")))

    def counts(self, item: Item) -> bool:
        """Does this row count? The item's own answer wins; otherwise a survey,
        practice paper or "total" row sitting among the exams does not."""
        if item.counts is not None:
            return item.counts
        return not (self.kind == "exam" and _NOT_AN_EXAM.search(item.name))

    def as_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "weight": self.weight, "points": self.points,
                "count": self.count, "drop_lowest": self.drop_lowest, "equal": self.equal, "assume": self.assume,
                "items": [i.as_dict() for i in self.items]}


@dataclass(frozen=True)
class Course:
    name: str
    mode: str = "weighted"
    credits: float | None = None
    pass_fail: bool = False
    round_to: int | None = None         # None: no rounding; 0: whole percent; 1: tenth. Halves go up
    scale: tuple[tuple[str, float], ...] = field(default_factory=lambda: tuple(DEFAULT_SCALE))
    categories: tuple[Category, ...] = ()

    @classmethod
    def from_dict(cls, d: dict) -> "Course":
        if not isinstance(d, dict):
            raise ValueError("A course must be a JSON object")
        mode = d.get("mode") or "weighted"
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        round_to = _number(d.get("round_to"), "Rounding", 0, 2)
        if round_to is not None and round_to != int(round_to):
            raise ValueError("Rounding must be 0, 1 or 2 decimals")
        cats = tuple(Category.from_dict(k, mode) for k in _rows(d.get("categories"), "categories"))
        names = [k.name.lower() for k in cats]
        if len(set(names)) != len(names):
            raise ValueError("Two categories have the same name")
        return cls(_text(d.get("name"), "The course name"), mode, _number(d.get("credits"), "Credits", 0, 100),
                   bool(d.get("pass_fail")), None if round_to is None else int(round_to),
                   clean_scale(d.get("scale")), cats)

    def as_dict(self) -> dict:
        return {"name": self.name, "mode": self.mode, "credits": self.credits, "pass_fail": self.pass_fail,
                "round_to": self.round_to, "scale": [{"letter": a, "min": b} for a, b in self.scale],
                "categories": [k.as_dict() for k in self.categories]}


def clean_scale(rows) -> tuple[tuple[str, float], ...]:
    """Letter cutoffs, highest first, always ending in a letter that starts at 0."""
    if not rows:
        return tuple(DEFAULT_SCALE)
    out = []
    for r in _rows(rows, "scale"):
        letter = _text(r.get("letter"), "A letter", 12)
        low = _number(r.get("min"), f"{letter}: cutoff", 0, 200)
        if low is None:
            raise ValueError(f"{letter}: cutoff is missing")
        out.append((letter, low))
    if len({a.lower() for a, _ in out}) != len(out) or len({b for _, b in out}) != len(out):
        raise ValueError("Each letter needs its own name and its own cutoff")
    out.sort(key=lambda r: -r[1])
    if out[-1][1] > 0:
        if any(a.lower() == "f" for a, _ in out):
            raise ValueError("The lowest letter must start at 0")
        out.append(("F", 0.0))
    return tuple(out)


def parse_scale(text: str) -> list[dict]:
    """"A 93, A- 90, B 80" as typed in the form."""
    rows = []
    for part in re.split(r"[,;\n]+", text or ""):
        if not part.strip():
            continue
        m = re.fullmatch(r"\s*(.+?)\s*[:=\s]\s*(\d+(?:\.\d+)?)\s*%?\s*", part)
        if not m:
            raise ValueError(f"Can't read the cutoff {part.strip()!r}. Write them like: A 93, A- 90, B 80")
        rows.append({"letter": m[1], "min": float(m[2])})
    return rows
