"""Gather every results table into research/RESULTS.md (the page to open for the paper and the viva).

    python ml/eval/collect.py

Reads research/metrics/comparison.md (detector training runs) and each research/metrics/<name>/RESULTS.md
written by the evaluation scripts, in a fixed order, and notes which are missing.
"""

from __future__ import annotations

from common import METRICS, ROOT

SECTIONS = [
    ("Detector", METRICS / "comparison.md", "ml/training/evaluate.py + compare.py (GitHub Actions training runs)"),
    ("Live pipeline speed", METRICS / "benchmark" / "RESULTS.md", "python ml/eval/benchmark.py"),
    ("Temporal rule ablation", METRICS / "rule-ablation" / "RESULTS.md", "python ml/eval/rule_ablation.py --dataset <dir>"),
    ("Explainability (EigenCAM)", METRICS / "xai" / "RESULTS.md", "python ml/eval/xai_eval.py --dataset <dir>"),
    ("Retrieval (Safety Copilot)", METRICS / "rag" / "RESULTS.md", "cd backend && python -m app.rag.eval"),
]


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
        if path.exists():
            body = path.read_text()
            body = "\n".join(line for line in body.splitlines() if not line.startswith("<!--"))
            parts += [demote(body).strip(), ""]
        else:
            parts += ["_Not generated yet._", ""]
    out = ROOT / "research" / "RESULTS.md"
    out.write_text("\n".join(parts).rstrip() + "\n")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
