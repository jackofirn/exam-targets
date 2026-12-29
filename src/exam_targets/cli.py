"""exam-targets             start the web app
exam-targets report FILE  print a course's targets from a JSON file ("-" reads stdin)
exam-targets sample [N]   print one of the made-up courses as JSON, to copy from"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .engine import SCOPES, report
from .model import Course
from .store import default_path, samples

TITLES = {"exams": "the same score on every exam left", "next": "the next exam only", "all": "everything left"}
REASONS = {"nothing_left": "nothing left to score", "no_pace": "no scores yet to judge the other work by",
           "no_weights": "every weight is 0"}


def percent(x: float | None, places: int = 2) -> str:
    """Cut off, not rounded, so 89.996 never reads as a 90 that missed the cutoff."""
    if x is None:
        return "-"
    f = 10 ** places
    text = f"{int(x * f + 1e-6) / f:.{places}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text) + "%"


def need_text(row: dict) -> str:
    if row["status"] == "reachable":
        points = f" ({row['points']:g} points)" if row["points"] is not None else ""
        return f"{row['need']:g}%{points}"
    if row["status"] == "out_of_reach":
        return f"would need {row['need']:g}%" if row["need"] else "out of reach here"
    return {"secured": "secured", "any_score": "any score", "impossible": "no longer possible"}[row["status"]]


def print_report(r: dict) -> None:
    print(r["name"])
    print(f"  now      {percent(r['now']):>8}  {r['now_letter'] or ''}")
    print(f"  heading  {percent(r['heading']):>8}  {r['heading_letter'] or ''}")
    print(f"  range    {percent(r['lowest'])} to {percent(r['highest'])}")
    for w in r["warnings"]:
        print(f"  note: {w}")
    for scope in SCOPES:
        t = r["targets"][scope]
        print(f"\n  Needed on {TITLES[scope]}" + (f": {', '.join(s['name'] for s in t['on'])}" if t["on"] else ""))
        if t["reason"]:
            print(f"    {REASONS[t['reason']]}")
        for row in t["rows"]:
            print(f"    {row['letter']:<4}{need_text(row)}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="exam-targets", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default=os.environ.get("EXAM_TARGETS_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=os.environ.get("EXAM_TARGETS_PORT", "8000"))
    p.add_argument("--db", help=f"database file (default {default_path()})")
    sub = p.add_subparsers(dest="command")
    rep = sub.add_parser("report", help="print a course's targets")
    rep.add_argument("file")
    rep.add_argument("--json", action="store_true", help="print everything as JSON")
    sam = sub.add_parser("sample", help="print a made-up course")
    sam.add_argument("number", nargs="?", type=int, default=1, choices=range(1, len(samples()) + 1))
    a = p.parse_args(argv)

    if a.command == "sample":
        print(json.dumps(samples()[a.number - 1], indent=2))
        return 0
    if a.command == "report":
        try:
            if a.file == "-":
                data = json.load(sys.stdin)
            else:
                with open(a.file, encoding="utf-8") as f:
                    data = json.load(f)
            r = report(Course.from_dict(data))
        except (OSError, ValueError) as e:
            print(f"exam-targets: {e}", file=sys.stderr)
            return 1
        print(json.dumps(r, indent=2)) if a.json else print_report(r)
        return 0

    import uvicorn

    from .web import create_app
    print(f"Exam Targets: http://{a.host}:{a.port}  (Ctrl+C stops it)")
    uvicorn.run(create_app(a.db or default_path(), hosts=[a.host]), host=a.host, port=a.port, log_level="warning")
    return 0
