# Setup, step by step

> **The easy way is the start file:** see [Install](../README.md#install) in the README. This page covers
> manual installation in a terminal and troubleshooting. If you used the start file, skip the parts that install it.

1. **Install Python 3.10 or newer** from <https://www.python.org/downloads/>. On Windows, tick "Add python.exe to PATH"
   in the installer. On Debian or Ubuntu: `sudo apt install python3 python3-venv`.
2. Choose **Code → Download ZIP** on GitHub and extract the archive.
3. **Open a terminal in the folder.** Windows: open the folder in Explorer, type `powershell` in the address bar, press
   Enter. macOS and Linux: `cd` to the folder.
4. **Make a private environment and install.**

   macOS and Linux:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install .
   ```

   Windows (PowerShell):

   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   python -m pip install .
   ```

5. **Start it** with `exam-targets` and open <http://127.0.0.1:8000>. Ctrl+C in the terminal stops it. Next time, only
   the `activate` line and `exam-targets` are needed.

## Add your first course

1. Press **Remove samples** when you have seen enough, then **Add a course**.
2. From the syllabus, enter the letter cutoffs (`A 93, A- 90, B 80`) and one row per category. Set the kind to
   **Exams** for midterms and finals; only those get exam targets.
3. In **Items**, enter how many there will be in the whole term, and in **Drop lowest** how many are dropped.
4. Save, then enter your scores. List an exam that hasn't happened with an empty score, and a date if you know it.

## Backup and moving

**Export** on a course page downloads it as a file, and **Add a course** can import that file. Or stop the app and copy
`.exam-targets/courses.db` from your home folder.

## Troubleshooting

- **`exam-targets` is not found**: the environment isn't active. Repeat the `activate` line, or use
  `python -m exam_targets`.
- **PowerShell won't run `activate`**: run `Set-ExecutionPolicy -Scope Process RemoteSigned` in that window first.
- **"Address already in use"**: another program has the port. Try `exam-targets --port 8010`.
- **"Invalid host header"**: open the page with the address the app printed.
- **An exam is not counted**: words such as "practice", "review" or "survey" in its name leave it out. Set **Counts** to
  Yes on that row.
- **No targets, only "nothing to judge it by"**: no work is scored yet. Enter a score, or an **Expect %** in the plan.
