# Phase 2b: Model training and comparison

Phase 2b adds a repeatable training, evaluation and comparison pipeline. That pipeline produces the detector
numbers for the paper.

- **CPU runs:** these happen on GitHub Actions, from a branch push.
- **GPU runs:** these happen in a Colab notebook.

Every run is evaluated by the same script, so all the numbers land in one comparison table.

## What was built

| Piece | File | What it does |
| --- | --- | --- |
| Class schema | `ml/datasets/classes.yaml` | The 7 SafeVision classes: person, helmet, no_helmet, vest, no_vest, mask, no_mask |
| Source mappings | `ml/datasets/mappings/*.yaml` | How Construction-PPE, Hard Hat Workers and SH17 map onto the schema, with licence and link |
| Merge | `ml/datasets/merge.py` | Renames classes, derives missing-PPE labels, drops duplicate images, keeps or creates a val split, writes `data.yaml`, `stats.json`, `SOURCES.md` |
| EDA | `ml/datasets/eda.py` | Counts per class and split, objects per image, box sizes (COCO small/medium/large), class co-occurrence; figures + `SUMMARY.md` |
| Training | `ml/training/train.py` | Ultralytics training with a fixed seed. `--time` sets a fixed time budget. It evaluates the result at the end, and `--promote` copies the weights to the app |
| Evaluation | `ml/training/evaluate.py` | Overall and per-class P, R, F1, mAP50, mAP50-95; confusion matrix; PR/F1 curves; batch-1 latency; params and GFLOPs |
| Comparison | `ml/training/compare.py` | `research/metrics/comparison.{md,csv}`, accuracy-vs-latency and per-class mAP figures |
| CPU runs | `.github/workflows/train.yml` + `ml/training/experiments.json` | Push a `train/<name>` branch. Each listed model trains in parallel with the same time budget, then a comparison job runs |
| GPU runs | `ml/notebooks/phase2b_colab_training.ipynb` | Clone, fetch datasets, merge, EDA, train n/s/m models, compare, download a results zip |
| Tests | `ml/tests/test_datasets.py` | Mapping, derive rules, duplicates, split, EDA and comparison on tiny synthetic datasets (CI job `ml`) |

### Results so far

- `research/eda/construction-ppe/`: EDA of the default dataset. It has 1,000 images and 14,863 boxes, about 15 objects per
  image. The biggest class has 7.2 times the instances of the smallest. 56 % of boxes are large, 27 % medium and 17 % small.
- `research/metrics/phase2-baseline-y26n/`: the Phase 2 demo weights, re-scored with the new evaluator:
  mAP50 0.677, mAP50-95 0.463, F1 0.71, 44 ms per frame on a 4-core Xeon CPU.
- **CPU comparison, 3.5 h each on GitHub Actions** ([run 47619971735](https://github.com/AnujKaiprath04/safevision-ai/actions/runs/47619971735);
  full table in `research/metrics/comparison.md`):

  | Model | Epochs | mAP50 | mAP50-95 | F1 | Latency ms (own runner) |
  | --- | ---: | ---: | ---: | ---: | ---: |
  | YOLOv8n | 95 | 0.771 | 0.544 | 0.788 | 37 |
  | YOLO11n | 51 | 0.763 | 0.542 | 0.771 | 73 |
  | YOLO26n | 58 | 0.749 | 0.532 | 0.766 | 50 |
  | Phase 2 baseline (YOLO26n) | 7 | 0.677 | 0.463 | 0.710 | 44 |

  - All three beat the Phase 2 demo model by about 0.07 to 0.08 mAP50-95.
  - The three runs are within 0.012 mAP50-95 of each other.
  - `no_goggle` is still the weakest class (0.06 to 0.12 mAP50-95), then `no_helmet` and `no_gloves` (about 0.4).
  - **The app now uses the YOLOv8n run** (`ml/weights/ppe-yolov8n.pt`, the default `MODEL_PATH`). It has the best
    accuracy of the three. Re-validated in the sandbox, it gives the same mAP50 0.771 / mAP50-95 0.544. The Phase 2
    `ppe-yolo26n.pt` stays in the repo for comparison. To switch back, set `MODEL_PATH`.
  - **Caveat:** GitHub gave each job a different CPU, so the epoch counts and latencies depend on the hardware too.
    Do not quote these latencies as model speed. The per-run metrics, figures and `best.pt` files are in the run's
    artifacts, which are kept for 30 days.

## Decisions and assumptions

- **Two dataset tracks.**
  - **Construction-PPE (12 classes).** The paper comparison uses it because it downloads without an account and
    the app's current model uses its class names.
  - **Merged 7-class schema.** This is the target for the final model. Hard Hat Workers needs a Roboflow account and
    SH17 needs a Kaggle account, so the merge runs in Colab with the user's keys.
- **Missing PPE in SH17 is derived, not labelled.** SH17 marks every head and face. A Head box becomes `no_helmet`
  when no Helmet box covers at least 20 % of it. A Face box becomes `no_mask` when no mask covers at least 30 % of it.
  `no_vest` is not derived, because a vest that is hidden or out of frame would become a wrong label.
- **Fair CPU comparison by time, not epochs.**
  - Each model gets the same 3.5 h on the same GitHub runner. Ultralytics' `time` setting sets the number of
    epochs to fit, which matches how a team with a fixed compute budget would choose.
  - GitHub runners have no GPU, so the small and medium models run in Colab.
- **One evaluator for every run.**
  - P, R and F1 are reported at the confidence that maximises mean F1, which is the Ultralytics convention.
  - Latency is end-to-end `predict()` at batch 1, as the live worker calls it.
  - Latency is only compared within the same device.
- **SH17 licence is non-commercial (CC BY-NC-SA 4.0).** It is fine for an academic project. A model trained on it should
  not ship in a commercial product.
- **`no_mask` counts as a violation** in the live detector, so a 7-class model can be dropped in without code changes.

## How to run

```bash
# Tools only (no PyTorch)
pip install -r ml/requirements-tools.txt
python ml/datasets/eda.py --data <dataset>/data.yaml --out research/eda/<name>
python ml/datasets/merge.py --out datasets/sv-merged --only cppe hhw sh17 --link
python ml/training/compare.py

# Training / evaluation
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r ml/requirements.txt   # CPU
python ml/training/train.py --model yolo26n.pt --time 1 --device cpu --name my-run
python ml/training/evaluate.py --weights ml/weights/ppe-yolo26n.pt --name check --device cpu
```

### CPU training on GitHub

1. Edit `ml/training/experiments.json` (models, hours, image size).
2. Push any commit to a branch named `train/<something>`, for example
   `git push origin HEAD:train/cpu-nano-v2`.
3. Open **Actions → Train**. Each model has its own job. The **compare** job's summary shows the table, and the
   `comparison` artifact holds all metrics and figures. Each `run-*` artifact also holds `best.pt`.

A run uses about (number of models × hours × 60) runner minutes. On a private repo these count toward the account's
monthly Actions minutes.

### GPU training on Colab

Open `ml/notebooks/phase2b_colab_training.ipynb` in Colab with a T4 runtime. Add a `GITHUB_TOKEN` secret, plus the
Roboflow or Kaggle secrets if you want the merged dataset, and run all cells. It downloads `phase2b-results.zip`;
unzip it in the repo root and commit `research/`.

## How to test

```bash
pip install -r ml/requirements-tools.txt pytest ruff
ruff check ml && ruff format --check ml
pytest -q ml/tests
```

The tests build tiny synthetic datasets. They check:

- mapping, dropped classes and derived `no_helmet` / `no_mask`;
- polygon labels;
- duplicate images across sources;
- seeded val splits;
- the EDA numbers and figures;
- the comparison table and figures.

## Demo script (about 3 minutes)

1. Show `research/eda/construction-ppe/SUMMARY.md` and `class_counts.png`. Point out the imbalance: `no_goggle` and
   `forklift` have about 7 times fewer instances than `boots` and `Person`.
2. Open `ml/datasets/mappings/sh17.yaml` and explain the derive rule for `no_helmet`.
3. Open the **Train** run in GitHub Actions. Three models trained in parallel on the same budget; show the summary
   table.
4. Show `research/metrics/accuracy_vs_latency.png` and `per_class_map.png`. These are the trade-off figure and the
   weak-class figure for the paper.
5. Open the Colab notebook and show where the GPU runs and the merged dataset plug in.
