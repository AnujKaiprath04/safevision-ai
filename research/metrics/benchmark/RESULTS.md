# Live pipeline speed

CPU: Intel(R) Xeon(R) Processor @ 2.30GHz, 4 threads, torch 2.15.0+cu132. Demo video (960×540), 300 timed frames after 10 warm-up frames. Milliseconds per frame (median).

| Weights | Input size | YOLO + ByteTrack | Zones + rules | Draw + JPEG | Total (median / p95) | Frames/s | 5 fps cameras per process |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ppe-yolo26n.pt | 640 | 38.1 | 0.1 | 3.5 | 42.5 / 61.5 | 23.6 | 4 |
| ppe-yolo26n.pt | 480 | 23.8 | 0.0 | 3.2 | 27.6 / 35.1 | 36.2 | 7 |
| ppe-yolov8n.pt | 640 | 34.0 | 0.1 | 3.2 | 37.9 / 54.8 | 26.4 | 5 |
| ppe-yolov8n.pt | 480 | 23.9 | 0.1 | 3.3 | 28.0 / 37.3 | 35.7 | 7 |
