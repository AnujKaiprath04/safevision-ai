"""Fine-tune the detector with officers' false positives (hard negatives) added to the original training set.

    # 1. Settings page > "Learning from false positives" > Download training set  (safevision-false-positives.zip)
    # 2. Fine-tune from the weights in use:
    python ml/training/finetune_feedback.py --weights ml/weights/ppe-yolov8n.pt \
        --data datasets/construction-ppe/data.yaml --feedback safevision-false-positives.zip --name fp-round1
    # 3. Copy runs/feedback/fp-round1/weights/best.pt to ml/weights/ and pick it on the Settings page.

Without --feedback it trains the control arm (same recipe, original data only), which is what the
before/after evaluation (ml/eval/feedback_loop.py) compares against.

Recipe: SGD, lr0 0.002, no warm-up, the usual augmentation, a fixed seed. Each feedback image is repeated
--repeat times (3 by default) so a few dozen examples are not drowned out by the original training set.
The original validation split is used for validation, so the numbers are comparable with earlier runs.
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
import zipfile
from pathlib import Path

import yaml


def dataset_root(data_yaml: Path) -> tuple[Path, dict]:
    cfg = yaml.safe_load(data_yaml.read_text())
    root = Path(cfg.get("path") or data_yaml.parent)
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve() if (data_yaml.parent / root).exists() else data_yaml.parent.resolve()
    return root, cfg


def unpack_feedback(src: Path, dest: Path, repeat: int) -> int:
    """Copies feedback images and labels into dest/images, dest/labels, each `repeat` times. Returns images written."""
    work = dest / "_src"
    if src.suffix == ".zip":
        with zipfile.ZipFile(src) as z:
            for name in z.namelist():
                target = (work / name).resolve()
                if not str(target).startswith(str(work.resolve())):  # no path traversal from a crafted zip
                    raise ValueError(f"Unsafe path in zip: {name}")
            z.extractall(work)
    else:
        shutil.copytree(src, work)
    (dest / "images").mkdir(parents=True, exist_ok=True)
    (dest / "labels").mkdir(parents=True, exist_ok=True)
    n = 0
    for img in sorted((work / "images" / "train").glob("*.jpg")):
        label = work / "labels" / "train" / f"{img.stem}.txt"
        for r in range(repeat):
            shutil.copyfile(img, dest / "images" / f"{img.stem}_r{r}.jpg")
            out_label = dest / "labels" / f"{img.stem}_r{r}.txt"
            if label.exists():
                shutil.copyfile(label, out_label)
            else:
                out_label.write_text("")
            n += 1
    shutil.rmtree(work)
    return n


def merged_yaml(data_yaml: Path, feedback_dir: Path | None, out: Path) -> Path:
    root, cfg = dataset_root(data_yaml)
    train = [str(root / cfg["train"])]
    if feedback_dir is not None:
        train.append(str(feedback_dir / "images"))
    merged = {"train": train, "val": str(root / cfg["val"]), "names": cfg["names"]}
    out.write_text(yaml.safe_dump(merged, sort_keys=False))
    return out


def finetune(
    weights: str,
    data_yaml: Path,
    feedback: Path | None,
    name: str,
    epochs: int = 10,
    repeat: int = 3,
    seed: int = 0,
    project: Path = Path("runs/feedback"),
    imgsz: int = 640,
    batch: int = 16,
    device: str = "cpu",
) -> Path:
    from ultralytics import YOLO

    with tempfile.TemporaryDirectory(prefix="sv-feedback-") as tmp:
        tmp_path = Path(tmp)
        fb_dir = None
        if feedback is not None:
            fb_dir = tmp_path / "feedback"
            n = unpack_feedback(feedback, fb_dir, repeat)
            print(f"feedback: {n} training images ({repeat}x repeat)")
        cfg = merged_yaml(data_yaml, fb_dir, tmp_path / "data.yaml")
        YOLO(weights).train(
            data=str(cfg),
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            device=device,
            workers=2,
            seed=seed,
            deterministic=True,
            optimizer="SGD",
            lr0=0.002,
            warmup_epochs=0,
            close_mosaic=0,
            project=str(project.resolve()),
            name=name,
            exist_ok=True,
            plots=False,
            verbose=False,
        )
    return project / name / "weights" / "best.pt"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", type=Path, required=True, help="original dataset yaml")
    ap.add_argument("--feedback", type=Path, help="zip or folder from the Settings page; omit for the control arm")
    ap.add_argument("--name", required=True)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--project", type=Path, default=Path("runs/feedback"))
    ap.add_argument("--device", default="cpu")
    args = ap.parse_args()
    best = finetune(
        args.weights, args.data, args.feedback, args.name, args.epochs, args.repeat, args.seed, args.project, device=args.device
    )
    print(f"best weights: {best}")


if __name__ == "__main__":
    main()
