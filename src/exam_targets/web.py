"""The web app: thin pages over engine.report. create_app(path) builds it."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import engine
from .cli import need_text, percent
from .model import DEFAULT_SCALE, Course, parse_scale
from .store import Store

HERE = Path(str(resources.files("exam_targets")))
COUNTS = {"auto": None, "yes": True, "no": False}


def _plan_from_form(form, old: dict | None) -> dict:
    """The plan page's form as a course dict. Scores travel along: a row that
    came from a saved category keeps that category's items."""
    cats = []
    columns = {f: form.getlist(f) for f in ("cat_from", "cat_name", "cat_kind", "cat_weight", "cat_points",
                                            "cat_count", "cat_drop", "cat_equal", "cat_assume")}
    if len({len(v) for v in columns.values()}) > 1:
        raise ValueError("The form was incomplete, please try again")
    before = (old or {}).get("categories") or []
    for row in zip(*columns.values()):
        came, name, kind, weight, points, count, drop, equal, assume = row
        if not name.strip():
            continue
        items = before[int(came)]["items"] if came.isdigit() and int(came) < len(before) else []
        cats.append({"name": name, "kind": kind, "weight": weight, "points": points, "count": count,
                     "drop_lowest": drop, "equal": equal == "yes", "assume": assume, "items": items})
    return {"name": form.get("name"), "mode": form.get("mode"), "credits": form.get("credits"),
            "pass_fail": form.get("pass_fail") == "yes", "round_to": form.get("round_to"),
            "scale_text": form.get("scale", ""), "categories": cats}


def _scores_from_form(form, course: dict) -> dict:
    columns = {f: form.getlist(f) for f in ("item_cat", "item_name", "item_score", "item_out_of", "item_due",
                                            "item_counts")}
    if len({len(v) for v in columns.values()}) > 1:
        raise ValueError("The form was incomplete, please try again")
    items: list[list] = [[] for _ in course["categories"]]
    for c, name, score, out_of, due, counts in zip(*columns.values()):
        if not c.isdigit() or int(c) >= len(items):
            raise ValueError("The grading plan changed in another tab, please reload")
        if not name.strip():
            if score.strip():
                raise ValueError("A score has no name next to it")
            continue
        items[int(c)].append({"name": name, "score": score, "out_of": out_of, "due": due,
                              "counts": COUNTS.get(counts)})
    return {**course, "categories": [{**k, "items": i} for k, i in zip(course["categories"], items)]}


def create_app(db_path, hosts: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="Exam Targets", docs_url="/api/docs", redoc_url=None)
    store = Store(db_path)
    page = Jinja2Templates(directory=HERE / "templates")
    page.env.filters["percent"] = percent
    page.env.filters["need"] = need_text
    page.env.filters["num"] = lambda v: f"{v:.10g}" if isinstance(v, (int, float)) else v or ""
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    # Only answer to this machine's own names, so a web page elsewhere can't
    # point its domain at 127.0.0.1 and read the grades.
    allowed = {"127.0.0.1", "localhost", "[::1]", *(hosts or [])}
    if allowed & {"0.0.0.0", "::"}:
        allowed = {"*"}
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(allowed))

    @app.middleware("http")
    async def same_site(request: Request, call_next):
        """Another site's form can't post here."""
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return Response("Cross-site request refused", status_code=403)
        return await call_next(request)

    def find(course_id: int) -> Course:
        course = store.get(course_id)
        if course is None:
            raise HTTPException(404, "No such course")
        return course

    def go(url: str) -> RedirectResponse:
        return RedirectResponse(url, status_code=303)

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        rows = store.all()
        return page.TemplateResponse(request, "home.html", {
            "courses": [{"id": i, "sample": s, **engine.report(k)} for i, k, s in rows],
            "gpa": engine.gpa([k for _, k, _ in rows])})

    def plan_page(request, d: dict, course_id: int | None, error: str | None = None):
        text = d.get("scale_text")
        if text is None:
            rows = d.get("scale") or [{"letter": a, "min": b} for a, b in DEFAULT_SCALE]
            text = ", ".join(f"{r['letter']} {r['min']:g}" for r in rows)
        return page.TemplateResponse(request, "plan.html", {"c": d, "scale": text, "id": course_id, "error": error},
                                     status_code=400 if error else 200)

    @app.get("/new", response_class=HTMLResponse)
    def new(request: Request):
        return plan_page(request, {"mode": "weighted", "categories": []}, None)

    async def save_plan(request: Request, course_id: int | None):
        old = find(course_id).as_dict() if course_id else None
        form, d = await request.form(), old or {}
        try:
            d = _plan_from_form(form, old)
            course = Course.from_dict({**d, "scale": parse_scale(d["scale_text"])})
        except ValueError as e:
            return plan_page(request, d, course_id, str(e))
        if course_id:
            store.save(course_id, course)
        else:
            course_id = store.add(course)
        return go(f"/courses/{course_id}")

    @app.post("/new")
    async def create(request: Request):
        return await save_plan(request, None)

    @app.post("/import")
    async def import_course(request: Request):
        upload = (await request.form()).get("file")
        try:
            if not hasattr(upload, "read"):
                raise ValueError("Choose a course file first")
            raw = await upload.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError("That file is too big to be a course")
            course = Course.from_dict(json.loads(raw))
        except (ValueError, RecursionError) as e:       # JSONDecodeError is a ValueError
            return plan_page(request, {"mode": "weighted", "categories": []}, None, f"Import failed: {e}")
        return go(f"/courses/{store.add(course)}")

    @app.post("/samples/{action}")
    def sample_courses(action: str):
        if action == "remove":
            store.remove_samples()
        elif action == "add":
            store.remove_samples()
            store.add_samples()
        else:
            raise HTTPException(404)
        return go("/")

    def course_page(request, course_id: int, course: Course, draft: dict | None = None, error: str | None = None):
        return page.TemplateResponse(request, "course.html", {
            "id": course_id, "r": engine.report(course), "draft": draft, "error": error},
            status_code=400 if error else 200)

    @app.get("/courses/{course_id}", response_class=HTMLResponse)
    def show(request: Request, course_id: int):
        return course_page(request, course_id, find(course_id))

    @app.post("/courses/{course_id}/scores")
    async def save_scores(request: Request, course_id: int):
        old, d = find(course_id), None
        try:
            d = _scores_from_form(await request.form(), old.as_dict())
            store.save(course_id, Course.from_dict(d))
        except ValueError as e:
            return course_page(request, course_id, old, d, str(e))
        return go(f"/courses/{course_id}")

    @app.get("/courses/{course_id}/plan", response_class=HTMLResponse)
    def edit_plan(request: Request, course_id: int):
        return plan_page(request, find(course_id).as_dict(), course_id)

    @app.post("/courses/{course_id}/plan")
    async def update_plan(request: Request, course_id: int):
        return await save_plan(request, course_id)

    @app.post("/courses/{course_id}/delete")
    def delete(course_id: int):
        store.delete(course_id)
        return go("/")

    @app.get("/courses/{course_id}/export")
    def export(course_id: int):
        return JSONResponse(find(course_id).as_dict(),
                            headers={"Content-Disposition": f'attachment; filename="course-{course_id}.json"'})

    @app.get("/api/courses")
    def api_courses():
        return [{"id": i, "sample": s, **engine.report(k)} for i, k, s in store.all()]

    @app.get("/api/courses/{course_id}")
    def api_course(course_id: int):
        return engine.report(find(course_id))

    @app.post("/api/courses/{course_id}/what-if")
    def api_what_if(course_id: int, chosen: dict[str, float]):
        """{"<slot key>": percent, ...}; work left out goes at your pace."""
        course = find(course_id)
        if any(not 0 <= v <= 150 for v in chosen.values()):
            raise HTTPException(422, "Scores must be between 0 and 150 percent")
        try:
            pct = engine.what_if(course, chosen)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return {"percent": pct, "shown": percent(pct), "letter": engine.letter(course, pct)}

    return app
