"""Train a PPE detector with Ultralytics, then evaluate it (see evaluate.py).

    pip install -r ml/requirements.txt
    python ml/training/train.py --model yolo26s.pt --epochs 100 --device 0              # GPU (Colab / Kaggle)
    python ml/training/train.py --model yolo26n.pt --time 3.5 --device cpu              # CPU, fixed time budget
    python ml/training/train.py --model yolo26n.pt --data datasets/sv-merged/data.yaml  # merged 7-class data

Default dataset: Ultralytics Construction-PPE (CC BY 4.0), downloaded automatically from
`construction-ppe.yaml` (800 train / 200 val images, 12 classes).

Outputs:
  ml/runs/<name>/                   Ultralytics run (weights, curves, results.csv)
  research/metrics/<name>/          metrics.json, confusion matrix, PR/F1 curves, train/ (results.csv, args)
  ml/weights/ppe-<name>.pt          only with --promote (this is the file the app loads)
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import evaluate  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def epochs_completed(results_csv: Path) -> int:
    if not results_csv.exists():
        return 0
    with open(results_csv) as f:
        return max(0, sum(1 for _ in csv.reader(f)) - 1)


def best_epoch(results_csv: Path) -> int | None:
    """Epoch with the best Ultralytics fitness (0.1·mAP50 + 0.9·mAP50-95), 1-based."""
    if not results_csv.exists():
        return None
    with open(results_csv) as f:
        rows = [{k.strip(): v for k, v in r.items()} for r in csv.DictReader(f)]
    key50, key = "metrics/mAP50(B)", "metrics/mAP50-95(B)"
    scored = [(0.1 * float(r[key50]) + 0.9 * float(r[key]), int(float(r["epoch"]))) for r in rows if r.get(key)]
    return max(scored)[1] if scored else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="yolo26n.pt", help="pretrained checkpoint to fine-tune")
    ap.add_argument("--data", default="construction-ppe.yaml")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--time", type=float, default=None, help="hours; overrides --epochs (fair fixed-budget comparisons)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--patience", type=int, default=30)
    ap.add_argument("--fraction", type=float, default=1.0, help="share of the train split to use (smoke tests)")
    ap.add_argument("--device", default="0", help="GPU index, or 'cpu'")
    ap.add_argument("--name", default=None, help="run name; default <model stem>")
    ap.add_argument("--project", default=str(ROOT / "ml" / "runs"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--bench", type=int, default=50, help="images for the latency benchmark (0 = skip)")
    ap.add_argument("--promote", action="store_true", help="copy best.pt to ml/weights/ppe-<name>.pt for the app")
    args = ap.parse_args()

    from ultralytics import YOLO

    name = args.name or Path(args.model).stem
    train_kwargs = dict(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        workers=args.workers,
        device=args.device,
        project=args.project,
        name=name,
        exist_ok=True,
        seed=args.seed,
        deterministic=True,
        patience=args.patience,
        fraction=args.fraction,
        plots=True,
    )
    if args.time:
        train_kwargs["time"] = args.time
    t0 = time.time()
    YOLO(args.model).train(**train_kwargs)
    wall = time.time() - t0

    run_dir = Path(args.project) / name
    best = run_dir / "weights" / "best.pt"
    results_csv = run_dir / "results.csv"
    extra = {
        "training": {
            "base_model": args.model,
            "epochs_requested": args.epochs,
            "time_budget_h": args.time,
            "epochs_completed": epochs_completed(results_csv),
            "best_epoch": best_epoch(results_csv),
            "wall_time_h": round(wall / 3600, 3),
            "imgsz": args.imgsz,
            "batch": args.batch,
            "fraction": args.fraction,
            "seed": args.seed,
            "device": args.device,
        }
    }
    metrics = evaluate(str(best), args.data, name, args.imgsz, args.batch, args.device, bench=args.bench, extra=extra)

    out = ROOT / "research" / "metrics" / name / "train"
    out.mkdir(parents=True, exist_ok=True)
    for f in ("results.csv", "results.png", "args.yaml", "labels.jpg"):
        if (run_dir / f).exists():
            shutil.copyfile(run_dir / f, out / f)
    if args.promote:
        (ROOT / "ml" / "weights").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(best, ROOT / "ml" / "weights" / f"ppe-{name}.pt")
    print(json.dumps({"overall": metrics["overall"], "training": metrics["training"]}, indent=2))


if __name__ == "__main__":
    main()
