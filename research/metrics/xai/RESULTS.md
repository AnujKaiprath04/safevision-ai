# XAI evaluation: EigenCAM on the validation set

200 validation images, weights ppe-yolov8n.pt. Ground-truth boxes (Person: 481, Head (helmet / no_helmet): 473, Torso (vest / no_vest): 470). Lift = share of heat in the box / share of the image the box covers (1.0 = no focus). Pointing game = hottest pixel inside any labelled object.

| Heatmap | Median lift: Person | Median lift: Head (helmet / no_helmet) | Median lift: Torso (vest / no_vest) | Pointing game |
| --- | --- | --- | --- | --- |
| Trained model | 2.03× (88% > 1) | 2.89× (91% > 1) | 2.8× (92% > 1) | 85.5% |
| Trained, no border fix | 1.65× (76% > 1) | 2.35× (89% > 1) | 2.17× (85% > 1) | 66.5% |
| Randomised weights | 0.77× (37% > 1) | 1.12× (53% > 1) | 0.71× (37% > 1) | 38.0% |
| Random point (chance) | 1.00× | 1.00× | 1.00× | 38.7% |

Randomised weights = every layer re-initialised (Adebayo et al., 2018). A heatmap that still focused on objects after this would be showing image edges, not what the model learned.
