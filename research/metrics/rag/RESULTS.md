# Retrieval evaluation (Safety Copilot)

<!-- Source: GitHub Actions run 47679987227, job rag-smoke, real models. The sandbox cannot reach Hugging Face. -->

Corpus: 7 SOP passages + 197 incident summaries (one generated demo week). 82 hand-written questions: 64 about the SOP (54 paraphrased, 10 exact terms), 18 about incidents; 48 of them held out (written after the retriever was frozen). Models: BAAI/bge-small-en-v1.5 embeddings, Xenova/ms-marco-MiniLM-L-12-v2 reranker.

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 | SOP paraphrase MRR | SOP exact-term MRR | Incident P@5 | MRR v1 | MRR held-out | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 only | 0.573 | 0.744 | 0.805 | 0.678 | 0.678 | 0.917 | 0.589 | 0.718 | 0.649 | 0.5 |
| Dense vectors | 0.598 | 0.720 | 0.720 | 0.657 | 0.680 | 0.233 | 0.767 | 0.755 | 0.588 | 10.0 |
| Hybrid (BM25 + dense, RRF) | 0.659 | 0.780 | 0.805 | 0.730 | 0.675 | 0.811 | 0.744 | 0.778 | 0.696 | 10.4 |
| Hybrid + reranker (default) | 0.805 | 0.878 | 0.890 | 0.839 | 0.812 | 1.000 | 0.767 | 0.848 | 0.833 | 978.8 |

Hit@k: share of questions with a relevant passage in the top k. MRR@10: mean of 1 / rank of the first relevant passage. Incident P@5: share of the top 5 that are relevant incidents. Latency is retrieval only (no LLM), on the machine named in results.json.
