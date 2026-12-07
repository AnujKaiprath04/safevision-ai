# Retrieval evaluation: confidence intervals

82 questions; per-question ranks from GitHub Actions run 47679987227, job rag-smoke (https://github.com/AnujKaiprath04/safevision-ai/actions/runs/47679987227/job/146178552292), 2026-12-06. 95% CI: percentile bootstrap over questions (2,000 resamples). Incident P@5 uses the incident questions only.

| Mode | Hit@1 | Hit@5 | MRR@10 | Incident P@5 |
| --- | --- | --- | --- | --- |
| BM25 only | 0.573 [0.46, 0.68] | 0.805 [0.71, 0.89] | 0.678 [0.58, 0.76] | 0.589 [0.42, 0.74] |
| Dense vectors | 0.598 [0.49, 0.70] | 0.720 [0.62, 0.82] | 0.657 [0.56, 0.75] | 0.767 [0.60, 0.91] |
| Hybrid (BM25 + dense, RRF) | 0.659 [0.55, 0.76] | 0.805 [0.72, 0.88] | 0.730 [0.64, 0.81] | 0.744 [0.59, 0.88] |
| Hybrid + reranker (default) | 0.805 [0.71, 0.89] | 0.890 [0.82, 0.95] | 0.839 [0.76, 0.91] | 0.767 [0.60, 0.92] |

## Paired comparisons of MRR@10 (same questions)

| Comparison | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Hybrid + reranker (default) − Hybrid (BM25 + dense, RRF) | +0.109 | [+0.044, +0.181] | 0.001 |
| Hybrid (BM25 + dense, RRF) − BM25 only | +0.053 | [-0.014, +0.122] | 0.139 |
| Hybrid (BM25 + dense, RRF) − Dense vectors | +0.073 | [-0.010, +0.159] | 0.082 |
| Hybrid + reranker (default) − BM25 only | +0.161 | [+0.090, +0.238] | < 0.0005 |

With 82 questions an interval this wide is expected; treat differences whose interval crosses 0 as not shown by this test set.
