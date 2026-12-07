# Temporal rule ablation (simulated clips)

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

## Default rule against single-frame alerting (paired, same clips)

Difference = 6 of 10 frames minus single frame at conf >= 0.45, bootstrapped over the same clips.

| Metric | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Precision | +0.074 | [+0.035, +0.117] | < 0.0005 |
| Recall | -0.120 | [-0.167, -0.072] | < 0.0005 |
| Wrong alerts / hour | -48 | [-78, -21] | < 0.0005 |

## Noise seeds 7, 8, 9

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
