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

## Temporal rule ablation

Re-run: `python ml/eval/rule_ablation.py --dataset <dir>`

### Temporal rule ablation (simulated clips)

200 clips of 6 s at 5 frames/s, one per validation image with a person (20 min in all), 309 ground-truth no_helmet / no_vest boxes. Detector: ppe-yolov8n.pt, ByteTrack. Frames carry simulated camera noise (shift, zoom, brightness, sensor noise, JPEG). Alerts per hour are scaled from the simulated minutes.

| Rule | Alerts | Alerts / hour | Correct | Duplicate | Wrong | Precision | Recall | Median time to alert (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single frame, conf >= 0.25 | 231 | 693 | 199 | 3 | 29 | 0.861 | 0.644 | 0.0 |
| Single frame, conf >= 0.45 | 208 | 624 | 190 | 0 | 18 | 0.913 | 0.615 | 0.0 |
| 2 of 3 frames | 179 | 537 | 172 | 1 | 6 | 0.961 | 0.557 | 0.2 |
| 3 of 5 frames | 166 | 498 | 161 | 1 | 4 | 0.97 | 0.521 | 0.4 |
| 6 of 10 frames (default) | 155 | 465 | 153 | 0 | 2 | 0.987 | 0.495 | 1.0 |
| 8 of 10 frames | 143 | 429 | 141 | 0 | 2 | 0.986 | 0.456 | 1.4 |

Correct = evidence box matches a ground-truth violation (IoU >= 0.3). Duplicate = another alert for a violation that already had one (usually a tracker ID switch). Wrong = no matching ground truth. Every row keeps ByteTrack and the 60 s cooldown per subject, so 'single frame' means one sighting is enough to alert, not one alert per frame.

## Explainability (EigenCAM)

Re-run: `python ml/eval/xai_eval.py --dataset <dir>`

### XAI evaluation: EigenCAM on the validation set

200 validation images, weights ppe-yolov8n.pt. Ground-truth boxes (Person: 481, Head (helmet / no_helmet): 473, Torso (vest / no_vest): 470). Lift = share of heat in the box / share of the image the box covers (1.0 = no focus). Pointing game = hottest pixel inside any labelled object.

| Heatmap | Median lift: Person | Median lift: Head (helmet / no_helmet) | Median lift: Torso (vest / no_vest) | Pointing game |
| --- | --- | --- | --- | --- |
| Trained model | 2.03× (88% > 1) | 2.89× (91% > 1) | 2.8× (92% > 1) | 85.5% |
| Trained, no border fix | 1.65× (76% > 1) | 2.35× (89% > 1) | 2.17× (85% > 1) | 66.5% |
| Randomised weights | 0.77× (37% > 1) | 1.12× (53% > 1) | 0.71× (37% > 1) | 38.0% |
| Random point (chance) | 1.00× | 1.00× | 1.00× | 38.7% |

Randomised weights = every layer re-initialised (Adebayo et al., 2018). A heatmap that still focused on objects after this would be showing image edges, not what the model learned.

## Retrieval (Safety Copilot)

Re-run: `cd backend && python -m app.rag.eval`

These numbers: GitHub Actions run 47675375649 (job rag-smoke) with the real models.

### Retrieval evaluation (Safety Copilot)

Corpus: 7 SOP passages + 197 incident summaries (one generated demo week). 34 hand-written questions: 26 about the SOP (22 paraphrased, 4 exact terms), 8 about incidents. Models: BAAI/bge-small-en-v1.5 embeddings, Xenova/ms-marco-MiniLM-L-12-v2 reranker.

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 | SOP paraphrase MRR | SOP exact-term MRR | Incident P@5 | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 only | 0.588 | 0.824 | 0.882 | 0.718 | 0.733 | 1.000 | 0.650 | 0.6 |
| Dense vectors | 0.647 | 0.735 | 0.735 | 0.681 | 0.705 | 0.083 | 0.850 | 11.3 |
| Hybrid (BM25 + dense, RRF) | 0.706 | 0.824 | 0.853 | 0.783 | 0.750 | 0.778 | 0.850 | 11.9 |
| Hybrid + reranker (default) | 0.824 | 0.882 | 0.882 | 0.848 | 0.818 | 1.000 | 0.875 | 1124.3 |

Hit@k: share of questions with a relevant passage in the top k. MRR@10: mean of 1 / rank of the first relevant passage. Incident P@5: share of the top 5 that are relevant incidents. Latency is retrieval only (no LLM), on the machine named in results.json.
