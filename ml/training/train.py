"""Train a PPE detector with Ultralytics and copy the best weights to ml/weights/.

    pip install ultralytics
    python ml/training/train.py --model yolo26n.pt --epochs 100 --device 0      # GPU (Colab / Kaggle)
    python ml/training/train.py --model yolo26n.pt --epochs 10 --device cpu     # quick CPU baseline

Dataset: Ultralytics Construction-PPE (CC BY 4.0), downloaded automatically from
`construction-ppe.yaml`: 1,000 images (800 train / 200 val), 12 classes:
helmet, gloves, vest, boots, goggles, Person, no_helmet, no_goggle, no_gloves,
no_boots, forklift, no_vest.

Outputs: Ultralytics run folder (curves, confusion matrix, results.csv) under
--project, plus ml/weights/<name>.pt and research/metrics/<name>.json.
"""

import argparse
import json
import shutil
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolo26n.pt", help="pretrained checkpoint to fine-tune")
    ap.add_argument("--data", default="construction-ppe.yaml")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default="0", help="GPU index, or 'cpu'")
    ap.add_argument("--name", default=None, help="run name; default ppe-<model>")
    ap.add_argument("--project", default=str(ROOT / "ml" / "runs"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    name = args.name or f"ppe-{Path(args.model).stem}"
    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=args.project,
        name=name,
        exist_ok=True,
        seed=args.seed,
        deterministic=True,
        patience=20,
        plots=True,
    )
    run_dir = Path(args.project) / name
    best = run_dir / "weights" / "best.pt"
    metrics = YOLO(str(best)).val(data=args.data, imgsz=args.imgsz, device=args.device, plots=False)

    (ROOT / "ml" / "weights").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(best, ROOT / "ml" / "weights" / f"{name}.pt")
    out = {
        "model": args.model,
        "data": args.data,
        "epochs_requested": args.epochs,
        "imgsz": args.imgsz,
        "map50": round(float(metrics.box.map50), 4),
        "map50_95": round(float(metrics.box.map), 4),
        "precision": round(float(metrics.box.mp), 4),
        "recall": round(float(metrics.box.mr), 4),
        "per_class_map50_95": {metrics.names[i]: round(float(v), 4) for i, v in enumerate(metrics.box.maps)},
    }
    (ROOT / "research" / "metrics").mkdir(parents=True, exist_ok=True)
    (ROOT / "research" / "metrics" / f"{name}.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
