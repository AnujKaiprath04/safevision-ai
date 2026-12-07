<!-- Copied verbatim from GitHub Actions run 47675375649 (job rag-smoke, 2026-12-06): the real models can't be downloaded in the build sandbox. Per-question ranks are in results.json. -->
# Retrieval evaluation (Safety Copilot)

Corpus: 7 SOP passages + 197 incident summaries (one generated demo week). 34 hand-written questions: 26 about the SOP (22 paraphrased, 4 exact terms), 8 about incidents. Models: BAAI/bge-small-en-v1.5 embeddings, Xenova/ms-marco-MiniLM-L-12-v2 reranker.

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 | SOP paraphrase MRR | SOP exact-term MRR | Incident P@5 | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 only | 0.588 | 0.824 | 0.882 | 0.718 | 0.733 | 1.000 | 0.650 | 0.6 |
| Dense vectors | 0.647 | 0.735 | 0.735 | 0.681 | 0.705 | 0.083 | 0.850 | 11.3 |
| Hybrid (BM25 + dense, RRF) | 0.706 | 0.824 | 0.853 | 0.783 | 0.750 | 0.778 | 0.850 | 11.9 |
| Hybrid + reranker (default) | 0.824 | 0.882 | 0.882 | 0.848 | 0.818 | 1.000 | 0.875 | 1124.3 |

Hit@k: share of questions with a relevant passage in the top k. MRR@10: mean of 1 / rank of the first relevant passage. Incident P@5: share of the top 5 that are relevant incidents. Latency is retrieval only (no LLM), on the machine named in results.json.
