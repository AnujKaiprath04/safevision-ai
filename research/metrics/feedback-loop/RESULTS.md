# Learning from false positives (simulated officer feedback)

Feedback pool: 100 validation images as clips under noise seeds 7, 8, 9, alerting on every sighting at confidence 0.25 in a zone that needs helmet, vest, gloves, boots, goggles. The oracle officer marked 106 alerts false positive (93 frames from 41 distinct images; no_boots 36, no_gloves 18, no_goggle 4, no_helmet 42, no_vest 6). Both arms fine-tuned 10 epochs from the deployed weights (seed 0, CPU); feedback frames repeated 3 times.

Held-out test: the other 100 validation images; alerts from 100 clips of 6 s (noise seed 7) with the app's default rule (6 of 10 frames, confidence 0.45). 95 % bootstrap intervals by clip. mAP is on the clean held-out images.

| Model | Alerts | Wrong | Precision [95% CI] | Recall [95% CI] | Wrong / hour [95% CI] | mAP50-95 |
| --- | --- | --- | --- | --- | --- | --- |
| Deployed model (before) | 148 | 11 | 0.926 [0.88, 0.97] | 0.351 [0.29, 0.41] | 66 [30, 108] | 0.513 |
| Control: fine-tuned, no feedback | 149 | 8 | 0.946 [0.90, 0.98] | 0.362 [0.29, 0.43] | 48 [18, 84] | 0.516 |
| Fine-tuned with feedback | 144 | 7 | 0.951 [0.91, 0.99] | 0.351 [0.29, 0.42] | 42 [12, 78] | 0.517 |

## Paired tests on the same held-out clips

| Comparison | Metric | Difference | 95% CI | p |
| --- | --- | --- | --- | --- |
| feedback - control | Precision | +0.005 | [-0.016, +0.029] | 0.793 |
| feedback - control | Recall | -0.010 | [-0.023, +0.002] | 0.137 |
| feedback - control | Wrong alerts / hour | -6 | [-24, +12] | 0.801 |
| feedback - deployed | Precision | +0.026 | [-0.003, +0.060] | 0.113 |
| feedback - deployed | Recall | +0.000 | [-0.013, +0.012] | 1.000 |
| feedback - deployed | Wrong alerts / hour | -24 | [-54, +0] | 0.133 |
| control - deployed | Precision | +0.021 | [-0.012, +0.058] | 0.189 |
| control - deployed | Recall | +0.010 | [-0.006, +0.027] | 0.267 |
| control - deployed | Wrong alerts / hour | -18 | [-54, +12] | 0.310 |

## Per-class AP (mAP50-95, held-out images)

| Class | Deployed model (before) | Control: fine-tuned, no feedback | Fine-tuned with feedback |
| --- | --- | --- | --- |
| no_boots | 0.389 | 0.391 | 0.402 |
| no_gloves | 0.422 | 0.428 | 0.413 |
| no_goggle | 0.090 | 0.086 | 0.096 |
| no_helmet | 0.311 | 0.337 | 0.334 |
| no_vest | 0.581 | 0.588 | 0.556 |
| Person | 0.757 | 0.767 | 0.763 |
| helmet | 0.646 | 0.646 | 0.643 |
| vest | 0.666 | 0.673 | 0.675 |
