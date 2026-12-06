# Phase 8: stronger results

Phase 7 produced one number per claim. This phase adds what a reviewer asks for next: how sure each number is, whether comparisons were fair, and whether the results hold on data the system was not tuned on. Everything is in [`research/RESULTS.md`](../research/RESULTS.md).

## What changed in the results

| Area | Before | Now | What it means for the paper |
| --- | --- | --- | --- |
| Detector speed | Each model timed on a different GitHub CPU: YOLOv8n looked fastest (37.5 ms) | All four weights timed on **one runner**, 3 interleaved rounds (`bench.yml`): YOLO26n 42.4 ms, YOLO11n 44.3 ms, YOLOv8n 48.0 ms per frame at 640 px | The old ranking was the hardware. Quote the same-runner table for speed. |
| Temporal rule | Point estimates | 95% CIs over clips, a paired test, and 3 noise seeds | Default rule vs single frame (conf ≥ 0.45): precision +0.074 [+0.035, +0.117], recall −0.120 [−0.167, −0.072], wrong alerts −48/h [−78, −21], all p < 0.0005. Precision of the default rule is 0.987 on all three seeds. |
| EigenCAM | Point estimates | 95% CIs over images and paired tests | Pointing game 85.5% [80.5, 90.0] vs chance 38.7%. The border fix adds +19.0 points [+13.5, +25.0]. Randomised weights fall to chance (38.0%), so the sanity check holds. |
| Copilot retrieval | 34 questions, all written while building | **82 questions**, of which **48 are held out** (written after the retriever was frozen); 95% CIs and paired tests | Hybrid + reranker MRR@10 0.839 [0.76, 0.91]; held-out 0.833 vs 0.848 on the original set, so no sign of tuning to the questions. The reranker's gain over hybrid is significant (+0.109, p = 0.001). **Hybrid fusion alone is not significantly better than BM25** (+0.053, p = 0.14): don't claim it is. |

## New tools

| File | What it does |
| --- | --- |
| `ml/eval/stats.py` | Percentile bootstrap CIs and paired bootstrap tests, used by every evaluation script |
| `ml/eval/rag_ci.py` | CIs and paired MRR tests from the per-question ranks of the RAG eval |
| `ml/eval/benchmark.py --rounds --name` | Interleaved rounds so a slow spell hits every model alike |
| `.github/workflows/bench.yml` | Times every trained model on one runner. Push `bench/<name>`, or run it by hand with a training run id |
| `ml/eval/real_footage.py` + [`docs/real-footage-test.md`](real-footage-test.md) | The rule settings on **real video** with event-level labels: precision, event recall, false alerts per hour, time to alert |
| `ml/notebooks/phase8_results_colab.ipynb` + `ml/training/phase8_tables.py` | One Colab run: (A) YOLOv8n / 11n / 26n with the same epochs and 3 seeds on one GPU; (B) 7-class model with masks on Construction-PPE + SH17; (C) cross-dataset test |

## Still needed from you

1. **Colab notebook** (about 3 h on a free T4). Add the `GITHUB_TOKEN`, `KAGGLE_USERNAME` and `KAGGLE_KEY` secrets, choose Run all, and share `phase8-results.zip`. It answers whether the model ranking is real, gives the app a mask detector, and measures domain shift.
2. **Real footage**: 20 to 40 minutes of phone video with staged violations, labelled in a CSV (the guide takes about an hour of labelling). It turns "simulated clips" from a limitation into a result.

## Run it yourself

```bash
cd ml/eval
python rule_ablation.py --dataset <construction-ppe dir>   # ~1 h on CPU for 3 seeds; --reuse-cache to re-score
python xai_eval.py --dataset <construction-ppe dir>        # ~5 min
python rag_ci.py                                           # seconds, from research/metrics/rag/results.json
python collect.py                                          # rebuilds research/RESULTS.md
pytest -q ../tests                                         # includes the stats and scoring tests
```

The RAG eval with real models runs in CI (job `rag-smoke`) because the build sandbox cannot reach Hugging Face. The committed numbers are from run 47679987227.
