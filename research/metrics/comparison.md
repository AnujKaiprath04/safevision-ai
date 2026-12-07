<!-- Copied verbatim from the `compare` job log of GitHub Actions run 47619971735 (branch train/cpu-nano-v1, 2026-12-06).
     Per-run metrics.json, curves, confusion matrices and best.pt are in that run's artifacts (kept 30 days). -->
# Model comparison

| Run | Base model | Params (M) | GFLOPs | Epochs | Train h | P | R | F1 | mAP50 | mAP50-95 | Latency ms (b=1) | FPS | Device |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu-yolov8n | yolov8n.pt | 3.141 | 8.76 | 95 | 3.505 | 0.876 | 0.7157 | 0.7878 | 0.7706 | 0.5442 | 37.49 | 26.67 | AMD EPYC 9V45 96-Core Processor |
| cpu-yolo11n | yolo11n.pt | 2.608 | 6.58 | 51 | 3.512 | 0.8745 | 0.6891 | 0.7708 | 0.7633 | 0.5416 | 73.02 | 13.69 | AMD EPYC 7763 64-Core Processor |
| cpu-yolo26n | yolo26n.pt | 2.539 | 6.06 | 58 | 3.513 | 0.867 | 0.6861 | 0.7661 | 0.7486 | 0.5323 | 49.71 | 20.12 | Intel(R) Xeon(R) 6973P-C |
| phase2-baseline-y26n | yolo26n.pt | 2.539 | 6.06 | 7 |  | 0.8659 | 0.6016 | 0.71 | 0.6766 | 0.4628 | 44.45 | 22.5 | Intel(R) Xeon(R) Processor @ 2.10GHz |

## mAP50-95 per class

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

## Caveats

- Each job ran for the same 3.5 h, but GitHub gave each job a different CPU (see Device). The epoch counts (95 / 51 / 58)
  and the latencies therefore reflect the hardware as well as the model. Re-benchmark all runs on one machine before
  quoting latency.
- `phase2-baseline-y26n` is the Phase 2 demo model (7 epochs), measured in the development sandbox.
