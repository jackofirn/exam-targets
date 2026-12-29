"""The arithmetic. Pure functions on a Course: no database, no web, no clock.

    standing(course)              the grade on what has been scored so far
    heading(course)               the grade if the rest goes the way it has
    targets(course, "exams")      what each letter needs on the remaining exams
    what_if(course, {key: pct})   the grade with chosen scores on work to come
    report(course)                all of it as one JSON-ready dict

Everything rests on one function, final(): fill in a percent for each piece of
work to come, apply the drops, add the categories up.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .model import Category, Course

EPS = 1e-9
SCOPES = ("exams", "next", "all")
GPA_POINTS = {"A+": 4.0, "A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7, "C+": 2.3, "C": 2.0,
              "C-": 1.7, "D+": 1.3, "D": 1.0, "D-": 0.7, "E": 0.0, "F": 0.0}


@dataclass(frozen=True)
class Slot:
    """A piece of work with no score yet."""
    key: str                    # "<category>.<item>", or "<category>.+<n>" for one only the count promises
    name: str
    category: int
    out_of: float
    exam: bool
    due: str | None = None


@dataclass(frozen=True)
class Score:
    """A category's result once its drops are taken."""
    pct: float
    earned: float
    possible: float
    kept: int
    dropped: frozenset


# ---- one category, one course ------------------------------------------------

def score(cat: Category, marks: list[tuple]) -> Score | None:
    """marks: (key, points, out of). The lowest percentages are dropped, but
    never the last one standing."""
    if not marks:
        return None
    low = sorted(marks, key=lambda m: m[1] / m[2])
    n = min(cat.drop_lowest, len(low) - 1)
    kept = low[n:]
    earned, possible = sum(m[1] for m in kept), sum(m[2] for m in kept)
    pct = 100 * (sum(m[1] / m[2] for m in kept) / len(kept) if cat.equal else earned / possible)
    if cat.equal:               # every item the same size, so points courses add up right too
        earned = pct / 100 * possible
    return Score(pct, earned, possible, len(kept), frozenset(m[0] for m in low[:n]))


def graded(c: int, cat: Category) -> list[tuple]:
    return [(f"{c}.{j}", i.score, i.out_of) for j, i in enumerate(cat.items)
            if i.score is not None and cat.counts(i)]


def base_pct(course: Course, scores: dict[int, Score | None]) -> float | None:
    """The categories put together, without extra credit. A category with no
    score yet is left out and the others share its weight."""
    have = [(course.categories[c], s) for c, s in scores.items() if s]
    if course.mode == "points":
        possible = sum(s.possible for _, s in have)
        return 100 * sum(s.earned for _, s in have) / possible if possible else None
    weight = sum(k.weight for k, _ in have)
    return sum(k.weight * s.pct for k, s in have) / weight if weight else None


def extra_points(course: Course) -> float:
    """Extra credit earned: points in a points course, percentage points of the
    final grade in a weighted one. Only what already has a score."""
    total = 0.0
    for k in course.categories:
        if k.kind == "extra":
            got = sum(i.score for i in k.items if i.score is not None and k.counts(i))
            total += got if k.points is None else min(got, k.points)
    return total


# ---- the work to come ----------------------------------------------------------

def slots(course: Course) -> list[Slot]:
    """Every piece of work without a score: the listed ones, plus unnamed ones
    up to the category's count (or its points, or one if nothing is listed)."""
    out = []
    for c, k in enumerate(course.categories):
        if k.kind == "extra":
            continue
        listed = [(j, i) for j, i in enumerate(k.items) if k.counts(i)]
        out += [Slot(f"{c}.{j}", i.name, c, i.out_of, k.kind == "exam", i.due) for j, i in listed if i.score is None]
        sizes = sorted(i.out_of for _, i in listed)
        size = sizes[len(sizes) // 2] if sizes else 100.0
        missing = max(0, k.count - len(listed))
        total = k.points if course.mode == "points" else None
        if total:
            left = total - sum(sizes)
            if k.drop_lowest and k.count:
                size = total / (k.count - k.drop_lowest)
            elif left > EPS and not k.drop_lowest:
                missing = missing or 1
                size = left / missing
        if not missing and not listed and (total or course.mode == "weighted"):
            missing = 1
        for n in range(missing):
            alone = missing == 1 and not listed
            out.append(Slot(f"{c}.+{n}", k.name if alone else f"{k.name}, no. {len(listed) + n + 1}", c, size,
                            k.kind == "exam"))
    return out


def next_exam(left: list[Slot]) -> Slot | None:
    """The exam with the earliest date; undated ones come after, in list order."""
    return min((s for s in left if s.exam), key=lambda s: s.due or "9999", default=None)


def paces(course: Course) -> dict[int, tuple[float | None, str]]:
    """What to expect on the work to come in each category, and why:
    {category: (percent, basis)}. Never above 100."""
    now = {c: score(k, graded(c, k)) for c, k in enumerate(course.categories) if k.kind != "extra"}
    exams = [s.pct for c, s in now.items() if s and course.categories[c].kind == "exam"]
    base = base_pct(course, now)
    out = {}
    for c, s in now.items():
        k = course.categories[c]
        if k.assume is not None:
            pct, why = k.assume, "you set this"
        elif s:
            pct, why = s.pct, "your average here"
        elif k.kind == "exam" and exams:
            pct, why = sum(exams) / len(exams), "your other exams"
        elif base is not None:
            pct, why = base, "your course so far; nothing is scored here yet"
        else:
            pct, why = None, "nothing scored yet"
        out[c] = (None if pct is None else min(100.0, pct), why)
    return out


# ---- the final grade -------------------------------------------------------------

def end_scores(course: Course, left: list[Slot], pct: dict[str, float]) -> dict[int, Score | None]:
    marks = {c: graded(c, k) for c, k in enumerate(course.categories) if k.kind != "extra"}
    for s in left:
        marks[s.category].append((s.key, pct[s.key] * s.out_of / 100, s.out_of))
    return {c: score(course.categories[c], m) for c, m in marks.items()}


def bonus_pct(course: Course, left: list[Slot]) -> float:
    """Extra credit in percent of the final grade. In a points course it is
    measured against the whole course's points, also before the end."""
    extra = extra_points(course)
    if not extra or course.mode == "weighted":
        return extra
    full = end_scores(course, left, {s.key: 100.0 for s in left})
    possible = sum(s.possible for s in full.values() if s)
    return 100 * extra / possible if possible else 0.0


def final(course: Course, left: list[Slot], pct: dict[str, float]) -> float | None:
    """The grade at the end of the term, with pct[key] percent on each piece of work to come."""
    base = base_pct(course, end_scores(course, left, pct))
    return None if base is None else base + bonus_pct(course, left)


def standing(course: Course) -> float | None:
    now = {c: score(k, graded(c, k)) for c, k in enumerate(course.categories) if k.kind != "extra"}
    base = base_pct(course, now)
    return None if base is None else base + bonus_pct(course, slots(course))


def expected(course: Course, left: list[Slot]) -> dict[str, float | None]:
    pace = paces(course)
    return {s.key: pace[s.category][0] for s in left}


def heading(course: Course) -> float | None:
    left = slots(course)
    pct = expected(course, left)
    return None if None in pct.values() else final(course, left, pct)


def what_if(course: Course, chosen: dict[str, float]) -> float | None:
    """The final grade with chosen percents by slot key; the rest at your pace.
    None while some of the rest has no pace (nothing scored yet)."""
    left = slots(course)
    pct = expected(course, left)
    unknown = set(chosen) - set(pct)
    if unknown:
        raise ValueError(f"No such work to come: {', '.join(sorted(unknown))}")
    pct.update(chosen)
    return None if None in pct.values() else final(course, left, pct)


# ---- letters ------------------------------------------------------------------------

def rounded(course: Course, pct: float) -> float:
    """The percent the cutoffs are compared with. Halves round up."""
    if course.round_to is None:
        return pct
    f = 10 ** course.round_to
    return math.floor(pct * f + 0.5 + EPS) / f


def reaches(course: Course, pct: float | None, cutoff: float) -> bool:
    return pct is not None and rounded(course, pct) >= cutoff - EPS


def letter(course: Course, pct: float | None) -> str | None:
    return None if pct is None else next((a for a, low in course.scale if reaches(course, pct, low)), course.scale[-1][0])


# ---- targets --------------------------------------------------------------------------

def targets(course: Course, scope: str = "exams") -> dict:
    """For each letter, the lowest percent that reaches it, scored equally on:
    "exams" every exam still to come, "next" the next exam only, "all" all
    remaining work. Anything outside the scope is taken at your pace.

    Row status:
      secured       yours even with zeros on everything left
      any_score     yours at your pace even with 0% here
      reachable     needs `need` percent here
      out_of_reach  needs more than 100% here (`need` says how much, when known)
      impossible    out of reach even with 100% on everything left
    """
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {', '.join(SCOPES)}")
    left = slots(course)
    upcoming = next_exam(left)
    vary = [s for s in left if scope == "all" or (scope == "exams" and s.exam) or (scope == "next" and s is upcoming)]
    out = {"scope": scope, "on": [{"key": s.key, "name": s.name, "out_of": s.out_of} for s in vary],
           "rows": [], "reason": None}
    if not vary:
        out["reason"] = "nothing_left"
        return out
    keys = {s.key for s in vary}
    pct = expected(course, left)
    if any(v is None for key, v in pct.items() if key not in keys):
        out["reason"] = "no_pace"
        return out

    def end(x: float) -> float | None:
        return final(course, left, {**pct, **dict.fromkeys(keys, x)})

    curve = [end(float(x)) for x in range(101)]
    if curve[0] is None:                    # every weight is 0: there is no grade to aim for
        out["reason"] = "no_weights"
        return out
    floor, ceiling = (final(course, left, {s.key: v for s in left}) for v in (0.0, 100.0))
    for name, low in course.scale:
        if low <= 0:
            continue
        need = _lowest(course, low, curve, end)
        if reaches(course, floor, low):
            status, need = "secured", 0.0
        elif not reaches(course, ceiling, low):
            status = "impossible"
        elif need is None or need > 100:
            status = "out_of_reach"
        else:
            status = "any_score" if need == 0 else "reachable"
        row = {"letter": name, "min": low, "status": status, "need": need, "points": None}
        if len(vary) == 1 and status == "reachable":
            row["points"] = math.ceil(need * vary[0].out_of / 10 - EPS) / 10
        out["rows"].append(row)
    return out


def _lowest(course: Course, cutoff: float, curve: list, end) -> float | None:
    """The lowest percent, to a tenth and rounded up, from which every higher
    score reaches the cutoff. Above 100 when 100 isn't enough; None beyond 200.

    Every whole percent is checked instead of trusting the curve to rise: when
    dropped items have different sizes, a better score can swap which one is
    dropped and nudge the total down."""
    if not reaches(course, curve[100], cutoff):
        if not reaches(course, end(200.0), cutoff):
            return None
        a, b = 100.0, 200.0
        while b - a > 1e-7:
            mid = (a + b) / 2
            a, b = (a, mid) if reaches(course, end(mid), cutoff) else (mid, b)
        return math.ceil(b * 10 - 1e-5) / 10
    v = 100
    while v > 0 and reaches(course, curve[v - 1], cutoff):
        v -= 1
    if v == 0:
        return 0.0
    best = float(v)
    for t in range(9, 0, -1):
        x = v - 1 + t / 10
        if not reaches(course, end(x), cutoff):
            break
        best = x
    return round(best, 1)


# ---- everything for a page ------------------------------------------------------------------

def drops(course: Course) -> list[dict]:
    """Skips: how many lowest scores each category drops, how many zeros have
    used them, and how many are left (below 0: that many zeros count)."""
    out = []
    for c, k in enumerate(course.categories):
        if k.drop_lowest and k.kind != "extra":
            zeros = sum(1 for m in graded(c, k) if m[1] == 0)
            out.append({"category": k.name, "allowed": k.drop_lowest, "zeros": zeros, "left": k.drop_lowest - zeros})
    return out


def warnings(course: Course) -> list[str]:
    out = []
    main = [k for k in course.categories if k.kind != "extra"]
    if not main:
        return ["This course has no categories yet, so there is no grade to work out."]
    if course.mode == "weighted":
        total = sum(k.weight for k in main)
        if abs(total - 100) > 0.01:
            out.append(f"The weights add up to {total:g}%, not 100%. They are scaled to fit.")
    for k in main:
        listed = [i for i in k.items if k.counts(i)]
        if k.count and len(listed) > k.count:
            out.append(f"{k.name}: {len(listed)} items are listed but the plan says {k.count}.")
        if course.mode == "points":
            if not listed and not k.points:
                out.append(f"{k.name} has no points and no items, so it is left out.")
            size = sum(i.out_of for i in listed)
            if k.points and not k.drop_lowest and size > k.points + 0.01:
                out.append(f"{k.name}: the items add up to {size:g} points, the plan says {k.points:g}.")
        ignored = [i.name for i in k.items if i.counts is None and not k.counts(i)]
        if ignored:
            out.append(f"{k.name}: not counted as an exam, going by the name: {', '.join(ignored)}. "
                       "Set Counts to Yes if that is wrong.")
    return out


def report(course: Course) -> dict:
    left = slots(course)
    pace = paces(course)
    pct = expected(course, left)
    # What an item is worth is asked before anything is scored too: 100% stands in for a missing pace.
    ends = end_scores(course, left, {key: 100.0 if v is None else v for key, v in pct.items()})
    total_weight = sum(course.categories[c].weight for c, s in ends.items() if s)
    total_points = sum(s.possible for s in ends.values() if s)
    current = {c: score(k, graded(c, k)) for c, k in enumerate(course.categories) if k.kind != "extra"}

    def worth(c: int, out_of: float) -> float | None:
        """Percentage points of the final grade, if this item isn't dropped."""
        s, k = ends[c], course.categories[c]
        share = 1 / s.kept if k.equal else out_of / s.possible
        if course.mode == "points":
            return 100 * share * s.possible / total_points
        return 100 * k.weight / total_weight * share if total_weight else None

    cats = []
    for c, k in enumerate(course.categories):
        extra = k.kind == "extra"
        s = None if extra else current[c]
        rows = []
        for j, i in enumerate(k.items):
            counts = k.counts(i)
            rows.append({**i.as_dict(), "key": f"{c}.{j}", "in_grade": counts,
                         "dropped": bool(s and f"{c}.{j}" in s.dropped),
                         "worth": worth(c, i.out_of) if counts and not extra else None})
        cats.append({"name": k.name, "kind": k.kind, "weight": k.weight, "points": k.points,
                     "now": s.pct if s else None, "pace": None if extra else pace[c][0],
                     "basis": None if extra else pace[c][1], "items": rows,
                     "left": sum(1 for x in left if x.category == c)})
    now, end = standing(course), heading(course)
    floor = final(course, left, {s.key: 0.0 for s in left})
    ceiling = final(course, left, {s.key: 100.0 for s in left})
    upcoming = next_exam(left)
    return {"name": course.name, "mode": course.mode, "credits": course.credits, "pass_fail": course.pass_fail,
            "scale": [{"letter": a, "min": b} for a, b in course.scale],
            "now": now, "now_letter": letter(course, now), "heading": end, "heading_letter": letter(course, end),
            "lowest": floor, "highest": ceiling, "finished": not left and now is not None,
            "extra": extra_points(course), "categories": cats, "drops": drops(course), "warnings": warnings(course),
            "coming": [{"key": s.key, "name": s.name, "category": course.categories[s.category].name, "exam": s.exam,
                        "due": s.due, "out_of": s.out_of, "pace": pct[s.key], "worth": worth(s.category, s.out_of),
                        "next": s is upcoming}
                       for s in sorted(left, key=lambda s: s.due or "9999")],
            "targets": {scope: targets(course, scope) for scope in SCOPES}}


def gpa(courses: list[Course]) -> dict:
    """GPA on the common US 4.0 scale from each course's letter and credits.
    Pass/fail courses, ones without credits and unknown letters are left out."""
    def one(pct_of):
        rows = [(k.credits, GPA_POINTS[mark]) for k in courses if k.credits and not k.pass_fail
                and (mark := letter(k, pct_of(k))) in GPA_POINTS]
        hours = sum(h for h, _ in rows)
        return {"gpa": sum(h * p for h, p in rows) / hours if hours else None, "credits": hours}
    return {"now": one(standing), "heading": one(heading)}
