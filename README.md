# Exam Targets

**What do I need on the final?** Enter how a course is graded and your scores so far. Exam Targets shows where the
grade is heading and the lowest score on the remaining exams that still gets you each letter.

It handles weighted and points-based courses, dropped scores, extra credit and cutoff rounding. It is a small web app
that runs on your own computer, and the calculations are a plain Python module you can import.

![A course page with its current grade, the grade it is heading for, and what each letter needs](docs/screenshot.png)

The courses in the screenshot are made up. They come with the app so there is something to look at on the first start.

## Install

See the [step-by-step setup guide](docs/SETUP.md) for installation and configuration.

No programming needed. Works on Windows, Mac and Linux.

1. **Install Python** 3.10 or newer from [python.org/downloads](https://www.python.org/downloads/). On Windows, tick
   **Add python.exe to PATH** on the installer's first screen. On Ubuntu or Debian, run
   `sudo apt install python3 python3-venv` instead.
2. **Download this project:** [get the ZIP](https://github.com/jackofirn/exam-targets/archive/refs/heads/main.zip), or press the green **Code** button at the top of this page, then **Download ZIP**.
3. **Extract the ZIP.** On Windows, right-click it and choose **Extract All**; starting it from inside the ZIP doesn't work.
4. **Start it** from the extracted folder:

   | | |
   |---|---|
   | Windows | double-click `start.bat` |
   | Mac | double-click `start.command` |
   | Linux | open a terminal in the folder and run `./start.command` |

The first start sets everything up inside the project folder, which can take a minute and needs the internet. Then your
browser opens by itself. Keep the black window open while you use the page.

<details>
<summary><b>It doesn't start?</b></summary>

- **Windows shows a security warning.** Check where the download came from and review the startup scripts before running them. If you are unsure, cancel.
- **"Python is not installed yet"** on Windows, though it is: run Python's installer again, choose **Modify**, and turn on
  **Add Python to environment variables**.
- **macOS blocks the launcher.** Check the source of the download and review the scripts. If you trust the code, open Terminal in the extracted folder and run `python3 start.py`.
- **"Permission denied"** on Mac or Linux: run `python3 start.py` in the folder instead.
- **No page opens:** the black window shows the address, like `http://127.0.0.1:8000/`. Type it into your browser.
- **The setup stopped halfway:** check your internet connection and start it again. For a fresh install, rename the project’s hidden `.venv` folder to `.venv-backup` and restart.

</details>

### First steps

1. The page opens with sample courses. Open one to see what each letter grade still needs.
2. Press **Add a course** and copy the grading table from your syllabus, then type the scores you have.
3. Press **Remove samples** when you don't need them any more.

### Stop, update, remove

- **Stop:** close the black window. **Start again:** the same way as the first time.
- **Your data:** in the folder `.exam-targets` in your home folder, so replacing the project folder doesn't touch it.
- **Update:** download the ZIP again and use the new folder instead of the old one.
- **Remove:** delete the project folder and `.exam-targets` in your home folder.

## With a terminal

The same without the start file, for people who are used to it. Open a terminal in the project folder.

You need [Python](https://www.python.org/downloads/) 3.10 or newer. In a terminal:

```bash
python3 -m venv .venv            # Windows: py -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install .
exam-targets
```

Open <http://127.0.0.1:8000>.

## What it shows

- **Now** and **heading for**: the grade on what is scored, and the final grade if the rest goes the way it has.
- **What each letter needs**: the same score on every exam left, on the next exam alone, or on everything left.
- **Secured** and **no longer possible**: letters you keep even with zeros from here, and letters that full marks on
  everything left can't reach.
- **What if**: a slider for each piece of work to come.
- **Skips**: how many dropped scores your zeros have used, and how many are left.
- **Worth**: how many percent of the final grade each item is.
- **GPA** across your courses, now and heading for, on the common US 4.0 scale.

## Use it from Python or the command line

```python
from exam_targets import Course, targets

course = Course.from_dict({
    "name": "Example",
    "scale": [{"letter": "A", "min": 90}, {"letter": "B", "min": 80}],
    "categories": [
        {"name": "Homework", "weight": 40, "items": [{"name": "HW 1", "score": 19, "out_of": 20}]},
        {"name": "Final", "kind": "exam", "weight": 60},
    ],
})
for row in targets(course)["rows"]:
    print(row["letter"], row["status"], row["need"])
# A reachable 86.7
# B reachable 70.0
```

```bash
exam-targets sample 1 > course.json    # a made-up course to edit (samples 1 to 3)
exam-targets report course.json        # add --json for everything
```

The course format is in [docs/FORMAT.md](docs/FORMAT.md). While the app runs, its JSON API is described at `/api/docs`
(that page loads its viewer from a public CDN; the app itself loads nothing from the internet).

## Settings

| Option | Environment variable | Default | What it does |
|---|---|---|---|
| `--port` | `EXAM_TARGETS_PORT` | `8000` | Port of the web app |
| `--host` | `EXAM_TARGETS_HOST` | `127.0.0.1` | Address to listen on |
| `--db` | `EXAM_TARGETS_DB` | `.exam-targets/courses.db` in your home folder | Where courses are kept |

There is no login. Keep the default host unless you trust everyone on your network.

## How it works

1. Each category is scored from its items, lowest percentages dropped first. At least one score always counts.
2. Categories are combined by weight, or by adding up points. Extra credit goes on top.
3. Work still to come gets an expected score: your average in that category, or your other exams for an exam category
   with no scores, or the course so far. You can set your own number instead.
4. For a target, the remaining exams are set to 0%, 1%, ... 100%, and the whole course is worked out each time with
   its drops. The answer is refined to a tenth of a percent and rounded up, so scoring it is always enough.

Example, from sample 1: homework is at 90 (20%), labs at 92.5 (20%), one midterm of two is 82 (30% together), and the
final is 30%. Scoring *x* on both remaining exams gives 18 + 18.5 + 0.30 (82 + *x*)/2 + 0.30*x* = 48.8 + 0.45*x*.
An A at 90 needs *x* = 91.6.

A survey, practice paper or "total" row listed among the exams is left out by its name, and the page says so. The
**Counts** setting on each item overrides that.

The code: `engine.py` is the arithmetic, `model.py` reads and checks a course, `store.py` is the SQLite file, `web.py`
the pages, all in `src/exam_targets/`.

## Limits

- It is an estimate. Your syllabus and instructor decide the grade.
- "Heading for" is your average carried forward, not a statistical prediction.
- It does not know curves, "the final replaces your lowest midterm", minimum exam scores, or attendance penalties.
- Dropping takes the lowest percentages. If items have different sizes, a course's own software may choose differently.
- Extra credit counts once it has a score. In a weighted course each extra point adds one percentage point.
- Scores are typed in by hand. It does not connect to any school system.

## Tests

```bash
python -m pip install -e ".[test]"
python -m pytest
```

The expected numbers in `tests/test_engine.py` are worked out by hand in the comments beside them.

## License

[MIT](LICENSE)
