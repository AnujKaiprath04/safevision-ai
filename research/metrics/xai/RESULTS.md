# XAI evaluation: EigenCAM on the validation set

200 validation images, weights ppe-yolov8n.pt. Ground-truth boxes (Person: 481, Head (helmet / no_helmet): 473, Torso (vest / no_vest): 470). Lift = share of heat in the box / share of the image the box covers (1.0 = no focus). Pointing game = hottest pixel inside any labelled object.

| Heatmap | Median lift [95% CI]: Person | Median lift [95% CI]: Head (helmet / no_helmet) | Median lift [95% CI]: Torso (vest / no_vest) | Pointing game [95% CI] |
| --- | --- | --- | --- | --- |
| Trained model | 2.03× [1.71, 3.15] (88% > 1) | 2.89× [2.36, 3.72] (91% > 1) | 2.8× [2.36, 3.63] (92% > 1) | 85.5% [80.5%, 90.0%] |
| Trained, no border fix | 1.65× [1.37, 2.30] (76% > 1) | 2.35× [1.95, 2.92] (89% > 1) | 2.17× [1.79, 2.73] (85% > 1) | 66.5% [59.5%, 73.0%] |
| Randomised weights | 0.77× [0.69, 0.87] (37% > 1) | 1.12× [0.91, 1.30] (53% > 1) | 0.71× [0.62, 0.81] (37% > 1) | 38.0% [31.0%, 45.0%] |
| Random point (chance) | 1.00× | 1.00× | 1.00× | 38.7% [35.2%, 42.1%] |

95% CI: percentile bootstrap over images (2,000 resamples).

## Paired comparisons (same images)

| Comparison | Difference | 95% CI | p (two-sided) |
| --- | --- | --- | --- |
| Pointing game: trained − chance | +0.468 | [+0.417, +0.525] | < 0.0005 |
| Pointing game: trained − no border fix | +0.190 | [+0.135, +0.250] | < 0.0005 |
| Pointing game: trained − randomised | +0.475 | [+0.400, +0.550] | < 0.0005 |
| Median head lift: trained − randomised | +1.772 | [+1.207, +2.652] | < 0.0005 |

Randomised weights = every layer re-initialised (Adebayo et al., 2018). A heatmap that still focused on objects after this would be showing image edges, not what the model learned.
