"""How fast is the whole live pipeline, per frame? Detector, tracker, zones, rules and the annotated stream.

    python ml/eval/benchmark.py                       # every .pt in ml/weights, on the demo video
    python ml/eval/benchmark.py --imgsz 640 480 --frames 300
    python ml/eval/benchmark.py --weights a.pt b.pt c.pt --rounds 3 --name benchmark-same-runner

With --rounds R the whole list is timed R times, interleaved (a, b, c, a, b, c, ...), so a slow spell on a
shared machine hits every model alike; the table pools all rounds and shows the spread of the per-round medians.

Times each stage of the vision worker's loop (backend/app/ml/runner.py) on the demo video:
read -> resize -> YOLO + ByteTrack -> zone assignment -> rule engine -> draw boxes -> JPEG encode.
The first 10 frames are warm-up and not counted. Reports median and 95th-percentile milliseconds per stage,
end-to-end frames per second, and how many 5 frames/s camera streams one process could keep up with
(the vision worker samples each camera at 5 frames/s).

Writes research/metrics/<name>/{results.json,RESULTS.md} (default name: benchmark).
"""

from __future__ import annotations

import argparse
import statistics
import time
from pathlib import Path

import cv2
import numpy as np
from common import ROOT, environment, md_table, write

WARMUP = 10
STREAM_FPS = 5


def pct(values: list[float], q: float) -> float:
    return float(np.percentile(values, q)) if values else 0.0


def run(weights: Path, video: Path, imgsz: int, frames: int) -> dict:
    from app.ml import annotate
    from app.ml.detector import Detector
    from app.ml.rules import RuleEngine, RuleSettings
    from app.ml.runner import assign_zones
    from app.ml.video import whole_frame_zone

    det = Detector(str(weights), str(weights), conf=0.25, imgsz=imgsz)
    zone = whole_frame_zone(["helmet", "vest"])
    engine = RuleEngine(RuleSettings(window=10, min_hits=6, min_confidence=0.45))
    cap = cv2.VideoCapture(str(video))
    stages: dict[str, list[float]] = {k: [] for k in ("read", "detect_track", "zones_rules", "annotate_encode", "total")}
    n = 0
    while n < frames + WARMUP:
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
        frame = annotate.resize_max(frame)
        t1 = time.perf_counter()
        dets = det(frame)
        t2 = time.perf_counter()
        assign_zones(dets, [zone])
        engine.update(n / STREAM_FPS, dets, [zone])
        t3 = time.perf_counter()
        annotate.draw_zones(frame, [zone])
        annotate.draw_detections(frame, dets)
        annotate.encode_jpeg(frame)
        t4 = time.perf_counter()
        if n >= WARMUP:
            for k, v in zip(stages, (t1 - t0, t2 - t1, t3 - t2, t4 - t3, t4 - t0), strict=True):
                stages[k].append(v * 1000)
        n += 1
    cap.release()
    return {"weights": weights.name, "imgsz": imgsz, "stages": stages}


def summarise(raw: list[dict], frames: int) -> dict:
    """Pool the stage timings of every round of one (weights, imgsz) pair."""
    stages = {k: [v for r in raw for v in r["stages"][k]] for k in raw[0]["stages"]}
    weights, imgsz = raw[0]["weights"], raw[0]["imgsz"]
    median_total = statistics.median(stages["total"])
    per_round = [round(statistics.median(r["stages"]["total"]), 1) for r in raw]
    return {
        "weights": weights,
        "imgsz": imgsz,
        "frames": frames,
        "rounds": len(raw),
        "round_medians_ms": per_round,
        "ms": {k: {"median": round(statistics.median(v), 1), "p95": round(pct(v, 95), 1)} for k, v in stages.items()},
        "fps": round(1000 / median_total, 1),
        "streams_at_5fps": int((1000 / median_total) // STREAM_FPS),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", nargs="*", type=Path, default=sorted((ROOT / "ml/weights").glob("*.pt")))
    ap.add_argument("--video", type=Path, default=ROOT / "backend/demo/demo-site.mp4")
    ap.add_argument("--imgsz", nargs="*", type=int, default=[640])
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--rounds", type=int, default=1, help="time the whole list this many times, interleaved")
    ap.add_argument("--name", default="benchmark", help="output folder under research/metrics/")
    args = ap.parse_args()

    env = environment()
    pairs = [(w, s) for w in args.weights for s in args.imgsz]
    raw: dict[tuple, list[dict]] = {p: [] for p in pairs}
    for _ in range(args.rounds):
        for w, s in pairs:
            raw[(w, s)].append(run(w, args.video, s, args.frames))
    results = [summarise(raw[p], args.frames) for p in pairs]
    rows = [
        [
            r["weights"],
            r["imgsz"],
            r["ms"]["detect_track"]["median"],
            r["ms"]["zones_rules"]["median"],
            r["ms"]["annotate_encode"]["median"],
            f"{r['ms']['total']['median']} / {r['ms']['total']['p95']}",
            r["fps"],
            r["streams_at_5fps"],
        ]
        + ([f"{min(r['round_medians_ms'])}–{max(r['round_medians_ms'])}"] if args.rounds > 1 else [])
        for r in results
    ]
    table = "\n\n".join(
        [
            "# Live pipeline speed" + (" (all weights on one machine)" if args.name != "benchmark" else ""),
            f"{env['device'].upper()}: {env['cpu']}, {env['threads']} threads, torch {env['torch']}. Demo video "
            f"(960×540), {args.frames} timed frames after {WARMUP} warm-up frames"
            + (f", {args.rounds} interleaved rounds pooled" if args.rounds > 1 else "")
            + ". Milliseconds per frame (median).",
            md_table(
                [
                    "Weights",
                    "Input size",
                    "YOLO + ByteTrack",
                    "Zones + rules",
                    "Draw + JPEG",
                    "Total (median / p95)",
                    "Frames/s",
                    "5 fps cameras per process",
                ]
                + (["Per-round median total"] if args.rounds > 1 else []),
                rows,
            ),
        ]
    )
    write(args.name, {"environment": env, "rounds": args.rounds, "results": results}, table)


if __name__ == "__main__":
    main()
