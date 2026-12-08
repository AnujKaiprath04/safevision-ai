# SafeVision AI user study kit

A small usability study you can run in one afternoon with 8–15 people (safety officers, site supervisors, or
civil/safety students as stand-ins; say which in the paper). It gives two numbers the paper can report:
a **System Usability Scale (SUS)** score with a 95 % confidence interval, and **task success / time** for the
five core tasks.

| File | What it is |
| --- | --- |
| [protocol.md](protocol.md) | Session script: setup, consent, the 5 tasks, what to record, debrief |
| [consent-form.md](consent-form.md) | One-page consent form (print, sign, keep on paper) |
| [sus-form.md](sus-form.md) | The 10 standard SUS statements plus 3 open questions |
| [results-template.csv](results-template.csv) | One row per participant; fill it from the paper forms |
| `ml/eval/sus_score.py` | Scores the CSV: SUS mean, bootstrap CI, adjective band, task success and times |

```bash
python ml/eval/sus_score.py docs/user-study/results-template.csv          # demo rows, shows the output format
python ml/eval/sus_score.py path/to/your-results.csv --out research/metrics/user-study
```

**Before you start:** ask your department whether a short anonymous usability study needs ethics approval.
Many universities treat it as exempt, but the paper should say either "approved by …" or "exempt under …".
Keep names off the results sheet (use P01, P02 …) and keep the signed consent forms separately.

**How to report it** (IEEE style): "Twelve participants (4 safety officers, 8 final-year civil engineering
students) completed five tasks. Mean SUS was 78.1 (95 % CI 72.4–83.5), *good* on the Bangor adjective scale;
task success was 57/60 (95 %)." Replace with your numbers; the script prints a sentence like this.
