"""Does the temporal rule cut false alerts? Alerts per hour and alert precision, with and without persistence.

    python ml/eval/rule_ablation.py --dataset <construction-ppe dir> --weights ml/weights/ppe-yolov8n.pt

Method (SIMULATED clips, stated as such in the results):
  Every validation image that shows at least one person becomes a 6-second clip at 5 frames/s. Each frame is
  the image with fresh camera-style noise: a small shift and zoom (up to 2 % / 3 %), brightness change (up to
  15 %), sensor noise and JPEG re-compression. This makes the detector flicker from frame to frame the way it
  does on real CCTV, while the ground-truth boxes stay known (they are moved with the same shift and zoom).

  The app's own detector wrapper (YOLO + ByteTrack) runs once per frame and its detections are cached. Each rule
  configuration is then replayed over the same detections with the app's own RuleEngine, so the configurations
  differ only in the rule. The whole frame is one zone that needs a helmet and a vest, as in video analysis.

  An alert is correct if its evidence box overlaps a ground-truth box of the same violation (IoU >= 0.3) in that
  frame. A second alert for a ground-truth box that already has one is a duplicate. Recall counts the
  ground-truth violation boxes that got at least one correct alert.

Writes research/metrics/rule-ablation/{results.json,RESULTS.md}.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
from common import ROOT, VIOLATIONS, environment, iou, load_val, md_table, write

FPS = 5
FRAMES = 30  # 6 s per clip
MATCH_IOU = 0.3
CACHE = Path("/tmp/safevision-rule-ablation-cache.json")

# (label, window frames, sightings needed, min confidence). The 1-of-1 rows are "alert on every detection".
CONFIGS = [
    ("Single frame, conf >= 0.25", 1, 1, 0.25),
    ("Single frame, conf >= 0.45", 1, 1, 0.45),
    ("2 of 3 frames", 3, 2, 0.45),
    ("3 of 5 frames", 5, 3, 0.45),
    ("6 of 10 frames (default)", 10, 6, 0.45),
    ("8 of 10 frames", 10, 8, 0.45),
]


def jitter(img: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, tuple[float, float, float]]:
    """Camera-style noise. Returns the frame and (scale, dx, dy) to move normalised boxes the same way."""
    h, w = img.shape[:2]
    s = float(rng.uniform(0.97, 1.03))
    dx, dy = (float(v) for v in rng.uniform(-0.02, 0.02, size=2))
    m = np.array([[s, 0, (1 - s) * w / 2 + dx * w], [0, s, (1 - s) * h / 2 + dy * h]], dtype=np.float32)
    out = cv2.warpAffine(img, m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    out = cv2.convertScaleAbs(out, alpha=float(rng.uniform(0.85, 1.15)), beta=float(rng.uniform(-10, 10)))
    noise = rng.normal(0, 5, out.shape).astype(np.int16)
    out = np.clip(out.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(50, 91))])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR), (s, dx, dy)


def move(box: tuple, t: tuple[float, float, float]) -> tuple:
    s, dx, dy = t
    f = lambda v, d: (v - 0.5) * s + 0.5 + d  # noqa: E731
    return (f(box[0], dx), f(box[1], dy), f(box[2], dx), f(box[3], dy))


def detect_all(dataset: Path, weights: str, seed: int) -> dict:
    from app.ml.detector import Detector

    samples = [s for s in load_val(dataset) if any(g.cls == "Person" for g in s.gt)]
    clips = []
    started = time.monotonic()
    for i, smp in enumerate(samples):
        det = Detector(weights, weights, conf=0.25, imgsz=640)  # fresh tracker per clip
        rng = np.random.default_rng(seed + i)
        img = cv2.imread(str(smp.image))
        frames = []
        for _ in range(FRAMES):
            frame, t = jitter(img, rng)
            dets = det(frame)
            frames.append({"t": t, "dets": [[d.class_name, d.confidence, list(d.bbox), d.track_id] for d in dets]})
        clips.append(
            {
                "image": smp.image.name,
                "gt": [[g.cls, list(g.box)] for g in smp.gt if g.cls in VIOLATIONS],
                "frames": frames,
            }
        )
        if i % 20 == 0:
            print(f"  {i + 1}/{len(samples)} clips, {time.monotonic() - started:.0f} s")
    return {"weights": Path(weights).name, "seed": seed, "clips": clips}


def replay(cache: dict, window: int, min_hits: int, min_conf: float) -> dict:
    from app.ml.detector import Detection
    from app.ml.rules import RuleEngine, RuleSettings
    from app.ml.runner import assign_zones
    from app.ml.video import whole_frame_zone

    zone = whole_frame_zone(["helmet", "vest"])
    alerts = correct = dup = 0
    gt_total = gt_found = 0
    delays: list[float] = []
    for clip in cache["clips"]:
        engine = RuleEngine(RuleSettings(window=window, min_hits=min_hits, cooldown_s=60, min_confidence=min_conf))
        gt_total += len(clip["gt"])
        found: set[int] = set()
        for n, fr in enumerate(clip["frames"]):
            dets = [Detection(c, conf, tuple(b), tid) for c, conf, b, tid in fr["dets"]]
            assign_zones(dets, [zone])
            new, _ = engine.update(n / FPS, dets, [zone])
            for a in new:
                if a.rule != "missing_ppe":
                    continue
                alerts += 1
                best, best_iou = None, 0.0
                for gi, (cls, box) in enumerate(clip["gt"]):
                    if cls != a.violation:
                        continue
                    o = iou(a.evidence.bbox, move(tuple(box), fr["t"]))
                    if o > best_iou:
                        best, best_iou = gi, o
                if best is not None and best_iou >= MATCH_IOU:
                    if best in found:
                        dup += 1
                    else:
                        found.add(best)
                        correct += 1
                        delays.append(n / FPS)
        gt_found += len(found)
    hours = len(cache["clips"]) * FRAMES / FPS / 3600
    return {
        "alerts": alerts,
        "alerts_per_hour": round(alerts / hours),
        "correct": correct,
        "duplicates": dup,
        "wrong": alerts - correct - dup,
        "precision": round(correct / alerts, 3) if alerts else None,
        "recall": round(gt_found / gt_total, 3) if gt_total else None,
        "median_time_to_alert_s": round(float(np.median(delays)), 2) if delays else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reuse-cache", action="store_true", help="skip detection and replay the cached detections")
    args = ap.parse_args()

    if args.reuse_cache and CACHE.exists():
        cache = json.loads(CACHE.read_text())
    else:
        cache = detect_all(args.dataset, args.weights, args.seed)
        CACHE.write_text(json.dumps(cache))

    rows, results = [], []
    for label, window, hits, conf in CONFIGS:
        r = replay(cache, window, hits, conf)
        results.append({"config": label, "window": window, "min_hits": hits, "min_confidence": conf, **r})
        rows.append(
            [
                label,
                r["alerts"],
                f"{r['alerts_per_hour']:,}",
                r["correct"],
                r["duplicates"],
                r["wrong"],
                r["precision"],
                r["recall"],
                r["median_time_to_alert_s"],
            ]
        )
    clips = len(cache["clips"])
    gt = sum(len(c["gt"]) for c in cache["clips"])
    table = "\n\n".join(
        [
            "# Temporal rule ablation (simulated clips)",
            f"{clips} clips of {FRAMES / FPS:.0f} s at {FPS} frames/s, one per validation image with a person "
            f"({clips * FRAMES / FPS / 60:.0f} min in all), {gt} ground-truth no_helmet / no_vest boxes. "
            f"Detector: {cache['weights']}, ByteTrack. Frames carry simulated camera noise (shift, zoom, brightness, "
            "sensor noise, JPEG). Alerts per hour are scaled from the simulated minutes.",
            md_table(
                [
                    "Rule",
                    "Alerts",
                    "Alerts / hour",
                    "Correct",
                    "Duplicate",
                    "Wrong",
                    "Precision",
                    "Recall",
                    "Median time to alert (s)",
                ],
                rows,
            ),
            "Correct = evidence box matches a ground-truth violation (IoU >= 0.3). Duplicate = another alert for a "
            "violation that already had one (usually a tracker ID switch). Wrong = no matching ground truth. Every row keeps "
            "ByteTrack and the 60 s cooldown per subject, so 'single frame' means one sighting is enough to alert, "
            "not one alert per frame.",
        ]
    )
    write(
        "rule-ablation",
        {
            "environment": environment(),
            "clips": clips,
            "gt_boxes": gt,
            "frames_per_clip": FRAMES,
            "fps": FPS,
            "match_iou": MATCH_IOU,
            "weights": cache["weights"],
            "results": results,
        },
        table,
    )


if __name__ == "__main__":
    main()
