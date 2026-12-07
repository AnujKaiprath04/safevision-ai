"""Turn officers' false-positive feedback into a YOLO retraining set.

Each incident keeps the clean frame and every detection the model made in it. When an officer marks
the incident a false positive, the frame becomes a "hard negative" training image:

* labels are the model's own detections at or above `min_conf` (pseudo-labels), so the people,
  helmets and vests it got right stay labelled;
* the false-positive box is dropped, together with any same-class box overlapping it, so in training
  that region is background for that class.

Pseudo-labels are only as good as the model: objects it missed in that frame stay unlabelled and
teach it to keep missing them. That is why the before/after evaluation (ml/eval/feedback_loop.py)
checks recall as well as false alarms, against a control fine-tuned without the feedback.

Pure functions (no I/O) except `write_set`, so the rules are unit-tested.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable, Iterable
from typing import Any

# The 12 Construction-PPE classes of the shipped weights, in model order (ml/weights/models.json has them per model).
DEFAULT_NAMES = [
    "helmet",
    "gloves",
    "vest",
    "boots",
    "goggles",
    "Person",
    "no_helmet",
    "no_goggle",
    "no_gloves",
    "no_boots",
    "forklift",
    "no_vest",
]
PSEUDO_LABEL_CONF = 0.35
SAME_OBJECT_IOU = 0.5


def iou(a: Iterable[float], b: Iterable[float]) -> float:
    a, b = list(a), list(b)
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def yolo_labels(
    detections: list[dict[str, Any]],
    false_class: str,
    false_box: list[float],
    names: list[str],
    min_conf: float = PSEUDO_LABEL_CONF,
) -> tuple[list[str], int]:
    """YOLO label lines for a false-positive frame, and how many boxes were removed as the false positive."""
    index = {n: i for i, n in enumerate(names)}
    lines, removed = [], 0
    for d in detections:
        cls, box = d["class_name"], [min(max(v, 0.0), 1.0) for v in d["bbox"]]
        if cls == false_class and iou(box, false_box) >= SAME_OBJECT_IOU:
            removed += 1
            continue
        if d["confidence"] < min_conf or cls not in index:
            continue
        w, h = box[2] - box[0], box[3] - box[1]
        if w <= 0 or h <= 0:
            continue
        lines.append(f"{index[cls]} {(box[0] + box[2]) / 2:.6f} {(box[1] + box[3]) / 2:.6f} {w:.6f} {h:.6f}")
    return lines, removed


def write_set(
    rows: list[dict[str, Any]],
    read_frame: Callable[[str], bytes | None],
    names_for: Callable[[str | None], list[str] | None],
    min_conf: float = PSEUDO_LABEL_CONF,
) -> tuple[bytes, dict[str, Any]]:
    """A zip with images/train, labels/train, feedback.yaml and manifest.jsonl. Returns (zip bytes, summary)."""
    buf = io.BytesIO()
    summary: dict[str, Any] = {"examples": 0, "skipped_no_frame": 0, "skipped_unknown_model": 0, "by_violation": {}}
    names_used: list[str] | None = None
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        manifest = []
        for r in rows:
            names = names_for(r.get("model_version"))
            if names is None or (names_used is not None and names != names_used):
                summary["skipped_unknown_model"] += 1
                continue
            frame = read_frame(r["frame_key"]) if r.get("frame_key") else None
            if frame is None:
                summary["skipped_no_frame"] += 1
                continue
            names_used = names
            lines, removed = yolo_labels(r.get("frame_detections") or [], r["violation"], r["bbox"], names, min_conf)
            stem = f"fp_{r['incident_id']}"
            z.writestr(f"images/train/{stem}.jpg", frame)
            z.writestr(f"labels/train/{stem}.txt", "".join(x + "\n" for x in lines))
            manifest.append(
                {
                    "image": f"images/train/{stem}.jpg",
                    "incident_id": str(r["incident_id"]),
                    "violation": r["violation"],
                    "model_version": r.get("model_version"),
                    "note": r.get("note"),
                    "labels": len(lines),
                    "removed": removed,
                }
            )
            summary["examples"] += 1
            summary["by_violation"][r["violation"]] = summary["by_violation"].get(r["violation"], 0) + 1
        names_used = names_used or DEFAULT_NAMES
        yaml = "# Hard negatives from officers' false-positive feedback (SafeVision AI)\npath: .\ntrain: images/train\nnames:\n"
        yaml += "".join(f"  {i}: {n}\n" for i, n in enumerate(names_used))
        z.writestr("feedback.yaml", yaml)
        z.writestr("manifest.jsonl", "".join(json.dumps(m) + "\n" for m in manifest))
        summary["names"] = names_used
        summary["pseudo_label_confidence"] = min_conf
        z.writestr("summary.json", json.dumps(summary, indent=2) + "\n")
    return buf.getvalue(), summary
