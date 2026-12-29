# Course file format

JSON, the same for import, export, `exam-targets report` and `Course.from_dict`. `exam-targets sample 1` prints a full example.

**Course**

| Field | Meaning |
|---|---|
| `name` | Required |
| `mode` | `"weighted"` (default) or `"points"` |
| `credits`, `pass_fail` | For the GPA. Pass/fail courses stay out of it |
| `round_to` | `null` no rounding, `0` whole percent, `1` tenth. Halves go up, before comparing with the cutoffs |
| `scale` | `[{"letter": "A", "min": 90}, ...]`. An `F` from 0 is added if nothing starts at 0 |
| `categories` | List, see below |

**Category**

| Field | Meaning |
|---|---|
| `name` | Required, unique in the course |
| `kind` | `"work"` (default), `"exam"` or `"extra"` for extra credit |
| `weight` | Percent of the grade, required in weighted courses. Weights that don't add up to 100 are scaled |
| `points` | Points courses: what the category adds up to. Extra credit: the most it can add |
| `count` | How many items the term will have. Unlisted ones are assumed still to come |
| `drop_lowest` | How many of the lowest percentages are dropped |
| `equal` | `true`: average the percentages. `false` (default): add up the points |
| `assume` | Percent to expect on work to come, instead of your average |
| `items` | List, see below |

**Item**

| Field | Meaning |
|---|---|
| `name` | Required |
| `score` | Points earned. Missing or `null`: still to come. A missed item is `0` |
| `out_of` | Default 100 |
| `due` | `"2030-05-14"`. Only decides which exam is next and the order shown |
| `counts` | `true`, `false`, or `null` to decide by name (surveys, practice papers and totals among the exams don't count) |
