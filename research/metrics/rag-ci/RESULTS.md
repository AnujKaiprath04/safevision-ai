# Retrieval evaluation: confidence intervals

34 questions; per-question ranks from GitHub Actions run 47675375649, job rag-smoke (https://github.com/AnujKaiprath04/safevision-ai/actions/runs/47675375649/job/146163921504), 2026-12-06. 95% CI: percentile bootstrap over questions (2,000 resamples). Incident P@5 uses the incident questions only.

| Mode | Hit@1 | Hit@5 | MRR@10 | Incident P@5 |
| --- | --- | --- | --- | --- |
| BM25 only | 0.588 [0.41, 0.74] | 0.882 [0.76, 0.97] | 0.718 [0.59, 0.84] | 0.650 [0.43, 0.85] |
| Dense vectors | 0.647 [0.47, 0.79] | 0.735 [0.59, 0.88] | 0.681 [0.53, 0.82] | 0.850 [0.65, 1.00] |
| Hybrid (BM25 + dense, RRF) | 0.706 [0.53, 0.85] | 0.853 [0.74, 0.97] | 0.783 [0.65, 0.90] | 0.850 [0.65, 0.97] |
| Hybrid + reranker (default) | 0.824 [0.68, 0.94] | 0.882 [0.76, 0.97] | 0.848 [0.72, 0.95] | 0.875 [0.68, 1.00] |

## Paired comparisons of MRR@10 (same questions)

| Comparison | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Hybrid + reranker (default) − Hybrid (BM25 + dense, RRF) | +0.065 | [-0.030, +0.169] | 0.198 |
| Hybrid (BM25 + dense, RRF) − BM25 only | +0.065 | [-0.046, +0.170] | 0.267 |
| Hybrid (BM25 + dense, RRF) − Dense vectors | +0.101 | [-0.045, +0.257] | 0.181 |
| Hybrid + reranker (default) − BM25 only | +0.130 | [+0.024, +0.243] | 0.024 |

With 34 questions an interval this wide is expected; treat differences whose interval crosses 0 as not shown by this test set.
