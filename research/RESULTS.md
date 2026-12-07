# SafeVision AI: results

Every table below is written by a script in this repository; the command to re-run it is under each heading. Raw numbers (and per-question / per-class detail) are in the results.json next to each table.

## Detector

Re-run: `ml/training/evaluate.py + compare.py (GitHub Actions training runs)`

### Model comparison

| Run | Base model | Params (M) | GFLOPs | Epochs | Train h | P | R | F1 | mAP50 | mAP50-95 | Latency ms (b=1) | FPS | Device |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu-yolov8n | yolov8n.pt | 3.141 | 8.76 | 95 | 3.505 | 0.876 | 0.7157 | 0.7878 | 0.7706 | 0.5442 | 37.49 | 26.67 | AMD EPYC 9V45 96-Core Processor |
| cpu-yolo11n | yolo11n.pt | 2.608 | 6.58 | 51 | 3.512 | 0.8745 | 0.6891 | 0.7708 | 0.7633 | 0.5416 | 73.02 | 13.69 | AMD EPYC 7763 64-Core Processor |
| cpu-yolo26n | yolo26n.pt | 2.539 | 6.06 | 58 | 3.513 | 0.867 | 0.6861 | 0.7661 | 0.7486 | 0.5323 | 49.71 | 20.12 | Intel(R) Xeon(R) 6973P-C |
| phase2-baseline-y26n | yolo26n.pt | 2.539 | 6.06 | 7 |  | 0.8659 | 0.6016 | 0.71 | 0.6766 | 0.4628 | 44.45 | 22.5 | Intel(R) Xeon(R) Processor @ 2.10GHz |

#### mAP50-95 per class

| Class | cpu-yolov8n | cpu-yolo11n | cpu-yolo26n | phase2-baseline-y26n |
| --- | ---: | ---: | ---: | ---: |
| Person | 0.7663 | 0.7726 | 0.7862 | 0.735 |
| boots | 0.5839 | 0.5693 | 0.5696 | 0.4919 |
| forklift | 0.5813 | 0.5771 | 0.5902 | 0.4707 |
| gloves | 0.6112 | 0.6171 | 0.6116 | 0.5477 |
| goggles | 0.6412 | 0.6419 | 0.6263 | 0.4891 |
| helmet | 0.6588 | 0.6503 | 0.6454 | 0.5958 |
| no_boots | 0.5683 | 0.5799 | 0.5656 | 0.5224 |
| no_gloves | 0.3985 | 0.4048 | 0.3854 | 0.3342 |
| no_goggle | 0.118 | 0.1094 | 0.0624 | 0.0026 |
| no_helmet | 0.4067 | 0.3953 | 0.3733 | 0.329 |
| no_vest | 0.4685 | 0.4635 | 0.4834 | 0.3908 |
| vest | 0.7282 | 0.7179 | 0.6877 | 0.6447 |

P, R, F1 at the confidence that maximises mean F1.
Latency = predict() at batch 1, mean of the benchmark runs.

#### Caveats

- Each job ran for the same 3.5 h, but GitHub gave each job a different CPU (see Device). The epoch counts (95 / 51 / 58)
  and the latencies therefore reflect the hardware as well as the model. Re-benchmark all runs on one machine before
  quoting latency.
- `phase2-baseline-y26n` is the Phase 2 demo model (7 epochs), measured in the development sandbox.

## Live pipeline speed

Re-run: `python ml/eval/benchmark.py`

### Live pipeline speed

CPU: Intel(R) Xeon(R) Processor @ 2.30GHz, 4 threads, torch 2.15.0+cu132. Demo video (960×540), 300 timed frames after 10 warm-up frames. Milliseconds per frame (median).

| Weights | Input size | YOLO + ByteTrack | Zones + rules | Draw + JPEG | Total (median / p95) | Frames/s | 5 fps cameras per process |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ppe-yolo26n.pt | 640 | 38.1 | 0.1 | 3.5 | 42.5 / 61.5 | 23.6 | 4 |
| ppe-yolo26n.pt | 480 | 23.8 | 0.0 | 3.2 | 27.6 / 35.1 | 36.2 | 7 |
| ppe-yolov8n.pt | 640 | 34.0 | 0.1 | 3.2 | 37.9 / 54.8 | 26.4 | 5 |
| ppe-yolov8n.pt | 480 | 23.9 | 0.1 | 3.3 | 28.0 / 37.3 | 35.7 | 7 |

## Detector speed on one machine

Re-run: `push a bench/<name> branch (.github/workflows/bench.yml)`

These numbers: GitHub Actions run 47679068795 (Benchmark), one runner for every model, weights from Train run 47619971735. Use this table, not the Detector table, to compare latency.

### Live pipeline speed (all weights on one machine)

CPU: AMD EPYC 9V74 80-Core Processor, 2 threads, torch 2.15.0+cpu. Demo video (960×540), 300 timed frames after 10 warm-up frames, 3 interleaved rounds pooled. Milliseconds per frame (median).

| Weights | Input size | YOLO + ByteTrack | Zones + rules | Draw + JPEG | Total (median / p95) | Frames/s | 5 fps cameras per process | Per-round median total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu-yolo11n.pt | 640 | 41.4 | 0.1 | 2.1 | 44.3 / 47.4 | 22.6 | 4 | 43.1–45.2 |
| cpu-yolo11n.pt | 480 | 24.9 | 0.1 | 2.1 | 27.7 / 31.2 | 36.1 | 7 | 27.5–29.0 |
| cpu-yolo26n.pt | 640 | 39.6 | 0.1 | 2.3 | 42.4 / 46.2 | 23.6 | 4 | 41.0–43.9 |
| cpu-yolo26n.pt | 480 | 24.1 | 0.0 | 2.1 | 26.9 / 30.2 | 37.2 | 7 | 26.4–29.3 |
| cpu-yolov8n.pt | 640 | 45.0 | 0.1 | 2.3 | 48.0 / 52.1 | 20.8 | 4 | 45.6–50.2 |
| cpu-yolov8n.pt | 480 | 28.1 | 0.1 | 2.3 | 31.0 / 33.9 | 32.3 | 6 | 29.7–31.4 |
| phase2-baseline-y26n.pt | 640 | 41.1 | 0.1 | 2.5 | 44.2 / 46.8 | 22.6 | 4 | 40.3–45.2 |
| phase2-baseline-y26n.pt | 480 | 23.7 | 0.0 | 2.1 | 26.6 / 30.6 | 37.6 | 7 | 25.8–29.5 |

## Temporal rule ablation

Re-run: `python ml/eval/rule_ablation.py --dataset <dir>`

### Temporal rule ablation (simulated clips)

200 clips of 6 s at 5 frames/s, one per validation image with a person (20 min in all), 309 ground-truth no_helmet / no_vest boxes. Detector: ppe-yolov8n.pt, ByteTrack. Frames carry simulated camera noise (shift, zoom, brightness, sensor noise, JPEG). Alerts per hour are scaled from the simulated minutes.

| Rule | Alerts | Alerts / hour | Correct | Duplicate | Wrong | Precision [95% CI] | Recall [95% CI] | Wrong / hour [95% CI] | Median time to alert (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single frame, conf >= 0.25 | 231 | 693 | 199 | 3 | 29 | 0.861 [0.81, 0.91] | 0.644 [0.57, 0.73] | 87 [51, 126] | 0.0 |
| Single frame, conf >= 0.45 | 208 | 624 | 190 | 0 | 18 | 0.913 [0.87, 0.95] | 0.615 [0.54, 0.71] | 54 [27, 84] | 0.0 |
| 2 of 3 frames | 179 | 537 | 172 | 1 | 6 | 0.961 [0.93, 0.99] | 0.557 [0.48, 0.65] | 18 [6, 33] | 0.2 |
| 3 of 5 frames | 166 | 498 | 161 | 1 | 4 | 0.970 [0.94, 0.99] | 0.521 [0.44, 0.62] | 12 [3, 24] | 0.4 |
| 6 of 10 frames (default) | 155 | 465 | 153 | 0 | 2 | 0.987 [0.96, 1.00] | 0.495 [0.41, 0.60] | 6 [0, 15] | 1.0 |
| 8 of 10 frames | 143 | 429 | 141 | 0 | 2 | 0.986 [0.96, 1.00] | 0.456 [0.37, 0.56] | 6 [0, 15] | 1.4 |

95% CI: percentile bootstrap over clips (2,000 resamples), so one clip's alerts move together.

#### Default rule against single-frame alerting (paired, same clips)

Difference = 6 of 10 frames minus single frame at conf >= 0.45, bootstrapped over the same clips.

| Metric | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Precision | +0.074 | [+0.035, +0.117] | < 0.0005 |
| Recall | -0.120 | [-0.167, -0.072] | < 0.0005 |
| Wrong alerts / hour | -48 | [-78, -21] | < 0.0005 |

#### Noise seeds 7, 8, 9

Same images and detector, camera noise re-simulated with each seed. Values per seed, in that order.

| Rule | Precision | Recall | Wrong alerts |
| --- | --- | --- | --- |
| Single frame, conf >= 0.25 | 0.861 / 0.887 / 0.898 | 0.644 / 0.634 / 0.625 | 29 / 22 / 19 |
| Single frame, conf >= 0.45 | 0.913 / 0.909 / 0.930 | 0.615 / 0.615 / 0.599 | 18 / 16 / 11 |
| 2 of 3 frames | 0.961 / 0.966 / 0.954 | 0.557 / 0.557 / 0.540 | 6 / 5 / 6 |
| 3 of 5 frames | 0.970 / 0.982 / 0.976 | 0.521 / 0.537 / 0.528 | 4 / 3 / 4 |
| 6 of 10 frames (default) | 0.987 / 0.987 / 0.987 | 0.495 / 0.476 / 0.492 | 2 / 2 / 2 |
| 8 of 10 frames | 0.986 / 0.986 / 0.986 | 0.456 / 0.463 / 0.466 | 2 / 2 / 2 |

Correct = evidence box matches a ground-truth violation (IoU >= 0.3). Duplicate = another alert for a violation that already had one (usually a tracker ID switch). Wrong = no matching ground truth. Every row keeps ByteTrack and the 60 s cooldown per subject, so 'single frame' means one sighting is enough to alert, not one alert per frame.

## Temporal rule on real footage

Re-run: `python ml/eval/real_footage.py --videos <dir> --labels <csv> (see docs/real-footage-test.md)`

_Not generated yet._

## Explainability (EigenCAM)

Re-run: `python ml/eval/xai_eval.py --dataset <dir>`

### XAI evaluation: EigenCAM on the validation set

200 validation images, weights ppe-yolov8n.pt. Ground-truth boxes (Person: 481, Head (helmet / no_helmet): 473, Torso (vest / no_vest): 470). Lift = share of heat in the box / share of the image the box covers (1.0 = no focus). Pointing game = hottest pixel inside any labelled object.

| Heatmap | Median lift [95% CI]: Person | Median lift [95% CI]: Head (helmet / no_helmet) | Median lift [95% CI]: Torso (vest / no_vest) | Pointing game [95% CI] |
| --- | --- | --- | --- | --- |
| Trained model | 2.03× [1.71, 3.15] (88% > 1) | 2.89× [2.36, 3.72] (91% > 1) | 2.8× [2.36, 3.63] (92% > 1) | 85.5% [80.5%, 90.0%] |
| Trained, no border fix | 1.65× [1.37, 2.30] (76% > 1) | 2.35× [1.95, 2.92] (89% > 1) | 2.17× [1.79, 2.73] (85% > 1) | 66.5% [59.5%, 73.0%] |
| Randomised weights | 0.77× [0.69, 0.87] (37% > 1) | 1.12× [0.91, 1.30] (53% > 1) | 0.71× [0.62, 0.81] (37% > 1) | 38.0% [31.0%, 45.0%] |
| Random point (chance) | 1.00× | 1.00× | 1.00× | 38.7% [35.2%, 42.1%] |

95% CI: percentile bootstrap over images (2,000 resamples).

#### Paired comparisons (same images)

| Comparison | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Pointing game: trained − chance | +0.468 | [+0.417, +0.525] | < 0.0005 |
| Pointing game: trained − no border fix | +0.190 | [+0.135, +0.250] | < 0.0005 |
| Pointing game: trained − randomised | +0.475 | [+0.400, +0.550] | < 0.0005 |
| Median head lift: trained − randomised | +1.772 | [+1.207, +2.652] | < 0.0005 |

Randomised weights = every layer re-initialised (Adebayo et al., 2018). A heatmap that still focused on objects after this would be showing image edges, not what the model learned.

## Retrieval (Safety Copilot)

Re-run: `cd backend && python -m app.rag.eval`

These numbers: GitHub Actions run 47679987227 (job rag-smoke) with the real models.

### Retrieval evaluation (Safety Copilot)

Corpus: 7 SOP passages + 197 incident summaries (one generated demo week). 82 hand-written questions: 64 about the SOP (54 paraphrased, 10 exact terms), 18 about incidents; 48 of them held out (written after the retriever was frozen). Models: BAAI/bge-small-en-v1.5 embeddings, Xenova/ms-marco-MiniLM-L-12-v2 reranker.

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 | SOP paraphrase MRR | SOP exact-term MRR | Incident P@5 | MRR v1 | MRR held-out | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 only | 0.573 | 0.744 | 0.805 | 0.678 | 0.678 | 0.917 | 0.589 | 0.718 | 0.649 | 0.5 |
| Dense vectors | 0.598 | 0.720 | 0.720 | 0.657 | 0.680 | 0.233 | 0.767 | 0.755 | 0.588 | 10.0 |
| Hybrid (BM25 + dense, RRF) | 0.659 | 0.780 | 0.805 | 0.730 | 0.675 | 0.811 | 0.744 | 0.778 | 0.696 | 10.4 |
| Hybrid + reranker (default) | 0.805 | 0.878 | 0.890 | 0.839 | 0.812 | 1.000 | 0.767 | 0.848 | 0.833 | 978.8 |

Hit@k: share of questions with a relevant passage in the top k. MRR@10: mean of 1 / rank of the first relevant passage. Incident P@5: share of the top 5 that are relevant incidents. Latency is retrieval only (no LLM), on the machine named in results.json.

## Retrieval uncertainty

Re-run: `python ml/eval/rag_ci.py`

### Retrieval evaluation: confidence intervals

82 questions; per-question ranks from GitHub Actions run 47679987227, job rag-smoke (https://github.com/AnujKaiprath04/safevision-ai/actions/runs/47679987227/job/146178552292), 2026-12-06. 95% CI: percentile bootstrap over questions (2,000 resamples). Incident P@5 uses the incident questions only.

| Mode | Hit@1 | Hit@5 | MRR@10 | Incident P@5 |
| --- | --- | --- | --- | --- |
| BM25 only | 0.573 [0.46, 0.68] | 0.805 [0.71, 0.89] | 0.678 [0.58, 0.76] | 0.589 [0.42, 0.74] |
| Dense vectors | 0.598 [0.49, 0.70] | 0.720 [0.62, 0.82] | 0.657 [0.56, 0.75] | 0.767 [0.60, 0.91] |
| Hybrid (BM25 + dense, RRF) | 0.659 [0.55, 0.76] | 0.805 [0.72, 0.88] | 0.730 [0.64, 0.81] | 0.744 [0.59, 0.88] |
| Hybrid + reranker (default) | 0.805 [0.71, 0.89] | 0.890 [0.82, 0.95] | 0.839 [0.76, 0.91] | 0.767 [0.60, 0.92] |

#### Paired comparisons of MRR@10 (same questions)

| Comparison | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Hybrid + reranker (default) − Hybrid (BM25 + dense, RRF) | +0.109 | [+0.044, +0.181] | 0.001 |
| Hybrid (BM25 + dense, RRF) − BM25 only | +0.053 | [-0.014, +0.122] | 0.139 |
| Hybrid (BM25 + dense, RRF) − Dense vectors | +0.073 | [-0.010, +0.159] | 0.082 |
| Hybrid + reranker (default) − BM25 only | +0.161 | [+0.090, +0.238] | < 0.0005 |

With 82 questions an interval this wide is expected; treat differences whose interval crosses 0 as not shown by this test set.
