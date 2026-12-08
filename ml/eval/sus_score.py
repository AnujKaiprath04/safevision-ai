"""Score the user study: System Usability Scale (SUS), trust item, and task success / time.

    python ml/eval/sus_score.py docs/user-study/results-template.csv
    python ml/eval/sus_score.py results.csv --out research/metrics/user-study

SUS (Brooke, 1996): odd items score (answer - 1), even items (5 - answer); the sum times 2.5 gives 0-100.
Adjective bands follow Bangor, Kortum and Miller (2009): 51.6 ok, 71.4 good, 85.5 excellent; 68 is the
often-quoted average across published studies (Sauro). The interval is a percentile bootstrap over participants.
Task success is 1 (unassisted), 0.5 (assisted) or 0 (failed); times are reported for successful attempts only.
Rows whose notes contain "DEMO ROW" are scored but flagged, so the template's sample rows are never mistaken
for data.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats import bootstrap_ci  # noqa: E402

TASKS = ["t1", "t2", "t3", "t4", "t5"]
BANDS = [(85.5, "excellent"), (71.4, "good"), (51.6, "ok"), (25.0, "poor"), (0.0, "worst imaginable")]


def sus(answers: list[int]) -> float:
    """SUS score 0-100 from ten 1-5 answers in questionnaire order."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError(f"SUS needs ten answers from 1 to 5, got {answers}")
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def band(score: float) -> str:
    return next(name for cut, name in BANDS if score >= cut)


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def read(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            try:
                r["sus"] = sus([int(r[f"sus{k}"]) for k in range(1, 11)])
            except (KeyError, ValueError) as e:
                raise SystemExit(f"{path}:{i} ({r.get('participant', '?')}): {e}") from None
            r["trust"] = int(r["trust"]) if r.get("trust", "").strip() else None
            r["demo"] = "DEMO ROW" in (r.get("notes") or "")
            rows.append(r)
    return rows


def score(rows: list[dict]) -> dict:
    s = [r["sus"] for r in rows]
    lo, hi = bootstrap_ci(s, mean)
    out = {
        "participants": len(rows),
        "demo_rows": sum(r["demo"] for r in rows),
        "roles": {k: sum(r["role"] == k for r in rows) for k in sorted({r["role"] for r in rows})},
        "sus_mean": round(mean(s), 1),
        "sus_ci95": [round(lo, 1), round(hi, 1)],
        "sus_sd": round(statistics.stdev(s), 1) if len(s) > 1 else None,
        "sus_band": band(mean(s)),
        "sus_by_role": {
            role: round(mean([r["sus"] for r in rows if r["role"] == role]), 1) for role in sorted({r["role"] for r in rows})
        },
        "per_participant": {r["participant"]: r["sus"] for r in rows},
    }
    trust = [r["trust"] for r in rows if r["trust"] is not None]
    out["trust_mean"] = round(mean(trust), 2) if trust else None
    tasks = {}
    for t in TASKS:
        succ = [float(r[f"{t}_success"]) for r in rows if r.get(f"{t}_success", "").strip()]
        times = [
            float(r[f"{t}_time_s"])
            for r in rows
            if r.get(f"{t}_success", "").strip() and float(r[f"{t}_success"]) > 0 and r.get(f"{t}_time_s", "").strip()
        ]
        tasks[t] = {
            "attempts": len(succ),
            "success": round(mean(succ), 3) if succ else None,
            "unassisted": sum(v == 1 for v in succ),
            "median_time_s": round(statistics.median(times), 1) if times else None,
        }
    out["tasks"] = tasks
    done = sum(v["unassisted"] for v in tasks.values())
    attempts = sum(v["attempts"] for v in tasks.values())
    out["overall_unassisted"] = [done, attempts]
    return out


def report(res: dict) -> str:
    lines = ["# User study results", ""]
    if res["demo_rows"]:
        lines += [f"**{res['demo_rows']} of {res['participants']} rows are the template's DEMO ROWS, not real data.**", ""]
    roles = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in res["roles"].items())
    lines += [
        f"Participants: {res['participants']} ({roles}).",
        "",
        f"SUS mean {res['sus_mean']} (95 % CI {res['sus_ci95'][0]}–{res['sus_ci95'][1]}, SD {res['sus_sd']}), "
        f"*{res['sus_band']}* on the Bangor adjective scale (68 is the published average).",
        "",
        "| Task | Attempts | Success (assisted = 0.5) | Unassisted | Median time (s) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for t, v in res["tasks"].items():
        lines.append(f"| {t.upper()} | {v['attempts']} | {v['success']} | {v['unassisted']} | {v['median_time_s']} |")
    done, att = res["overall_unassisted"]
    lines += [
        "",
        f"Unassisted task completions: {done}/{att} ({100 * done / att:.0f} %)." if att else "",
        f"Trust in alert explanations (1–5): {res['trust_mean']}." if res["trust_mean"] is not None else "",
        "",
        "Paper sentence: "
        f'"{res["participants"]} participants ({roles}) completed five tasks. Mean SUS was {res["sus_mean"]} '
        f"(95 % CI {res['sus_ci95'][0]}–{res['sus_ci95'][1]}), {res['sus_band']} on the Bangor adjective scale; "
        f'{done} of {att} task attempts were completed without help."',
    ]
    return "\n".join(x for x in lines if x is not None) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--out", type=Path, help="write results.json and RESULTS.md here")
    args = ap.parse_args()
    res = score(read(args.csv))
    text = report(res)
    print(text)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results.json").write_text(json.dumps(res, indent=2) + "\n")
        (args.out / "RESULTS.md").write_text(text)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
