"""Confidence intervals and paired tests for the retrieval evaluation (34 questions is a small sample).

    python ml/eval/rag_ci.py          # reads research/metrics/rag/results.json, writes research/metrics/rag-ci/

The per-question ranks come from backend/app/rag/eval.py (run with the real models in CI, job rag-smoke).
Every retrieval mode answered the same questions, so modes are compared with a paired bootstrap over questions.
"""

from __future__ import annotations

import json

from common import METRICS, md_table, write
from stats import bootstrap_ci, fmt_ci, fmt_p, paired_bootstrap

MODES = {
    "bm25": "BM25 only",
    "dense": "Dense vectors",
    "hybrid": "Hybrid (BM25 + dense, RRF)",
    "hybrid_rerank": "Hybrid + reranker (default)",
}
PAIRS = [("hybrid_rerank", "hybrid"), ("hybrid", "bm25"), ("hybrid", "dense"), ("hybrid_rerank", "bm25")]


def rr(q: dict) -> float:
    r = q["first_relevant_rank"]
    return 1.0 / r if r and r <= 10 else 0.0


def mrr(qs) -> float:
    return sum(rr(q) for q in qs) / len(qs)


def hit(k: int):
    return lambda qs: sum(1 for q in qs if q["first_relevant_rank"] and q["first_relevant_rank"] <= k) / len(qs)


def main() -> None:
    src = json.loads((METRICS / "rag" / "results.json").read_text())
    res = src["results"]
    n = len(res["hybrid_rerank"]["questions"])
    for m in MODES:  # paired tests need the same questions in the same order
        assert [q["q"] for q in res[m]["questions"]] == [q["q"] for q in res["hybrid_rerank"]["questions"]], m

    rows, out = [], {}
    for m, label in MODES.items():
        qs = res[m]["questions"]
        inc = [q for q in qs if q["kind"] == "incident"]
        cells = {
            "hit@1": (hit(1)(qs), bootstrap_ci(qs, hit(1))),
            "hit@5": (hit(5)(qs), bootstrap_ci(qs, hit(5))),
            "mrr@10": (mrr(qs), bootstrap_ci(qs, mrr)),
            "incident_p@5": (
                sum(q["p_at_5"] for q in inc) / len(inc),
                bootstrap_ci(inc, lambda x: sum(q["p_at_5"] for q in x) / len(x)),
            ),
        }
        out[m] = {k: {"value": round(v, 3), "ci95": [round(c, 3) for c in ci]} for k, (v, ci) in cells.items()}
        rows.append([label, *[fmt_ci(v, ci) for v, ci in cells.values()]])

    tests, test_rows = [], []
    for a, b in PAIRS:
        d, lo, hi, p = paired_bootstrap(res[a]["questions"], res[b]["questions"], mrr)
        tests.append(
            {"a": a, "b": b, "metric": "mrr@10", "difference": round(d, 3), "ci95": [round(lo, 3), round(hi, 3)], "p": p}
        )
        test_rows.append([f"{MODES[a]} − {MODES[b]}", f"{d:+.3f}", f"[{lo:+.3f}, {hi:+.3f}]", fmt_p(p)])

    table = "\n\n".join(
        [
            "# Retrieval evaluation: confidence intervals",
            f"{n} questions; per-question ranks from {src.get('source', 'research/metrics/rag/results.json')}. "
            "95% CI: percentile bootstrap over questions (2,000 resamples). Incident P@5 uses the incident questions only.",
            md_table(["Mode", "Hit@1", "Hit@5", "MRR@10", "Incident P@5"], rows),
            "## Paired comparisons of MRR@10 (same questions)",
            md_table(["Comparison", "Difference", "95% CI", "p (two-sided)"], test_rows),
            f"With {n} questions an interval this wide is expected; treat differences whose interval crosses 0 as "
            "not shown by this test set.",
        ]
    )
    write("rag-ci", {"source": src.get("source"), "questions": n, "modes": out, "paired_mrr": tests}, table)


if __name__ == "__main__":
    main()
