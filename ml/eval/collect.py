"""Gather every results table into research/RESULTS.md (the page to open for the paper and the viva).

    python ml/eval/collect.py

Reads research/metrics/comparison.md (detector training runs) and each research/metrics/<name>/RESULTS.md
written by the evaluation scripts, in a fixed order, and notes which are missing.
"""

from __future__ import annotations

import re

from common import METRICS, ROOT

SECTIONS = [
    ("Detector", METRICS / "comparison.md", "ml/training/evaluate.py + compare.py (GitHub Actions training runs)"),
    ("Live pipeline speed", METRICS / "benchmark" / "RESULTS.md", "python ml/eval/benchmark.py"),
    (
        "Detector speed on one machine",
        METRICS / "benchmark-same-runner" / "RESULTS.md",
        "push a bench/<name> branch (.github/workflows/bench.yml)",
    ),
    ("Temporal rule ablation", METRICS / "rule-ablation" / "RESULTS.md", "python ml/eval/rule_ablation.py --dataset <dir>"),
    (
        "Temporal rule on real footage",
        METRICS / "real-footage" / "RESULTS.md",
        "python ml/eval/real_footage.py --videos <dir> --labels <csv> (see docs/real-footage-test.md)",
    ),
    ("Explainability (EigenCAM)", METRICS / "xai" / "RESULTS.md", "python ml/eval/xai_eval.py --dataset <dir>"),
    ("Retrieval (Safety Copilot)", METRICS / "rag" / "RESULTS.md", "cd backend && python -m app.rag.eval"),
    ("Retrieval uncertainty", METRICS / "rag-ci" / "RESULTS.md", "python ml/eval/rag_ci.py"),
    (
        "Forklift near miss",
        METRICS / "near-miss" / "RESULTS.md",
        "python ml/eval/near_miss_eval.py --dataset <dir> --reuse-cache",
    ),
    ("Shift handover number check", METRICS / "handover" / "RESULTS.md", "cd backend && python -m app.scripts.eval_handover"),
    (
        "Learning from false positives",
        METRICS / "feedback-loop" / "RESULTS.md",
        "python ml/eval/feedback_loop.py --dataset <dir> --stage all",
    ),
]
# Where the committed numbers came from, when not from the build machine.
NOTES = {
    "Retrieval (Safety Copilot)": "These numbers: GitHub Actions run 47679987227 (job rag-smoke) with the real models.",
    "Detector speed on one machine": "These numbers: GitHub Actions run 47679068795 (Benchmark), one runner for every "
    "model, weights from Train run 47619971735. Use this table, not the Detector table, to compare latency.",
}


def demote(md: str) -> str:
    """Push headings down two levels so each file nests under its section."""
    out = []
    for line in md.splitlines():
        if line.startswith("#"):
            line = "##" + line
        out.append(line)
    return "\n".join(out)


def main() -> None:
    parts = [
        "# SafeVision AI: results",
        "",
        "Every table below is written by a script in this repository; the command to re-run it is under each heading. "
        "Raw numbers (and per-question / per-class detail) are in the results.json next to each table.",
        "",
    ]
    for title, path, cmd in SECTIONS:
        parts += [f"## {title}", "", f"Re-run: `{cmd}`", ""]
        if title in NOTES:
            parts += [NOTES[title], ""]
        if path.exists():
            body = path.read_text()
            body = re.sub(r"<!--.*?-->\s*", "", body, flags=re.S)  # provenance comments stay in the source files
            parts += [demote(body).strip(), ""]
        else:
            parts += ["_Not generated yet._", ""]
    out = ROOT / "research" / "RESULTS.md"
    out.write_text("\n".join(parts).rstrip() + "\n")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
