"""The temporal rule on REAL footage: how many alerts are right, how many events are caught, how fast.

    python ml/eval/real_footage.py --videos data/site-footage --labels data/site-footage/labels.csv
    python ml/eval/real_footage.py --videos ... --labels ... --reuse-cache     # re-score without re-detecting

The simulated-clip ablation (rule_ablation.py) knows box-level ground truth but its "video" is a still photo with
noise. This script measures the same rule configurations on real video, with event-level ground truth that a
person can label by watching the clip (docs/real-footage-test.md explains how to record and label).

labels.csv, one row per violation EVENT (a stretch of time in which one person visibly breaks one rule):

    video,start_s,end_s,violation,note
    gate-01.mp4,12.0,31.5,no_helmet,man in grey hoodie carrying helmet
    gate-01.mp4,40.0,58.0,no_vest,
    aisle-03.mp4,,,,                       <- a clip with no violations (every alert in it is a false alarm)

violation is no_helmet or no_vest (what the Construction-PPE model detects). Every video in --videos must appear
at least once, so a clip with no row is never silently ignored.

Pipeline: each video is sampled at 5 frames/s, as the vision worker does, and the app's detector wrapper
(YOLO + ByteTrack) runs on every sampled frame. Detections are cached, then every rule configuration is replayed
with the app's own RuleEngine over the same detections; the whole frame is one zone needing helmet and vest.

Scoring, per video:
  * An alert is CORRECT if it fires inside an unmatched event of the same violation (from start_s to end_s plus
    a grace period, default 2 s, for the persistence window). The first alert of an event matches it.
  * A further alert inside an already-matched event is a DUPLICATE (tracker ID switch, or the cooldown ran out).
  * Any other alert is a FALSE ALERT.
  * Recall = events with a correct alert / events. Time to alert = alert time - event start.
95 % intervals: percentile bootstrap over videos (alerts in one video are not independent).

Writes research/metrics/real-footage/{results.json,RESULTS.md}.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from common import environment, md_table, write
from stats import bootstrap_ci, fmt_ci

FPS = 5
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"}
VIOLATIONS = {"no_helmet", "no_vest"}
# Same rule configurations as the simulated ablation, so the two tables line up row by row.
CONFIGS = [
    ("Single frame, conf >= 0.25", 1, 1, 0.25),
    ("Single frame, conf >= 0.45", 1, 1, 0.45),
    ("2 of 3 frames", 3, 2, 0.45),
    ("3 of 5 frames", 5, 3, 0.45),
    ("6 of 10 frames (default)", 10, 6, 0.45),
    ("8 of 10 frames", 10, 8, 0.45),
]


@dataclass
class Event:
    video: str
    start: float
    end: float
    violation: str


def read_labels(path: Path, videos: list[str]) -> dict[str, list[Event]]:
    """Events per video. Raises on unknown videos, bad times or unsupported violations, and on unlabelled videos."""
    out: dict[str, list[Event]] = {}
    with open(path, newline="") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            v = (row.get("video") or "").strip()
            if not v:
                continue
            if v not in videos:
                raise ValueError(f"{path.name} line {n}: video {v!r} is not in the videos folder")
            out.setdefault(v, [])
            if not (row.get("violation") or "").strip():
                continue  # a clip with no violations
            viol = row["violation"].strip()
            if viol not in VIOLATIONS:
                raise ValueError(f"{path.name} line {n}: violation must be one of {sorted(VIOLATIONS)}, not {viol!r}")
            start, end = float(row["start_s"]), float(row["end_s"])
            if end <= start or start < 0:
                raise ValueError(f"{path.name} line {n}: need 0 <= start_s < end_s")
            out[v].append(Event(v, start, end, viol))
    missing = [v for v in videos if v not in out]
    if missing:
        raise ValueError(f"no row in {path.name} for: {', '.join(missing)} (add 'name,,,,' for a clip with no violations)")
    return out


def score_video(alerts: list[tuple[float, str]], events: list[Event], grace: float = 2.0) -> dict:
    """alerts: (time_s, violation), in time order. Pure function, so it is unit-tested without a model."""
    matched: set[int] = set()
    correct = dup = false = 0
    delays: list[float] = []
    for t, viol in alerts:
        inside = [i for i, e in enumerate(events) if e.violation == viol and e.start <= t <= e.end + grace]
        fresh = [i for i in inside if i not in matched]
        if fresh:
            i = min(fresh, key=lambda k: events[k].start)
            matched.add(i)
            correct += 1
            delays.append(max(0.0, t - events[i].start))
        elif inside:
            dup += 1
        else:
            false += 1
    return {
        "alerts": len(alerts),
        "correct": correct,
        "dup": dup,
        "false": false,
        "events": len(events),
        "found": len(matched),
        "delays": delays,
    }


def detect_video(path: Path, weights: str) -> dict:
    import cv2
    from app.ml.detector import Detector

    det = Detector(weights, weights, conf=0.25, imgsz=640)  # fresh tracker per video
    cap = cv2.VideoCapture(str(path))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(src_fps / FPS))
    frames, idx = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            from app.ml import annotate

            frame = annotate.resize_max(frame)
            dets = det(frame)
            frames.append(
                {"t": round(idx / src_fps, 3), "dets": [[d.class_name, d.confidence, list(d.bbox), d.track_id] for d in dets]}
            )
        idx += 1
    cap.release()
    return {"video": path.name, "source_fps": src_fps, "duration_s": round(idx / src_fps, 2), "frames": frames}


def replay(cache: dict, window: int, min_hits: int, min_conf: float) -> list[tuple[float, str]]:
    from app.ml.detector import Detection
    from app.ml.rules import RuleEngine, RuleSettings
    from app.ml.runner import assign_zones
    from app.ml.video import whole_frame_zone

    zone = whole_frame_zone(["helmet", "vest"])
    engine = RuleEngine(RuleSettings(window=window, min_hits=min_hits, cooldown_s=60, min_confidence=min_conf))
    out = []
    for fr in cache["frames"]:
        dets = [Detection(c, conf, tuple(b), tid) for c, conf, b, tid in fr["dets"]]
        assign_zones(dets, [zone])
        new, _ = engine.update(fr["t"], dets, [zone])
        out += [(fr["t"], a.violation) for a in new if a.rule == "missing_ppe"]
    return out


def precision(vs: list[dict]) -> float | None:
    a = sum(v["alerts"] for v in vs)
    return sum(v["correct"] for v in vs) / a if a else None


def recall(vs: list[dict]) -> float | None:
    e = sum(v["events"] for v in vs)
    return sum(v["found"] for v in vs) / e if e else None


def false_per_hour(vs: list[dict]) -> float | None:
    h = sum(v["duration_s"] for v in vs) / 3600
    return sum(v["false"] for v in vs) / h if h else None


def summarise(per_video: list[dict]) -> dict:
    delays = [d for v in per_video for d in v["delays"]]
    p, r, f = precision(per_video), recall(per_video), false_per_hour(per_video)
    return {
        "alerts": sum(v["alerts"] for v in per_video),
        "correct": sum(v["correct"] for v in per_video),
        "duplicates": sum(v["dup"] for v in per_video),
        "false": sum(v["false"] for v in per_video),
        "precision": None if p is None else round(p, 3),
        "precision_ci95": [round(x, 3) for x in bootstrap_ci(per_video, precision)],
        "recall": None if r is None else round(r, 3),
        "recall_ci95": [round(x, 3) for x in bootstrap_ci(per_video, recall)],
        "false_per_hour": None if f is None else round(f, 1),
        "false_per_hour_ci95": [round(x, 1) for x in bootstrap_ci(per_video, false_per_hour)],
        "median_time_to_alert_s": round(statistics.median(delays), 1) if delays else None,
    }


def main() -> None:
    from common import ROOT

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--grace", type=float, default=2.0, help="seconds after an event's end that still count")
    ap.add_argument("--cache", type=Path, default=Path("/tmp/safevision-real-footage-cache"))
    ap.add_argument("--reuse-cache", action="store_true")
    args = ap.parse_args()

    videos = sorted(p.name for p in args.videos.iterdir() if p.suffix.lower() in VIDEO_EXT)
    if not videos:
        raise SystemExit(f"no videos in {args.videos}")
    labels = read_labels(args.labels, videos)
    args.cache.mkdir(parents=True, exist_ok=True)
    caches = {}
    t0 = time.monotonic()
    for i, v in enumerate(videos):
        cp = args.cache / f"{Path(v).stem}.{Path(args.weights).stem}.json"
        if args.reuse_cache and cp.exists():
            caches[v] = json.loads(cp.read_text())
        else:
            caches[v] = detect_video(args.videos / v, args.weights)
            cp.write_text(json.dumps(caches[v]))
        print(f"  {i + 1}/{len(videos)} {v}: {caches[v]['duration_s']:.0f} s, {time.monotonic() - t0:.0f} s elapsed")

    results, rows = [], []
    for label, window, hits, conf in CONFIGS:
        per_video = []
        for v in videos:
            s = score_video(replay(caches[v], window, hits, conf), labels[v], args.grace)
            per_video.append({"video": v, "duration_s": caches[v]["duration_s"], **s})
        r = summarise(per_video)
        results.append({"config": label, "window": window, "min_hits": hits, "min_confidence": conf, **r, "per_video": per_video})
        fph = (
            ""
            if r["false_per_hour"] is None
            else f"{r['false_per_hour']:.0f} [{r['false_per_hour_ci95'][0]:.0f}, {r['false_per_hour_ci95'][1]:.0f}]"
        )
        rows.append(
            [
                label,
                r["alerts"],
                r["correct"],
                r["duplicates"],
                r["false"],
                fmt_ci(r["precision"], r["precision_ci95"]) if r["precision"] is not None else "",
                fmt_ci(r["recall"], r["recall_ci95"]) if r["recall"] is not None else "",
                fph,
                r["median_time_to_alert_s"],
            ]
        )
    minutes = sum(c["duration_s"] for c in caches.values()) / 60
    n_events = sum(len(e) for e in labels.values())
    clean = sum(1 for e in labels.values() if not e)
    table = "\n\n".join(
        [
            "# Temporal rule on real footage",
            f"{len(videos)} videos, {minutes:.1f} min in all ({clean} with no violation), {n_events} labelled violation "
            f"events. Sampled at {FPS} frames/s; detector {Path(args.weights).name} + ByteTrack; whole frame = one "
            f"zone needing helmet and vest. Grace period {args.grace:g} s.",
            md_table(
                [
                    "Rule",
                    "Alerts",
                    "Correct",
                    "Duplicate",
                    "False",
                    "Precision [95% CI]",
                    "Event recall [95% CI]",
                    "False alerts / hour [95% CI]",
                    "Median time to alert (s)",
                ],
                rows,
            ),
            "95% CI: percentile bootstrap over videos. Correct = first alert inside a labelled event of the same "
            "violation; Duplicate = a later alert inside an already-caught event; False = any other alert.",
        ]
    )
    write(
        "real-footage",
        {
            "environment": environment(),
            "videos": videos,
            "minutes": round(minutes, 2),
            "events": n_events,
            "weights": Path(args.weights).name,
            "grace_s": args.grace,
            "results": results,
        },
        table,
    )


if __name__ == "__main__":
    main()
