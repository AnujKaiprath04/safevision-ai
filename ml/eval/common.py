"""Shared helpers for the evaluation scripts: the validation set, ground truth, matching, output.

The scripts import the app's own pipeline code (detector wrapper, rule engine, EigenCAM) from
backend/, so what is measured is exactly what runs in production.
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

METRICS = ROOT / "research" / "metrics"
FIGURES = ROOT / "research" / "figures"

# Construction-PPE class ids (ml/datasets/classes.yaml).
NAMES = {
    0: "helmet",
    1: "gloves",
    2: "vest",
    3: "boots",
    4: "goggles",
    5: "Person",
    6: "no_helmet",
    7: "no_goggle",
    8: "no_gloves",
    9: "no_boots",
    10: "forklift",
    11: "no_vest",
}
VIOLATIONS = {"no_helmet", "no_vest"}  # what the demo zones require; the other no_* classes are near zero AP


@dataclass
class GtBox:
    cls: str
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 normalised


@dataclass
class Sample:
    image: Path
    gt: list[GtBox]


def load_val(dataset: Path, landscape_only: bool = False) -> list[Sample]:
    """Validation images with their YOLO labels, sorted by name so every run uses the same order."""
    import cv2

    out = []
    for img in sorted((dataset / "images" / "val").glob("*.jpg")):
        lbl = dataset / "labels" / "val" / f"{img.stem}.txt"
        if not lbl.exists():
            continue
        if landscape_only:
            im = cv2.imread(str(img))
            if im is None or im.shape[1] < im.shape[0]:
                continue
        gt = []
        for line in lbl.read_text().splitlines():
            p = line.split()
            if len(p) != 5:
                continue
            k, cx, cy, w, h = int(p[0]), *map(float, p[1:])
            gt.append(GtBox(NAMES[k], (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)))
        out.append(Sample(img, gt))
    return out


def iou(a: tuple, b: tuple) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def environment() -> dict:
    import torch

    cpu = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "cpu": cpu,
        "threads": torch.get_num_threads(),
    }


def write(name: str, data: dict, table: str) -> Path:
    out = METRICS / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(data, indent=2) + "\n")
    (out / "RESULTS.md").write_text(table.rstrip() + "\n")
    print(table)
    return out


def md_table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)
