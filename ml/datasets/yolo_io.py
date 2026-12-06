"""Small helpers for reading YOLO-format detection datasets (no ML dependencies)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLITS = ("train", "val", "test")


@dataclass(frozen=True)
class Box:
    cls: int
    cx: float
    cy: float
    w: float
    h: float

    @property
    def xyxy(self) -> tuple[float, float, float, float]:
        return (self.cx - self.w / 2, self.cy - self.h / 2, self.cx + self.w / 2, self.cy + self.h / 2)

    def line(self) -> str:
        return f"{self.cls} {self.cx:.6f} {self.cy:.6f} {self.w:.6f} {self.h:.6f}"


def parse_label_line(line: str) -> Box | None:
    """Parse one label line. Segment polygons (cls x1 y1 x2 y2 ...) become their bounding box."""
    parts = line.split()
    if len(parts) < 5:
        return None
    cls = int(float(parts[0]))
    vals = [float(v) for v in parts[1:]]
    if len(vals) == 4:
        cx, cy, w, h = vals
    else:
        xs, ys = vals[0::2], vals[1::2]
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
        cx, cy, w, h = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1
    if w <= 0 or h <= 0:
        return None
    return Box(cls, cx, cy, w, h)


def read_labels(path: Path) -> list[Box]:
    if not path.exists():
        return []  # YOLO convention: no label file = background image
    boxes = []
    for line in path.read_text().splitlines():
        box = parse_label_line(line)
        if box is not None:
            boxes.append(box)
    return boxes


def label_path_for(image: Path) -> Path:
    """images/.../x.jpg -> labels/.../x.txt (last `images` path segment swapped, as Ultralytics does)."""
    parts = list(image.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def load_names(data: dict) -> list[str]:
    names = data["names"]
    if isinstance(names, dict):
        return [names[k] for k in sorted(names, key=int)]
    return list(names)


def _images_from(entry: str | list[str], root: Path) -> list[Path]:
    entries = entry if isinstance(entry, list) else [entry]
    images: list[Path] = []
    for e in entries:
        p = Path(e)
        p = p if p.is_absolute() else root / p
        if p.is_dir():
            images.extend(sorted(f for f in p.rglob("*") if f.suffix.lower() in IMAGE_EXTS))
        elif p.suffix == ".txt" and p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line:
                    f = Path(line)
                    images.append(f if f.is_absolute() else (p.parent / f).resolve())
    return images


def load_dataset(data_yaml: Path) -> tuple[list[str], dict[str, list[Path]]]:
    """Return (class names, {split: [image paths]}) for a YOLO data.yaml."""
    data_yaml = Path(data_yaml)
    data = yaml.safe_load(data_yaml.read_text())
    root = Path(data.get("path") or data_yaml.parent)
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve()
        if not root.exists():
            root = data_yaml.parent.resolve()
    splits = {s: _images_from(data[s], root) for s in SPLITS if data.get(s)}
    return load_names(data), splits
