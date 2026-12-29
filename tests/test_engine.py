"""Every expected number here is worked by hand in the comment beside it."""
import pytest

from exam_targets import Course, drops, gpa, heading, letter, report, standing, targets, what_if
from exam_targets.model import parse_scale
from exam_targets.store import samples

ABC = [{"letter": "A", "min": 90}, {"letter": "B", "min": 80}, {"letter": "C", "min": 70}, {"letter": "F", "min": 0}]


def course(*categories, **more) -> Course:
    return Course.from_dict({"name": "Test", "scale": ABC, "categories": list(categories), **more})


def cat(name, weight=None, items=(), **more) -> dict:
    """items: (name, score, out of) or (score, out of)."""
    rows = [dict(zip(("name", "score", "out_of"), i if len(i) == 3 else (f"{name} {n}", *i)))
            for n, i in enumerate(items, 1)]
    return {"name": name, "weight": weight, "items": rows, **more}


def rows(k, scope="exams") -> dict:
    return {r["letter"]: (r["status"], r["need"]) for r in targets(k, scope)["rows"]}


def near(x):
    return pytest.approx(x, abs=1e-9)


# ---- the three samples, start to finish ---------------------------------------------

def test_weighted_sample():
    k = Course.from_dict(samples()[0])
    # homework 36/40 = 90, labs 37/40 = 92.5, midterm 82; the final has no score, so 70% of the weight is in
    assert standing(k) == near((20 * 90 + 20 * 92.5 + 30 * 82) / 70)
    # the exams left go like the first one: 18 + 18.5 + 24.6 + 24.6
    assert heading(k) == near(85.7)
    # x on midterm 2 and the final: 18 + 18.5 + 0.30 * (82 + x) / 2 + 0.30x = 48.8 + 0.45x
    # A: 41.2 / 0.45 = 91.56, B: 31.2 / 0.45 = 69.33, C: 21.2 / 0.45 = 47.11, D: 11.2 / 0.45 = 24.89
    assert rows(k) == {"A": ("reachable", 91.6), "B": ("reachable", 69.4), "C": ("reachable", 47.2),
                       "D": ("reachable", 24.9)}
    # midterm 2 alone, the final at 82: 73.4 + 0.15x. A: 110.67, B: 44
    assert rows(k, "next") == {"A": ("out_of_reach", 110.7), "B": ("reachable", 44.0), "C": ("any_score", 0.0),
                               "D": ("any_score", 0.0)}
    r = report(k)
    # zeros from here: 20 * 36/60 + 20 * 37/60 + 30 * 41/100 + 0; all full marks: 20 * 56/60 + 20 * 57/60 + 27.3 + 30
    assert r["lowest"] == near(12 + 37 / 3 + 12.3)
    assert r["highest"] == near(56 / 3 + 19 + 27.3 + 30)


def test_points_sample():
    k = Course.from_dict(samples()[1])
    # 109/125 + 47/50 + 88/100 = 244 of 275, and 5 extra points of the course's 500 = 1%
    assert standing(k) == near(100 * 244 / 275 + 1)
    # essay 3 at 87.2% = 65.4, five discussions at 94% = 47, exam 2 at 88: (244 + 65.4 + 47 + 88 + 5) / 500
    assert heading(k) == near(89.88)
    # exam 2 is x points of 100: 361.4 + x. A 465: 103.6, A- 450: 88.6, B+ 435: 73.6, B 415: 53.6, B- 400: 38.6
    got = rows(k)
    assert got["A"] == ("out_of_reach", 103.6)
    assert [got[a] for a in ("A-", "B+", "B", "B-")] == [("reachable", x) for x in (88.6, 73.6, 53.6, 38.6)]
    assert got["C"] == ("any_score", 0.0)


def test_dropped_lowest_sample():
    k = Course.from_dict(samples()[2])
    # quizzes 70, 0, 90, 80, 100 lose the 0 and the 70: 90. Project 86, exam 92.5
    assert standing(k) == near(0.3 * 90 + 0.2 * 86 + 0.5 * 92.5)
    # 27 + 17.2 + 0.5 * (92.5 + 2x) / 3 = 59.6167 + x/3, whole percents: an A starts at 89.5, a B at 79.5
    assert rows(k)["A"] == ("reachable", 89.7)
    assert rows(k)["B"] == ("reachable", 59.7)
    assert drops(k) == [{"category": "Quizzes", "allowed": 2, "zeros": 1, "left": 1}]


# ---- edge cases -------------------------------------------------------------------------

def test_nothing_graded_yet():
    k = course(cat("Homework", 40, count=4), cat("Exams", 60, count=2, kind="exam"))
    assert standing(k) is heading(k) is None
    assert letter(k, None) is None
    assert targets(k)["reason"] == "no_pace"            # nothing says how the homework will go
    # the same score on everything is the grade itself
    assert rows(k, "all") == {"A": ("reachable", 90), "B": ("reachable", 80), "C": ("reachable", 70)}
    r = report(k)
    assert (r["lowest"], r["highest"]) == (0, near(100))
    assert [c["worth"] for c in r["coming"]] == [near(10)] * 4 + [near(30)] * 2


def test_an_expected_percent_stands_in_before_the_first_score():
    k = course(cat("Homework", 40, count=4, assume=95), cat("Final", 60, kind="exam"))
    # 38 + 0.6x: A 86.67, B 70, C 53.33
    assert rows(k) == {"A": ("reachable", 86.7), "B": ("reachable", 70), "C": ("reachable", 53.4)}


def test_no_categories_at_all():
    r = report(course())
    assert r["now"] is r["heading"] is r["lowest"] is None
    assert r["targets"]["exams"]["reason"] == "nothing_left" and r["warnings"]


def test_target_impossible_even_with_full_marks():
    k = course(cat("Homework", 50, [(50, 100)]), cat("Final", 50, kind="exam"))
    # at most 25 + 50 = 75
    assert rows(k) == {"A": ("impossible", 130), "B": ("impossible", 110), "C": ("reachable", 90)}


def test_out_of_reach_on_the_exam_but_not_impossible():
    k = course(cat("Homework", 50, [(60, 100), (None, 100)]), cat("Final", 50, kind="exam"))
    # at the homework pace of 60: 30 + 0.5x, a B needs exactly 100, an A 120; full marks everywhere give 40 + 50 = 90
    assert rows(k)["A"] == ("out_of_reach", 120)
    assert rows(k)["B"] == ("reachable", 100)


def test_target_already_secured():
    k = course(cat("Homework", 85, [(100, 100)]), cat("Final", 15, kind="exam"))
    # 85 + 0.15x: B and C hold with a zero, A needs 33.33
    assert rows(k) == {"A": ("reachable", 33.4), "B": ("secured", 0), "C": ("secured", 0)}


def test_any_score_is_not_called_secured_while_other_work_is_open():
    k = course(cat("Homework", 80, [(100, 100), (None, 100)]), cat("Final", 20, kind="exam"))
    # at pace the homework is worth 80 by itself; a zero on the open one leaves 40
    assert rows(k)["B"] == ("any_score", 0)


def test_finished_course():
    k = course(cat("Homework", 50, [(80, 100)]), cat("Final", 50, [(90, 100)], kind="exam"))
    r = report(k)
    assert r["finished"] and r["now"] == r["heading"] == r["lowest"] == r["highest"] == near(85)
    assert targets(k)["reason"] == targets(k, "all")["reason"] == "nothing_left"


def test_extra_credit_in_a_weighted_course_adds_percentage_points_up_to_its_cap():
    main = cat("Homework", 50, [(80, 100)]), cat("Final", 50, kind="exam")
    bonus = {"name": "Bonus", "kind": "extra", "items": [{"name": "a", "score": 2}, {"name": "b", "score": 3},
                                                         {"name": "not done", "out_of": 9}]}
    assert standing(course(*main, bonus)) == near(85)
    assert standing(course(*main, {**bonus, "points": 4})) == near(84)
    # 40 + 0.5x + 5: an A needs 90
    assert rows(course(*main, bonus))["A"] == ("reachable", 90)


def test_extra_credit_alone_is_not_a_grade():
    k = course(cat("Final", 100, kind="exam"), {"name": "Bonus", "kind": "extra", "items": [{"name": "a", "score": 5}]})
    assert standing(k) is None
    assert rows(k)["A"] == ("reachable", 85)


def test_a_score_above_full_marks_counts_but_is_not_expected_again():
    k = course(cat("Homework", 100, [(11, 10), (None, 10)]))
    assert standing(k) == near(110)
    assert heading(k) == near(105)          # 11 + 10 of 20


def test_a_category_with_no_items_is_left_out_now_and_expected_later():
    k = course(cat("Homework", 40, [(90, 100)]), cat("Essay", 10), cat("Final", 50, [(None, 100)], kind="exam"))
    assert standing(k) == near(90)
    # the essay goes like the course so far: 36 + 9 + 0.5x
    assert rows(k)["A"] == ("reachable", 90)
    r = report(k)
    assert [c["name"] for c in r["coming"]] == ["Essay", "Final 1"]


def test_an_empty_category_without_points_adds_nothing_to_a_points_course():
    k = course(cat("Homework", items=[(45, 50)]), cat("Mystery"), cat("Final", kind="exam", points=50), mode="points")
    assert any("Mystery" in w for w in report(k)["warnings"])
    assert rows(k)["A"] == ("reachable", 90)        # 45 + 0.5x of 100


def test_a_survey_practice_paper_or_total_is_not_an_exam():
    real = [("Midterm 1", 70, 100), ("Midterm 2", None, 100)]
    noise = [("Final exam survey", 1, 1), ("Practice midterm", 30, 100), ("Exam total points", 70, 200)]
    plain, noisy = course(cat("Exams", 100, real, kind="exam")), course(cat("Exams", 100, real + noise, kind="exam"))
    assert standing(noisy) == standing(plain) == near(70)
    assert targets(noisy) == targets(plain)
    assert "Final exam survey" in report(noisy)["warnings"][0]


def test_an_open_survey_is_not_the_next_exam():
    k = course(cat("Exams", 100, [("Exam 1", 80, 100), ("Exam 2 survey", None, 5)], kind="exam", count=2))
    assert [s["name"] for s in targets(k)["on"]] == ["Exams, no. 2"]


def test_the_counts_setting_beats_the_name():
    exams = cat("Exams", 100, [("Review exam", 90, 100), ("Exam 1", 50, 100)], kind="exam")
    assert standing(course(exams)) == near(50)
    exams["items"][0]["counts"] = True
    exams["items"][1]["counts"] = False
    assert standing(course(exams)) == near(90)


def test_the_same_words_are_ordinary_work_outside_an_exam_category():
    assert standing(course(cat("Participation", 100, [("Course survey", 1, 2)]))) == near(50)


@pytest.mark.parametrize("round_to, pct, expected", [
    (None, 89.99, "B"), (None, 90, "A"), (0, 89.5, "A"), (0, 89.49, "B"), (1, 89.95, "A"), (1, 89.94, "B")])
def test_cutoff_rounding(round_to, pct, expected):
    assert letter(course(round_to=round_to), pct) == expected


def test_float_noise_does_not_cost_a_letter():
    # 0.1 + 0.7 style sums: 30% * 90 + 70% * 90 must be an A
    k = course(*(cat(f"C{n}", w, [(90, 100)]) for n, w in enumerate((10, 20, 30, 40))))
    assert letter(k, standing(k)) == "A"


def test_a_target_always_reaches_its_letter_and_a_tenth_less_does_not():
    for d in samples():
        k = Course.from_dict(d)
        t = targets(k)
        lows = dict(k.scale)
        for row in t["rows"]:
            if row["status"] == "reachable":
                at = {s["key"]: row["need"] for s in t["on"]}
                below = {key: x - 0.1 for key, x in at.items()}
                order = list(lows)
                assert order.index(letter(k, what_if(k, at))) <= order.index(row["letter"])
                assert order.index(letter(k, what_if(k, below))) > order.index(row["letter"])


def test_needed_points_on_one_exam_round_up():
    k = course(cat("Homework", 50, [(85, 100)]), cat("Final", 50, [(None, 30)], kind="exam"))
    row = targets(k)["rows"][0]                     # 42.5 + 0.5x = 90: 95% of 30 = 28.5
    assert (row["need"], row["points"]) == (95, 28.5)


# ---- drops, sizes, worth -----------------------------------------------------------------------

def test_drops_never_take_the_last_score():
    assert standing(course(cat("Quizzes", 100, [(4, 10)], drop_lowest=2))) == near(40)
    assert standing(course(cat("Quizzes", 100, [(4, 10), (9, 10)], drop_lowest=2))) == near(90)


def test_a_future_exam_can_replace_a_dropped_one():
    k = course(cat("Exams", 100, [(60, 100), (90, 100), (None, 100)], kind="exam", drop_lowest=1))
    # the 60 goes once the third beats it: (90 + x) / 2; a B needs 70, an A 90
    assert rows(k) == {"A": ("reachable", 90), "B": ("reachable", 70), "C": ("secured", 0)}


def test_more_zeros_than_drops():
    k = course(cat("Labs", 100, [(0, 10), (0, 10), (10, 10)], drop_lowest=1))
    assert standing(k) == near(50)
    assert drops(k)[0]["left"] == -1


def test_by_points_or_each_the_same():
    items = [(10, 10), (50, 100)]
    assert standing(course(cat("H", 100, items))) == near(100 * 60 / 110)
    assert standing(course(cat("H", 100, items, equal=True))) == near(75)


def test_a_swapped_drop_cannot_fake_a_target():
    """With unequal sizes a better score can change which item is dropped and
    lower the total, so every whole percent from the target up must hold."""
    k = course(cat("Exams", 100, [("small", 6, 10), ("big", 100, 100), ("next", None, 300)], kind="exam",
                   drop_lowest=1))
    for row in targets(k)["rows"]:
        if row["status"] == "reachable":
            for x in range(int(row["need"]) + 1, 101):
                assert what_if(k, {"0.2": x}) >= row["min"] - 1e-9


def test_points_left_in_a_category_are_shared_by_the_items_to_come():
    k = course(cat("Essays", items=[(40, 50)], points=200, count=4), mode="points")
    assert [c["out_of"] for c in report(k)["coming"]] == [50, 50, 50]
    k = course(cat("Essays", items=[(40, 50)], points=200), mode="points")
    assert [c["out_of"] for c in report(k)["coming"]] == [150]


def test_what_items_are_worth():
    k = course(cat("Homework", 40, [(9, 10), (None, 30)]), cat("Final", 60, kind="exam"))
    r = report(k)
    assert [i["worth"] for i in r["categories"][0]["items"]] == [near(10), near(30)]
    assert r["coming"][-1]["worth"] == near(60)


def test_weights_that_miss_100_are_scaled_and_said():
    k = course(cat("A", 30, [(80, 100)]), cat("B", 30, [(90, 100)]))
    assert standing(k) == near(85)
    assert "60%" in report(k)["warnings"][0]
    assert targets(course(cat("A", 0), cat("B", 0)), "all")["reason"] == "no_weights"


def test_dates_decide_the_next_exam():
    exams = cat("Exams", 100, [("Late", None, 100), ("Early", None, 100), ("Undated", None, 100)], kind="exam",
                assume=80)
    exams["items"][0]["due"], exams["items"][1]["due"] = "2030-05-01", "2030-03-01"
    assert [s["name"] for s in targets(course(exams), "next")["on"]] == ["Early"]


def test_what_if():
    k = Course.from_dict(samples()[0])
    assert what_if(k, {}) == heading(k)
    assert what_if(k, {"2.3": 100, "3.0": 100}) == near(48.8 + 45)
    with pytest.raises(ValueError):
        what_if(k, {"9.9": 50})


def test_gpa():
    a = course(cat("X", 100, [(95, 100)]), credits=4)
    b = course(cat("X", 100, [(85, 100)]), credits=2)
    skipped = course(cat("X", 100, [(10, 100)]), credits=3, pass_fail=True)
    assert gpa([a, b, skipped, course(credits=3)])["now"] == {"gpa": near(22 / 6), "credits": 6}
    assert gpa([])["now"]["gpa"] is None


# ---- reading a course -------------------------------------------------------------------------------

def test_a_course_survives_a_round_trip():
    for d in samples():
        k = Course.from_dict(d)
        assert Course.from_dict(k.as_dict()) == k


def test_cutoffs_as_typed():
    k = Course.from_dict({"name": "T", "scale": parse_scale("A 93, A-: 90\nB=80.5%")})
    assert k.scale == (("A", 93), ("A-", 90), ("B", 80.5), ("F", 0))
    with pytest.raises(ValueError):
        parse_scale("A ninety")


@pytest.mark.parametrize("change, words", [
    ({"name": " "}, "name"), ({"mode": "curve"}, "mode"), ({"credits": "x"}, "number"), ({"round_to": 0.5}, "decimals"),
    ({"scale": [{"letter": "A", "min": 90}, {"letter": "B", "min": 90}]}, "cutoff"),
    ({"categories": "x"}, "list"),
    ({"categories": [{"name": "H"}]}, "weight"),
    ({"categories": [{"name": "H", "weight": -1}]}, "below"),
    ({"categories": [{"name": "H", "weight": 1}, {"name": "h", "weight": 1}]}, "same name"),
    ({"categories": [{"name": "H", "weight": 1, "count": 2, "drop_lowest": 2}]}, "drop"),
    ({"categories": [{"name": "H", "weight": 1, "items": [{"name": "a", "score": 1, "out_of": 0}]}]}, "out of 0"),
    ({"categories": [{"name": "H", "weight": 1, "items": [{"name": "a", "score": "nan"}]}]}, "finite"),
    ({"categories": [{"name": "H", "weight": 1, "items": [{"name": "a", "due": "May 1"}]}]}, "date"),
])
def test_bad_courses_say_what_is_wrong(change, words):
    with pytest.raises(ValueError, match=words):
        Course.from_dict({"name": "T", **change})
