# EDA: `/home/user/train/datasets/construction-ppe/data.yaml`

| Split | Images | Background | Instances |
| --- | ---: | ---: | ---: |
| train | 800 | 0 | 11902 |
| val | 200 | 0 | 2961 |

| Class | train | val | Images with class |
| --- | ---: | ---: | ---: |
| helmet | 1282 | 294 | 759 |
| gloves | 1548 | 381 | 682 |
| vest | 1476 | 340 | 801 |
| boots | 2003 | 481 | 731 |
| goggles | 612 | 139 | 539 |
| Person | 1962 | 481 | 991 |
| no_helmet | 634 | 179 | 428 |
| no_goggle | 265 | 82 | 283 |
| no_gloves | 839 | 203 | 434 |
| no_boots | 569 | 178 | 315 |
| forklift | 275 | 73 | 247 |
| no_vest | 437 | 130 | 384 |

- Objects per image: mean 14.86, median 12.0, max 76.
- Imbalance (largest / smallest non-empty class): 7.16x.
- Box size share (COCO buckets): {'small': 0.1725, 'medium': 0.2703, 'large': 0.5572}.
- Most common image sizes: {'2048x1360': 361, '2048x1152': 141, '1360x2048': 141, '1152x2048': 141, '2048x2048': 141, '1536x1024': 42, '2048x1536': 26, '1448x1086': 5, '1264x848': 2}.

![class_counts.png](class_counts.png)
![boxes_per_image.png](boxes_per_image.png)
![box_sizes.png](box_sizes.png)
![cooccurrence.png](cooccurrence.png)
