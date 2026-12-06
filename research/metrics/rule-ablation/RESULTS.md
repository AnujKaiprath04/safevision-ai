# Temporal rule ablation (simulated clips)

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
