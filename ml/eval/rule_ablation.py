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
from stats import bootstrap_ci, fmt_ci, fmt_p, paired_bootstrap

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


def replay_clips(cache: dict, window: int, min_hits: int, min_conf: float) -> list[dict]:
    """Replay one rule over every cached clip. Returns per-clip counts so results can be bootstrapped by clip."""
    from app.ml.detector import Detection
    from app.ml.rules import RuleEngine, RuleSettings
    from app.ml.runner import assign_zones
    from app.ml.video import whole_frame_zone

    zone = whole_frame_zone(["helmet", "vest"])
    out = []
    for clip in cache["clips"]:
        engine = RuleEngine(RuleSettings(window=window, min_hits=min_hits, cooldown_s=60, min_confidence=min_conf))
        alerts = correct = dup = 0
        delays: list[float] = []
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
        out.append(
            {"alerts": alerts, "correct": correct, "dup": dup, "gt": len(clip["gt"]), "found": len(found), "delays": delays}
        )
    return out


def precision(clips: list[dict]) -> float | None:
    a = sum(c["alerts"] for c in clips)
    return sum(c["correct"] for c in clips) / a if a else None


def recall(clips: list[dict]) -> float | None:
    g = sum(c["gt"] for c in clips)
    return sum(c["found"] for c in clips) / g if g else None


def wrong_per_hour(clips: list[dict]) -> float:
    wrong = sum(c["alerts"] - c["correct"] - c["dup"] for c in clips)
    return wrong / (len(clips) * FRAMES / FPS / 3600)


def summarise(clips: list[dict]) -> dict:
    alerts = sum(c["alerts"] for c in clips)
    correct = sum(c["correct"] for c in clips)
    dup = sum(c["dup"] for c in clips)
    delays = [d for c in clips for d in c["delays"]]
    hours = len(clips) * FRAMES / FPS / 3600
    p, r = precision(clips), recall(clips)
    return {
        "alerts": alerts,
        "alerts_per_hour": round(alerts / hours),
        "correct": correct,
        "duplicates": dup,
        "wrong": alerts - correct - dup,
        "precision": round(p, 3) if p is not None else None,
        "recall": round(r, 3) if r is not None else None,
        "median_time_to_alert_s": round(float(np.median(delays)), 2) if delays else None,
        "precision_ci95": [round(v, 3) for v in bootstrap_ci(clips, precision)],
        "recall_ci95": [round(v, 3) for v in bootstrap_ci(clips, recall)],
        "wrong_per_hour": round(wrong_per_hour(clips), 1),
        "wrong_per_hour_ci95": [round(v, 1) for v in bootstrap_ci(clips, wrong_per_hour)],
    }


def replay(cache: dict, window: int, min_hits: int, min_conf: float) -> dict:
    return summarise(replay_clips(cache, window, min_hits, min_conf))


def load_or_detect(dataset: Path, weights: str, seed: int, reuse: bool) -> dict:
    path = CACHE if seed == 7 else CACHE.with_name(f"{CACHE.stem}-seed{seed}.json")
    if reuse and path.exists():
        return json.loads(path.read_text())
    cache = detect_all(dataset, weights, seed)
    path.write_text(json.dumps(cache))
    return cache


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--seed", type=int, default=7, help="noise seed of the main table")
    ap.add_argument("--extra-seeds", type=int, nargs="*", default=[8, 9], help="re-simulate the noise with these seeds as well")
    ap.add_argument("--reuse-cache", action="store_true", help="skip detection and replay the cached detections")
    args = ap.parse_args()

    cache = load_or_detect(args.dataset, args.weights, args.seed, args.reuse_cache)

    rows, results, per_clip = [], [], {}
    for label, window, hits, conf in CONFIGS:
        clips_out = replay_clips(cache, window, hits, conf)
        per_clip[label] = clips_out
        r = summarise(clips_out)
        results.append({"config": label, "window": window, "min_hits": hits, "min_confidence": conf, **r})
        rows.append(
            [
                label,
                r["alerts"],
                f"{r['alerts_per_hour']:,}",
                r["correct"],
                r["duplicates"],
                r["wrong"],
                fmt_ci(r["precision"], r["precision_ci95"]),
                fmt_ci(r["recall"], r["recall_ci95"]),
                f"{r['wrong_per_hour']:.0f} [{r['wrong_per_hour_ci95'][0]:.0f}, {r['wrong_per_hour_ci95'][1]:.0f}]",
                r["median_time_to_alert_s"],
            ]
        )

    # Paired comparison on the same clips: the default rule against alerting on one sighting.
    base, default = per_clip[CONFIGS[1][0]], per_clip[CONFIGS[4][0]]
    tests = []
    for metric, fn in (("Precision", precision), ("Recall", recall), ("Wrong alerts / hour", wrong_per_hour)):
        d, lo, hi, pv = paired_bootstrap(default, base, fn)
        tests.append({"metric": metric, "difference": round(d, 3), "ci95": [round(lo, 3), round(hi, 3)], "p": pv})

    def f(t: dict, v: float) -> str:
        return f"{v:+.0f}" if t["metric"].startswith("Wrong") else f"{v:+.3f}"

    test_rows = [
        [t["metric"], f(t, t["difference"]), f"[{f(t, t['ci95'][0])}, {f(t, t['ci95'][1])}]", fmt_p(t["p"])] for t in tests
    ]

    # Robustness to the simulated noise itself: the same images, re-noised with other seeds.
    seed_runs = {args.seed: {r["config"]: r for r in results}}
    for sd in args.extra_seeds:
        c = load_or_detect(args.dataset, args.weights, sd, args.reuse_cache)
        seed_runs[sd] = {label: replay(c, w, h, cf) for label, w, h, cf in CONFIGS}
    seeds = list(seed_runs)
    seed_rows = []
    for label, *_ in CONFIGS:
        ps = [seed_runs[sd][label]["precision"] for sd in seeds]
        rs = [seed_runs[sd][label]["recall"] for sd in seeds]
        ws = [seed_runs[sd][label]["wrong"] for sd in seeds]
        seed_rows.append(
            [label, " / ".join(f"{v:.3f}" for v in ps), " / ".join(f"{v:.3f}" for v in rs), " / ".join(str(v) for v in ws)]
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
                    "Precision [95% CI]",
                    "Recall [95% CI]",
                    "Wrong / hour [95% CI]",
                    "Median time to alert (s)",
                ],
                rows,
            ),
            "95% CI: percentile bootstrap over clips (2,000 resamples), so one clip's alerts move together.",
            "## Default rule against single-frame alerting (paired, same clips)",
            "Difference = 6 of 10 frames minus single frame at conf >= 0.45, bootstrapped over the same clips.",
            md_table(["Metric", "Difference", "95% CI", "p (two-sided)"], test_rows),
            f"## Noise seeds {', '.join(str(x) for x in seeds)}",
            "Same images and detector, camera noise re-simulated with each seed. Values per seed, in that order.",
            md_table(["Rule", "Precision", "Recall", "Wrong alerts"], seed_rows),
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
            "paired_default_vs_single_frame": tests,
            "seeds": {str(sd): seed_runs[sd] for sd in seeds},
        },
        table,
    )


if __name__ == "__main__":
    main()
