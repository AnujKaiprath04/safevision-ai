"""Does retraining on officers' false positives cut false alarms? A simulated before/after with a control.

    python ml/eval/feedback_loop.py --dataset <construction-ppe dir> --stage all     (about 2 h on 4 CPU cores)
    stages: collect | train | evaluate | report  (each one reuses the output of the previous ones)

Method (SIMULATED officer feedback, stated as such in the results):
  The 200 Construction-PPE validation images are split by position into a FEEDBACK POOL (even) and a HELD-OUT
  TEST set (odd); the 800 training images stay the training set.

  1. Collect. The pool images are played as 6 s camera clips (the rule ablation's simulated clips, noise seeds
     7, 8 and 9) and alerts are raised with the app's rule engine in a zone that requires helmet, vest, gloves,
     boots and goggles. To gather enough examples the clips run at the most sensitive setting (alert on any
     single sighting at confidence 0.25), as a site would while commissioning. An "oracle officer" marks an
     alert false positive when no labelled box of that class overlaps it (IoU >= 0.3). Each false positive is
     turned into a training example exactly as the app's export does (app.ml.feedback): the frame, labelled
     with the model's own detections at confidence >= 0.35, minus the false box.
  2. Train. Starting from the deployed weights, two arms are fine-tuned with the same recipe and seed
     (ml/training/finetune_feedback.py): CONTROL on the training set only, FEEDBACK on the training set plus the
     false-positive frames (each repeated 3 times). The control separates "learned from feedback" from
     "trained for longer".
  3. Evaluate on the held-out images only, for the deployed model and both arms:
     - detection: per-class AP on the clean held-out images (ultralytics val);
     - alerts: held-out clips (noise seed 7) through the app's default rule (6 of 10 frames, confidence 0.45),
       same five-item zone: precision, recall of labelled violations, wrong alerts per hour, with 95 % bootstrap
       intervals and paired tests by clip.

Writes research/metrics/feedback-loop/{results.json,RESULTS.md}. Work files go to /tmp/safevision-feedback-loop.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from common import ROOT, environment, iou, load_val, md_table, write
from rule_ablation import FPS, FRAMES, MATCH_IOU, jitter, load_or_detect, move
from stats import bootstrap_ci, fmt_ci, fmt_p, paired_bootstrap

sys.path.insert(0, str(ROOT / "ml" / "training"))
from finetune_feedback import finetune  # noqa: E402

WORK = Path("/tmp/safevision-feedback-loop")
ITEMS = ["helmet", "vest", "gloves", "boots", "goggles"]
VIOLATION_OF = {"helmet": "no_helmet", "vest": "no_vest", "gloves": "no_gloves", "boots": "no_boots", "goggles": "no_goggle"}
VIOLATIONS = set(VIOLATION_OF.values())
COLLECT_SEEDS = [7, 8, 9]
COLLECT_RULE = (1, 1, 0.25)  # window, hits, min confidence: alert on every sighting
EVAL_RULE = (10, 6, 0.45)  # the app default
EPOCHS = 10
REPEAT = 3
ARMS = ["deployed", "control", "feedback"]


def split(n: int) -> tuple[list[int], list[int]]:
    return list(range(0, n, 2)), list(range(1, n, 2))


def gt_boxes(dataset: Path) -> dict[str, list[tuple[str, tuple]]]:
    return {s.image.name: [(g.cls, g.box) for g in s.gt] for s in load_val(dataset)}


def replay_alerts(frames: list[dict], rule: tuple[int, int, float]):
    """Yields (frame index, alert) for every new missing-PPE alert in one clip."""
    from app.ml.detector import Detection
    from app.ml.rules import RuleEngine, RuleSettings
    from app.ml.runner import assign_zones
    from app.ml.video import whole_frame_zone

    zone = whole_frame_zone(ITEMS)
    window, hits, conf = rule
    engine = RuleEngine(RuleSettings(window=window, min_hits=hits, cooldown_s=60, min_confidence=conf, near_miss_distance=0))
    for n, fr in enumerate(frames):
        dets = [Detection(c, cf, tuple(b), tid) for c, cf, b, tid in fr["dets"]]
        assign_zones(dets, [zone])
        new, _ = engine.update(n / FPS, dets, [zone])
        for a in new:
            if a.rule == "missing_ppe":
                yield n, a


def matches(alert, gt: list[tuple[str, tuple]], t: tuple) -> int | None:
    best, best_iou = None, 0.0
    for gi, (cls, box) in enumerate(gt):
        if cls != alert.violation:
            continue
        o = iou(alert.evidence.bbox, move(tuple(box), t))
        if o > best_iou:
            best, best_iou = gi, o
    return best if best is not None and best_iou >= MATCH_IOU else None


# ---- 1. collect ---------------------------------------------------------------------------------


def collect(dataset: Path, weights: str) -> dict:
    from app.ml.feedback import DEFAULT_NAMES, yolo_labels

    gt = gt_boxes(dataset)
    images = {s.image.name: s.image for s in load_val(dataset)}
    out = WORK / "feedback"
    if out.exists():
        shutil.rmtree(out)
    (out / "images" / "train").mkdir(parents=True)
    (out / "labels" / "train").mkdir(parents=True)
    manifest = []
    for seed in COLLECT_SEEDS:
        cache = load_or_detect(dataset, weights, seed, reuse=True)
        pool, _ = split(len(cache["clips"]))
        for ci in pool:
            clip = cache["clips"][ci]
            # All false positives per frame: two wrong alerts can come from the same frame.
            false: dict[int, list] = {}
            for n, a in replay_alerts(clip["frames"], COLLECT_RULE):
                if matches(a, gt[clip["image"]], tuple(clip["frames"][n]["t"])) is None:
                    false.setdefault(n, []).append(a)
            for n, alerts in sorted(false.items()):
                fr = clip["frames"][n]
                # Rebuild the exact frame the alerts came from (the noise is seeded per clip).
                rng = np.random.default_rng(seed + ci)
                img = cv2.imread(str(images[clip["image"]]))
                for _ in range(n + 1):
                    frame, t = jitter(img, rng)
                assert np.allclose(t, fr["t"]), "frame reconstruction drifted"
                dets = [{"class_name": c, "confidence": cf, "bbox": b} for c, cf, b, _ in fr["dets"]]
                removed = 0
                for a in alerts[:-1]:  # drop every false box; the last one goes through the app's own function
                    keep = [d for d in dets if not (d["class_name"] == a.violation and iou(d["bbox"], a.evidence.bbox) >= 0.5)]
                    removed += len(dets) - len(keep)
                    dets = keep
                last = alerts[-1]
                lines, r = yolo_labels(dets, last.violation, list(last.evidence.bbox), DEFAULT_NAMES)
                stem = f"fp_s{seed}_c{ci}_f{n}"
                cv2.imwrite(str(out / "images" / "train" / f"{stem}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                (out / "labels" / "train" / f"{stem}.txt").write_text("".join(x + "\n" for x in lines))
                for a in alerts:
                    manifest.append(
                        {
                            "stem": stem,
                            "seed": seed,
                            "clip": ci,
                            "image": clip["image"],
                            "violation": a.violation,
                            "confidence": round(a.confidence, 3),
                            "frame_removed": removed + r,
                            "labels": len(lines),
                        }
                    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    by_v: dict[str, int] = {}
    for m in manifest:
        by_v[m["violation"]] = by_v.get(m["violation"], 0) + 1
    info = {
        "examples": len(manifest),
        "frames": len({m["stem"] for m in manifest}),
        "unique_images": len({m["image"] for m in manifest}),
        "by_violation": by_v,
    }
    print("collected", info)
    return info


# ---- 2. train -----------------------------------------------------------------------------------


def train(dataset: Path, weights: str, seed: int) -> dict[str, str]:
    data_yaml = WORK / "base.yaml"
    data_yaml.write_text(
        f"path: {dataset.resolve()}\ntrain: images/train\nval: images/val\nnames:\n"
        + "".join(f"  {i}: {n}\n" for i, n in enumerate(class_names(weights)))
    )
    out = {}
    for arm, fb in (("control", None), ("feedback", WORK / "feedback")):
        best = WORK / "runs" / f"{arm}-s{seed}" / "weights" / "best.pt"
        if not best.exists():
            started = time.monotonic()
            finetune(weights, data_yaml, fb, f"{arm}-s{seed}", EPOCHS, REPEAT, seed, WORK / "runs")
            print(f"{arm}: {(time.monotonic() - started) / 60:.0f} min")
        out[arm] = str(best)
    return out


def class_names(weights: str) -> list[str]:
    from ultralytics import YOLO

    return list(YOLO(weights).names.values())


# ---- 3. evaluate --------------------------------------------------------------------------------


def detect_heldout(dataset: Path, weights: str, arm: str) -> dict:
    """Held-out clips (noise seed 7) through one model; cached per arm."""
    path = WORK / f"heldout-{arm}.json"
    if path.exists():
        return json.loads(path.read_text())
    from app.ml.detector import Detector

    base = load_or_detect(dataset, str(ROOT / "ml/weights/ppe-yolov8n.pt"), 7, reuse=True)
    _, held = split(len(base["clips"]))
    if arm == "deployed":
        clips = [base["clips"][i] for i in held]
    else:
        images = {s.image.name: s.image for s in load_val(dataset)}
        clips = []
        for i in held:
            clip = base["clips"][i]
            det = Detector(weights, weights, conf=0.25, imgsz=640)
            rng = np.random.default_rng(7 + i)
            img = cv2.imread(str(images[clip["image"]]))
            frames = []
            for _ in range(FRAMES):
                frame, t = jitter(img, rng)
                frames.append({"t": t, "dets": [[d.class_name, d.confidence, list(d.bbox), d.track_id] for d in det(frame)]})
            clips.append({"image": clip["image"], "frames": frames})
    data = {"arm": arm, "clips": clips}
    path.write_text(json.dumps(data))
    return data


def alert_metrics(cache: dict, gt: dict) -> list[dict]:
    out = []
    for clip in cache["clips"]:
        g = [(c, b) for c, b in gt[clip["image"]] if c in VIOLATIONS]
        alerts = correct = dup = 0
        found: set[int] = set()
        for n, a in replay_alerts(clip["frames"], EVAL_RULE):
            alerts += 1
            m = matches(a, g, tuple(clip["frames"][n]["t"]))
            if m is None:
                continue
            if m in found:
                dup += 1
            else:
                found.add(m)
                correct += 1
        out.append({"alerts": alerts, "correct": correct, "dup": dup, "gt": len(g), "found": len(found)})
    return out


def precision(c: list[dict]) -> float | None:
    a = sum(x["alerts"] for x in c)
    return sum(x["correct"] for x in c) / a if a else None


def recall(c: list[dict]) -> float | None:
    g = sum(x["gt"] for x in c)
    return sum(x["found"] for x in c) / g if g else None


def wrong_per_hour(c: list[dict]) -> float:
    return sum(x["alerts"] - x["correct"] - x["dup"] for x in c) / (len(c) * FRAMES / FPS / 3600)


def detection_ap(dataset: Path, weights: str, arm: str) -> dict:
    path = WORK / f"ap-{arm}.json"
    if path.exists():
        return json.loads(path.read_text())
    from ultralytics import YOLO

    samples = load_val(dataset)
    _, held = split(len(samples))
    lst = WORK / "heldout.txt"
    lst.write_text("".join(str(samples[i].image.resolve()) + "\n" for i in held))
    names = class_names(weights)
    cfg = WORK / "heldout.yaml"
    cfg.write_text(f"train: {lst}\nval: {lst}\nnames:\n" + "".join(f"  {i}: {n}\n" for i, n in enumerate(names)))
    r = YOLO(weights).val(
        data=str(cfg),
        imgsz=640,
        batch=16,
        device="cpu",
        plots=False,
        verbose=False,
        project=str(WORK / "val"),
        name=arm,
        exist_ok=True,
    )
    per_class = {names[c]: round(float(r.box.maps[c]), 4) for c in range(len(names))}
    out = {"map50_95": round(float(r.box.map), 4), "map50": round(float(r.box.map50), 4), "per_class_map50_95": per_class}
    path.write_text(json.dumps(out))
    return out


def evaluate(dataset: Path, arms: dict[str, str]) -> dict:
    gt = gt_boxes(dataset)
    res: dict = {"arms": {}, "per_clip": {}}
    for arm, w in arms.items():
        clips = alert_metrics(detect_heldout(dataset, w, arm), gt)
        res["per_clip"][arm] = clips
        ap = detection_ap(dataset, w, arm)
        res["arms"][arm] = {
            "weights": w,
            "alerts": sum(c["alerts"] for c in clips),
            "wrong": sum(c["alerts"] - c["correct"] - c["dup"] for c in clips),
            "precision": precision(clips),
            "precision_ci95": bootstrap_ci(clips, precision),
            "recall": recall(clips),
            "recall_ci95": bootstrap_ci(clips, recall),
            "wrong_per_hour": wrong_per_hour(clips),
            "wrong_per_hour_ci95": bootstrap_ci(clips, wrong_per_hour),
            **ap,
        }
    tests = []
    for a, b in (("feedback", "control"), ("feedback", "deployed"), ("control", "deployed")):
        for metric, fn in (("Precision", precision), ("Recall", recall), ("Wrong alerts / hour", wrong_per_hour)):
            d, lo, hi, p = paired_bootstrap(res["per_clip"][a], res["per_clip"][b], fn)
            tests.append({"compare": f"{a} - {b}", "metric": metric, "difference": d, "ci95": [lo, hi], "p": p})
    res["tests"] = tests
    return res


# ---- 4. report ----------------------------------------------------------------------------------


def report(collected: dict, res: dict, seed: int) -> None:
    arms = res["arms"]
    label = {
        "deployed": "Deployed model (before)",
        "control": "Control: fine-tuned, no feedback",
        "feedback": "Fine-tuned with feedback",
    }
    rows = []
    for arm in ARMS:
        r = arms[arm]
        rows.append(
            [
                label[arm],
                r["alerts"],
                r["wrong"],
                fmt_ci(r["precision"], r["precision_ci95"]),
                fmt_ci(r["recall"], r["recall_ci95"]),
                f"{r['wrong_per_hour']:.0f} [{r['wrong_per_hour_ci95'][0]:.0f}, {r['wrong_per_hour_ci95'][1]:.0f}]",
                f"{r['map50_95']:.3f}",
            ]
        )
    cls = sorted(VIOLATIONS) + ["Person", "helmet", "vest"]
    ap_rows = [[c, *(f"{arms[a]['per_class_map50_95'].get(c, 0):.3f}" for a in ARMS)] for c in cls]

    def f(t: dict, v: float) -> str:
        return f"{v:+.0f}" if t["metric"].startswith("Wrong") else f"{v:+.3f}"

    test_rows = [
        [t["compare"], t["metric"], f(t, t["difference"]), f"[{f(t, t['ci95'][0])}, {f(t, t['ci95'][1])}]", fmt_p(t["p"])]
        for t in res["tests"]
    ]
    n_clips = len(res["per_clip"]["deployed"])
    table = "\n\n".join(
        [
            "# Learning from false positives (simulated officer feedback)",
            f"Feedback pool: 100 validation images as clips under noise seeds {', '.join(map(str, COLLECT_SEEDS))}, "
            f"alerting on every sighting at confidence 0.25 in a zone that needs {', '.join(ITEMS)}. The oracle officer "
            f"marked {collected['examples']} alerts false positive ({collected['frames']} frames from "
            f"{collected['unique_images']} distinct images; "
            + ", ".join(f"{k} {v}" for k, v in sorted(collected["by_violation"].items()))
            + f"). Both arms fine-tuned {EPOCHS} epochs from the deployed weights (seed {seed}, CPU); feedback frames "
            f"repeated {REPEAT} times.",
            f"Held-out test: the other 100 validation images; alerts from {n_clips} clips of {FRAMES / FPS:.0f} s "
            "(noise seed 7) with the app's default rule (6 of 10 frames, confidence 0.45). 95 % bootstrap intervals "
            "by clip. mAP is on the clean held-out images.",
            md_table(
                ["Model", "Alerts", "Wrong", "Precision [95% CI]", "Recall [95% CI]", "Wrong / hour [95% CI]", "mAP50-95"], rows
            ),
            "## Paired tests on the same held-out clips",
            md_table(["Comparison", "Metric", "Difference", "95% CI", "p"], test_rows),
            "## Per-class AP (mAP50-95, held-out images)",
            md_table(["Class", *[label[a] for a in ARMS]], ap_rows),
        ]
    )
    data = {
        "environment": environment(),
        "collected": collected,
        "epochs": EPOCHS,
        "repeat": REPEAT,
        "seed": seed,
        "arms": {k: {kk: vv for kk, vv in v.items()} for k, v in arms.items()},
        "tests": res["tests"],
    }
    path = write("feedback-loop", data, table)
    print(table)
    print(f"\nwrote {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--seed", type=int, default=0, help="training seed of both arms")
    ap.add_argument("--stage", choices=["collect", "train", "evaluate", "report", "all"], default="all")
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    info_path = WORK / "collected.json"
    if args.stage in ("collect", "all") or not info_path.exists():
        info_path.write_text(json.dumps(collect(args.dataset, args.weights)))
    collected = json.loads(info_path.read_text())
    if args.stage == "collect":
        return
    arms = {"deployed": args.weights, **train(args.dataset, args.weights, args.seed)}
    if args.stage == "train":
        return
    res = evaluate(args.dataset, arms)
    report(collected, res, args.seed)


if __name__ == "__main__":
    main()
