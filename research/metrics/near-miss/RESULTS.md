# Forklift near-miss rule (simulated clips)

Validation set: 46 images show both a person and a forklift; they hold 43 labelled operators (skipped by design) and 69 people on foot, of whom 22 / 35 / 50 are within 0.5 / 1.0 / 1.5 body heights of a forklift.

200 clips of 6 s at 5 frames/s (20 min), detector ppe-yolov8n.pt + ByteTrack, confidence floor 0.45. Ground truth is the same geometric rule applied to the labelled boxes, so this measures detection, tracking and persistence, not whether the definition matches a safety officer's judgement. The rule runs with the depth check off here (the 2D ground truth cannot see depth). 95 % bootstrap intervals by clip.

| Distance (body heights) | Persistence | Near people (GT) | Alerts | Correct | Duplicates | Wrong | Precision [95% CI] | Recall [95% CI] | Wrong / hour [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.5 | Single frame | 22 | 35 | 18 | 9 | 8 | 0.514 [0.37, 0.67] | 0.818 [0.60, 0.97] | 24 [9, 42] |
| 0.5 | 3 of 5 frames | 22 | 30 | 18 | 6 | 6 | 0.600 [0.44, 0.77] | 0.818 [0.60, 0.97] | 18 [6, 33] |
| 0.5 | 6 of 10 frames (default) | 22 | 22 | 16 | 1 | 5 | 0.727 [0.53, 0.89] | 0.727 [0.50, 0.91] | 15 [3, 30] |
| 1 | Single frame | 35 | 50 | 26 | 11 | 13 | 0.520 [0.40, 0.64] | 0.743 [0.55, 0.89] | 39 [18, 66] |
| 1 | 3 of 5 frames | 35 | 42 | 26 | 7 | 9 | 0.619 [0.47, 0.77] | 0.743 [0.55, 0.89] | 27 [9, 48] |
| 1 | 6 of 10 frames (default) | 35 | 29 | 20 | 1 | 8 | 0.690 [0.48, 0.86] | 0.571 [0.37, 0.76] | 24 [9, 45] |
| 1.5 | Single frame | 50 | 69 | 37 | 15 | 17 | 0.536 [0.41, 0.65] | 0.740 [0.58, 0.88] | 51 [24, 84] |
| 1.5 | 3 of 5 frames | 50 | 56 | 36 | 8 | 12 | 0.643 [0.51, 0.77] | 0.720 [0.54, 0.88] | 36 [15, 60] |
| 1.5 | 6 of 10 frames (default) | 50 | 43 | 31 | 1 | 11 | 0.721 [0.56, 0.85] | 0.620 [0.45, 0.78] | 33 [15, 54] |

## Paired test at 1 body heights: 6 of 10 frames minus single frame

| Metric | Difference | 95% CI | p |
| --- | --- | --- | --- |
| Precision | +0.170 | [+0.020, +0.291] | 0.029 |
| Recall | -0.171 | [-0.281, -0.071] | 0.002 |
| Wrong alerts / hour | -15 | [-33, -3] | 0.036 |

## Why the default rule's wrong alerts at 1 body heights were wrong

| Reason | Alerts |
| --- | --- |
| labelled operator | 5 |
| no labelled forklift in the image | 3 |

## Depth check (audited ground truth)

Ground truth here adds a by-eye depth audit of the 50 labelled people on foot within 1.5 body heights of a forklift (24 judged at the forklift's distance from the camera). One annotator, who also wrote the check, so this is a sanity check rather than an independent test. Persistence is the default 6 of 10 frames.

| Distance (body heights) | Depth check | Near people (GT) | Alerts | Correct | Wrong | Precision [95% CI] | Recall [95% CI] | Wrong / hour [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.5 | off | 15 | 22 | 10 | 12 | 0.455 [0.27, 0.75] | 0.667 [0.43, 0.90] | 36 [9, 69] |
| 0.5 | on | 15 | 20 | 10 | 10 | 0.500 [0.29, 0.80] | 0.667 [0.43, 0.90] | 30 [6, 57] |
| 1 | off | 20 | 29 | 13 | 16 | 0.448 [0.28, 0.67] | 0.650 [0.44, 0.86] | 48 [18, 84] |
| 1 | on | 20 | 25 | 13 | 12 | 0.520 [0.36, 0.74] | 0.650 [0.44, 0.86] | 36 [12, 63] |
| 1.5 | off | 24 | 43 | 15 | 28 | 0.349 [0.23, 0.49] | 0.625 [0.47, 0.83] | 84 [42, 132] |
| 1.5 | on | 24 | 30 | 14 | 16 | 0.467 [0.32, 0.67] | 0.583 [0.37, 0.83] | 48 [21, 84] |

### Paired test at 1 body heights: depth check on minus off

| Metric | Difference | 95% CI | p |
| --- | --- | --- | --- |
| Precision | +0.072 | [-0.020, +0.185] | 0.189 |
| Recall | +0.000 | [+0.000, +0.000] | 1.000 |
| Wrong alerts / hour | -12 | [-30, +3] | 0.189 |

### Why wrong alerts were wrong with the depth check on

| Reason | Alerts |
| --- | --- |
| audited as farther from the camera than the forklift | 7 |
| labelled operator | 5 |
