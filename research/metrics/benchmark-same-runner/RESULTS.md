# Live pipeline speed (all weights on one machine)

<!-- Source: GitHub Actions run 47679068795 (workflow Benchmark, job same-runner); weights from Train run 47619971735. -->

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
