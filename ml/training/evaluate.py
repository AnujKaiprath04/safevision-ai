"""Evaluate a trained detector: accuracy per class, confusion matrix, and CPU/GPU latency.

    python ml/training/evaluate.py --weights ml/weights/ppe-yolo26n.pt --data construction-ppe.yaml --name ppe-yolo26n

Writes research/metrics/<name>/:
  metrics.json                     overall + per-class P, R, F1, mAP50, mAP50-95; latency; model size
  confusion_matrix.png / _normalized.png, BoxPR_curve.png, BoxF1_curve.png  (Ultralytics plots)
  confusion_matrix.json            raw counts (rows = predicted, cols = true; last = background)

P, R and F1 per class are taken at the single confidence that maximises mean F1 over classes,
which is how Ultralytics reports them. mAP is threshold-free.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLOTS = (
    "confusion_matrix.png",
    "confusion_matrix_normalized.png",
    "BoxPR_curve.png",
    "BoxF1_curve.png",
    "BoxP_curve.png",
    "BoxR_curve.png",
)


def r4(x) -> float:
    return round(float(x), 4)


def per_class(box, names: dict[int, str]) -> dict[str, dict[str, float]]:
    out = {}
    for i, c in enumerate(box.ap_class_index):
        out[names[int(c)]] = {
            "precision": r4(box.p[i]),
            "recall": r4(box.r[i]),
            "f1": r4(box.f1[i]),
            "mAP50": r4(box.ap50[i]),
            "mAP50_95": r4(box.ap[i]),
        }
    return out


def benchmark(model, images: list[Path], imgsz: int, device: str, n: int = 50, warmup: int = 5) -> dict:
    """End-to-end predict() latency at batch 1 (preprocess + inference + NMS), like the live worker."""
    if not images:
        return {}
    picks = (images * ((n + warmup) // len(images) + 1))[: n + warmup]
    times = []
    for k, img in enumerate(picks):
        t0 = time.perf_counter()
        model.predict(str(img), imgsz=imgsz, device=device, verbose=False)
        if k >= warmup:
            times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    mean = statistics.fmean(times)
    return {
        "runs": len(times),
        "mean_ms": round(mean, 2),
        "p50_ms": round(times[len(times) // 2], 2),
        "p95_ms": round(times[min(len(times) - 1, int(len(times) * 0.95))], 2),
        "fps": round(1000 / mean, 2),
    }


def device_name(device: str) -> str:
    if device != "cpu":
        try:
            import torch

            return torch.cuda.get_device_name(int(device.split(",")[0]))
        except Exception:
            pass
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def evaluate(
    weights: str,
    data: str,
    name: str,
    imgsz: int = 640,
    batch: int = 16,
    device: str = "cpu",
    split: str = "val",
    bench: int = 50,
    out_root: Path | None = None,
    extra: dict | None = None,
) -> dict:
    import os

    from ultralytics import YOLO

    out = (out_root or ROOT / "research" / "metrics") / name
    out.mkdir(parents=True, exist_ok=True)
    model = YOLO(weights)
    res = model.val(
        data=data,
        imgsz=imgsz,
        batch=batch,
        device=device,
        split=split,
        plots=True,
        project=str(out / "_val"),
        name="run",
        exist_ok=True,
        verbose=False,
    )
    for f in PLOTS:
        src = Path(res.save_dir) / f
        if src.exists():
            shutil.copyfile(src, out / f)
    cm = getattr(res, "confusion_matrix", None)
    if cm is not None:
        labels = [res.names[i] for i in range(len(res.names))] + ["background"]
        matrix = cm.matrix.astype(int).tolist()
        (out / "confusion_matrix.json").write_text(json.dumps({"labels": labels, "rows_predicted_cols_true": matrix}))

    # Images for the latency benchmark: the evaluated split itself.
    images: list[Path] = []
    try:
        from ultralytics.data.utils import check_det_dataset

        info = check_det_dataset(data)
        split_path = info.get(split)
        split_path = split_path[0] if isinstance(split_path, list) else split_path
        p = Path(split_path)
        images = sorted(x for x in p.rglob("*") if x.suffix.lower() in {".jpg", ".jpeg", ".png"})[:bench] if p.is_dir() else []
    except Exception:
        pass

    try:
        from ultralytics.utils.torch_utils import get_flops, get_num_params

        params, gflops = get_num_params(model.model), get_flops(model.model, imgsz)
    except Exception:
        params, gflops = None, None
    metrics = {
        "name": name,
        "weights": str(weights),
        "weights_mb": round(os.path.getsize(weights) / 1e6, 2),
        "data": data,
        "split": split,
        "imgsz": imgsz,
        "params_m": round(params / 1e6, 3) if params else None,
        "gflops": round(gflops, 2) if gflops else None,
        "overall": {
            "precision": r4(res.box.mp),
            "recall": r4(res.box.mr),
            "f1": r4(2 * res.box.mp * res.box.mr / (res.box.mp + res.box.mr)) if (res.box.mp + res.box.mr) else 0.0,
            "mAP50": r4(res.box.map50),
            "mAP50_95": r4(res.box.map),
        },
        "per_class": per_class(res.box, res.names),
        "val_speed_ms": {k: round(v, 2) for k, v in res.speed.items()},
        "latency_batch1": benchmark(model, images, imgsz, device, n=bench) if bench else {},
        "device": device,
        "device_name": device_name(device),
        "generated": time.strftime("%Y-%m-%d"),
        **(extra or {}),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    shutil.rmtree(out / "_val", ignore_errors=True)
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", default="construction-ppe.yaml")
    ap.add_argument("--name", required=True)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--split", default="val")
    ap.add_argument("--bench", type=int, default=50, help="images for the latency benchmark (0 = skip)")
    args = ap.parse_args()
    m = evaluate(args.weights, args.data, args.name, args.imgsz, args.batch, args.device, args.split, args.bench)
    print(json.dumps({k: m[k] for k in ("overall", "latency_batch1")}, indent=2))


if __name__ == "__main__":
    main()
