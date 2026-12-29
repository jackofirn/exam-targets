import json

import pytest
from fastapi.testclient import TestClient

from exam_targets.cli import main, percent
from exam_targets.store import Store, samples
from exam_targets.web import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "c.db"), base_url="http://127.0.0.1")


def score_form(course: dict, **changed) -> dict:
    """What the browser sends for a course's score table. changed: item name (spaces as _) -> score."""
    form = {f: [] for f in ("item_cat", "item_name", "item_score", "item_out_of", "item_due", "item_counts")}
    for c, k in enumerate(course["categories"]):
        for i in k["items"] + [{"name": "", "score": None, "out_of": None, "due": None, "counts": None}]:
            score = changed.get(i["name"].replace(" ", "_"), i["score"])
            values = (c, i["name"], score, i["out_of"], i["due"], {None: "auto", True: "yes", False: "no"}[i["counts"]])
            for f, v in zip(form, values):
                form[f].append("" if v is None else str(v))
    return form


PLAN = {"name": "New one", "mode": "weighted", "credits": "3", "pass_fail": "no", "round_to": "0", "scale": "A 90, B 80",
        "cat_from": ["", "", ""], "cat_name": ["Homework", "Final", ""], "cat_kind": ["work", "exam", "work"],
        "cat_weight": ["40", "60", ""], "cat_points": [""] * 3, "cat_count": ["5", "", ""], "cat_drop": ["1", "", ""],
        "cat_equal": ["no"] * 3, "cat_assume": [""] * 3}


def test_first_start_shows_the_samples(client):
    html = client.get("/").text
    assert all(d["name"] in html for d in samples())
    for i in (1, 2, 3):
        assert client.get(f"/courses/{i}").status_code == client.get(f"/courses/{i}/plan").status_code == 200
    assert client.get("/courses/99").status_code == 404


def test_removed_samples_stay_removed(client, tmp_path):
    client.post("/samples/remove")
    assert Store(tmp_path / "c.db").all() == []
    assert "Load samples" in client.get("/").text
    client.post("/samples/add")
    assert len(client.get("/api/courses").json()) == 3


def test_entering_a_score_moves_the_grade(client):
    course = client.get("/courses/1/export").json()
    r = client.post("/courses/1/scores", data=score_form(course, Midterm_2="92"), follow_redirects=False)
    assert r.status_code == 303
    after = client.get("/api/courses/1").json()
    assert after["categories"][2]["now"] == pytest.approx(87)
    assert [s["name"] for s in after["targets"]["exams"]["on"]] == ["Final exam"]


def test_a_bad_score_saves_nothing_and_keeps_what_was_typed(client):
    before = client.get("/courses/1/export").json()
    r = client.post("/courses/1/scores", data=score_form(before, Midterm_2="ninety"))
    assert r.status_code == 400 and "must be a number" in r.text and 'value="ninety"' in r.text
    assert client.get("/courses/1/export").json() == before


def test_a_new_course_then_a_plan_change_keeps_scores(client):
    url = client.post("/new", data=PLAN, follow_redirects=False).headers["location"]
    assert "New one" in client.get(url).text
    course = client.get(f"{url}/export").json()
    form = score_form(course)
    form["item_name"][0], form["item_score"][0], form["item_out_of"][0] = "HW 1", "9", "10"
    client.post(f"{url}/scores", data=form)
    # Homework renamed and moved below the final
    moved = {**PLAN, "cat_from": ["1", "0", ""], "cat_name": ["Final", "Problem sets", ""],
             "cat_kind": ["exam", "work", "work"], "cat_weight": ["60", "40", ""], "cat_count": ["", "5", ""],
             "cat_drop": ["", "1", ""]}
    client.post(f"{url}/plan", data=moved)
    cats = client.get(f"{url}/export").json()["categories"]
    assert [(k["name"], len(k["items"])) for k in cats] == [("Final", 0), ("Problem sets", 1)]


def test_a_bad_plan_is_shown_again(client):
    r = client.post("/new", data={**PLAN, "scale": "A ninety"})
    assert r.status_code == 400 and "A ninety" in r.text and "Homework" in r.text
    assert client.post("/new", data={**PLAN, "cat_weight": ["x", "60", ""]}).status_code == 400


def test_names_are_escaped(client):
    url = client.post("/new", data={**PLAN, "name": "<script>x</script>"}).url
    assert "<script>x" not in client.get(url).text


def test_export_then_import(client):
    raw = client.get("/courses/2/export").content
    r = client.post("/import", files={"file": ("c.json", raw)}, follow_redirects=False)
    assert client.get(r.headers["location"] + "/export").content == raw
    for bad in (b"{", b"[]", b"\xff\xfe", b"{}"):
        assert client.post("/import", files={"file": ("c.json", bad)}).status_code == 400


def test_what_if_api(client):
    r = client.post("/api/courses/1/what-if", json={"2.3": 100, "3.0": 100}).json()
    assert r["percent"] == pytest.approx(93.8) and r["letter"] == "A"
    assert client.post("/api/courses/1/what-if", json={"7.7": 5}).status_code == 422
    assert client.post("/api/courses/1/what-if", json={"2.3": 900}).status_code == 422


def test_delete(client):
    client.post("/courses/1/delete")
    assert client.get("/courses/1").status_code == 404


def test_other_sites_are_refused(client):
    assert client.post("/courses/1/delete", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/samples/add", headers={"Origin": "http://127.0.0.1"}, follow_redirects=False).status_code == 303


def test_percent_never_rounds_up():
    assert [percent(x) for x in (89.996, 90, 85.7, None)] == ["89.99%", "90%", "85.7%", "-"]


def test_cli(tmp_path, capsys):
    assert main(["sample", "1"]) == 0
    f = tmp_path / "c.json"
    f.write_text(capsys.readouterr().out, encoding="utf-8")
    assert main(["report", str(f)]) == 0
    out = capsys.readouterr().out
    assert "91.6%" in out and "would need 110.7%" in out
    assert main(["report", str(f), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["heading"] == pytest.approx(85.7)
    f.write_text("{}")
    assert main(["report", str(f)]) == 1
