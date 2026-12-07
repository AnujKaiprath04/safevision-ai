"""Does the near-miss rule find people on foot close to a forklift, and only them?

    python ml/eval/near_miss_eval.py --dataset <construction-ppe dir> [--reuse-cache]

Method (SIMULATED clips, the same ones as the rule ablation, stated as such in the results):
  Every Construction-PPE validation image with a person is a 6 s clip at 5 frames/s with fresh camera noise per
  frame (see rule_ablation.py). The detections cached by the rule ablation (YOLOv8n + ByteTrack, all 12 classes,
  forklift included) are replayed through the app's own RuleEngine with only the near-miss rule able to fire.

  Ground truth comes from the labelled boxes, moved with the same shift and zoom as the frame. A labelled person
  is "near" when they are not the operator (less than 60 % of their box inside a labelled forklift box) and their
  feet are within the distance limit of a labelled forklift, measured the same way as the rule (body heights).
  So this measures how well detection + tracking + persistence reproduce the geometric definition on real
  images; it does NOT say that the definition matches what a safety officer would call a near miss. That needs
  labelled site video (docs/real-footage-test.md).

  An alert is correct if its person box overlaps a "near" labelled person (IoU >= 0.3) in that frame. A second
  alert for the same labelled person is a duplicate. Recall counts "near" labelled people with a correct alert.
  Results are bootstrapped by clip.

Writes research/metrics/near-miss/{results.json,RESULTS.md}.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import cv2
from common import ROOT, load_val, md_table, write
from rule_ablation import FPS, FRAMES, MATCH_IOU, load_or_detect, move
from stats import bootstrap_ci, fmt_ci, fmt_p, paired_bootstrap

# isort: split
from app.ml.detector import Detection
from app.ml.geometry import ground_gap
from app.ml.rules import RuleEngine, RuleSettings, iou

OPERATOR_SHARE = 0.6

# (label, window frames, sightings needed). Confidence floor stays at the app default 0.45.
PERSISTENCE = [("Single frame", 1, 1), ("3 of 5 frames", 5, 3), ("6 of 10 frames (default)", 10, 6)]
DISTANCES = [0.5, 1.0, 1.5]
DEFAULT_DISTANCE = 1.0
MIN_CONF = 0.45


def _contains(outer: tuple, inner: tuple) -> float:
    ix = max(0.0, min(outer[2], inner[2]) - max(outer[0], inner[0]))
    iy = max(0.0, min(outer[3], inner[3]) - max(outer[1], inner[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return ix * iy / area if area > 0 else 0.0


def near_people(people: list[tuple], lifts: list[tuple], limit: float, aspect: float) -> list[int]:
    """Indexes of labelled people on foot within `limit` body heights of a labelled forklift."""
    out = []
    for i, p in enumerate(people):
        if not lifts or any(_contains(f, p) >= OPERATOR_SHARE for f in lifts):
            continue
        if min(ground_gap(p, f, aspect) for f in lifts) <= limit:
            out.append(i)
    return out


def scene_stats(dataset: Path) -> dict:
    """How many validation images have both a person and a forklift, and how close the pairs are."""
    both = operators = 0
    gaps: list[float] = []
    for smp in load_val(dataset):
        people = [g.box for g in smp.gt if g.cls == "Person"]
        lifts = [g.box for g in smp.gt if g.cls == "forklift"]
        if not people or not lifts:
            continue
        both += 1
        h, w = cv2.imread(str(smp.image)).shape[:2]
        for p in people:
            if any(_contains(f, p) >= OPERATOR_SHARE for f in lifts):
                operators += 1
            else:
                gaps.append(min(ground_gap(p, f, w / h) for f in lifts))
    return {
        "images_with_person_and_forklift": both,
        "operators": operators,
        "people_on_foot": len(gaps),
        **{f"on_foot_within_{d}": sum(g <= d for g in gaps) for d in DISTANCES},
    }


def wrong_reason(box: tuple, people: list[tuple], lifts: list[tuple], aspect: float) -> str:
    """Why an alert matched no "near" labelled person."""
    o, i = max(((iou(box, p), i) for i, p in enumerate(people)), default=(0.0, None))
    if i is None or o < MATCH_IOU:
        return "no labelled person there"
    if not lifts:
        return "no labelled forklift in the image"
    if any(_contains(f, people[i]) >= OPERATOR_SHARE for f in lifts):
        return "labelled operator"
    return "labelled person farther than the limit"


def replay_clips(cache: dict, labels: dict, window: int, hits: int, limit: float) -> list[dict]:
    out = []
    for clip in cache["clips"]:
        people, lifts, aspect = labels[clip["image"]]
        engine = RuleEngine(
            RuleSettings(window=window, min_hits=hits, cooldown_s=60, min_confidence=MIN_CONF, near_miss_distance=limit)
        )
        gt_near: set[int] = set()
        alerts = correct = dup = 0
        found: set[int] = set()
        reasons: list[str] = []
        for n, fr in enumerate(clip["frames"]):
            t = tuple(fr["t"])
            moved_people = [move(p, t) for p in people]
            moved_lifts = [move(f, t) for f in lifts]
            near = near_people(moved_people, moved_lifts, limit, aspect)
            gt_near.update(near)
            dets = [Detection(c, conf, tuple(b), tid) for c, conf, b, tid in fr["dets"]]
            new, _ = engine.update(n / FPS, dets, [], aspect=aspect)
            for a in new:
                alerts += 1
                best, best_iou = None, 0.0
                for i in near:
                    o = iou(a.evidence.bbox, moved_people[i])
                    if o > best_iou:
                        best, best_iou = i, o
                if best is not None and best_iou >= MATCH_IOU:
                    if best in found:
                        dup += 1
                    else:
                        found.add(best)
                        correct += 1
                else:
                    reasons.append(wrong_reason(a.evidence.bbox, moved_people, moved_lifts, aspect))
        out.append(
            {"alerts": alerts, "correct": correct, "dup": dup, "gt": len(gt_near), "found": len(found), "reasons": reasons}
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
    p, r = precision(clips), recall(clips)
    return {
        "alerts": alerts,
        "correct": correct,
        "duplicates": dup,
        "wrong": alerts - correct - dup,
        "gt_near_people": sum(c["gt"] for c in clips),
        "precision": round(p, 3) if p is not None else None,
        "recall": round(r, 3) if r is not None else None,
        "precision_ci95": [round(v, 3) for v in bootstrap_ci(clips, precision)],
        "recall_ci95": [round(v, 3) for v in bootstrap_ci(clips, recall)],
        "wrong_per_hour": round(wrong_per_hour(clips), 1),
        "wrong_per_hour_ci95": [round(v, 1) for v in bootstrap_ci(clips, wrong_per_hour)],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reuse-cache", action="store_true", help="replay the rule-ablation detections instead of detecting")
    args = ap.parse_args()

    cache = load_or_detect(args.dataset, args.weights, args.seed, args.reuse_cache)
    labels = {}
    for smp in load_val(args.dataset):
        h, w = cv2.imread(str(smp.image)).shape[:2]
        labels[smp.image.name] = (
            [g.box for g in smp.gt if g.cls == "Person"],
            [g.box for g in smp.gt if g.cls == "forklift"],
            w / h,
        )
    scenes = scene_stats(args.dataset)

    results, rows, per_clip = [], [], {}
    for limit in DISTANCES:
        for label, window, hits in PERSISTENCE:
            clips = replay_clips(cache, labels, window, hits, limit)
            per_clip[(limit, label)] = clips
            r = summarise(clips)
            results.append({"distance": limit, "persistence": label, "window": window, "min_hits": hits, **r})
            rows.append(
                [
                    f"{limit:g}",
                    label,
                    r["gt_near_people"],
                    r["alerts"],
                    r["correct"],
                    r["duplicates"],
                    r["wrong"],
                    fmt_ci(r["precision"], r["precision_ci95"]),
                    fmt_ci(r["recall"], r["recall_ci95"]),
                    f"{r['wrong_per_hour']:.0f} [{r['wrong_per_hour_ci95'][0]:.0f}, {r['wrong_per_hour_ci95'][1]:.0f}]",
                ]
            )

    base = per_clip[(DEFAULT_DISTANCE, PERSISTENCE[0][0])]
    default = per_clip[(DEFAULT_DISTANCE, PERSISTENCE[-1][0])]
    tests = []
    for metric, fn in (("Precision", precision), ("Recall", recall), ("Wrong alerts / hour", wrong_per_hour)):
        d, lo, hi, pv = paired_bootstrap(default, base, fn)
        tests.append({"metric": metric, "difference": round(d, 3), "ci95": [round(lo, 3), round(hi, 3)], "p": pv})

    def f(t: dict, v: float) -> str:
        return f"{v:+.0f}" if t["metric"].startswith("Wrong") else f"{v:+.3f}"

    reasons = Counter(r for c in default for r in c["reasons"])
    test_rows = [
        [t["metric"], f(t, t["difference"]), f"[{f(t, t['ci95'][0])}, {f(t, t['ci95'][1])}]", fmt_p(t["p"])] for t in tests
    ]
    n = len(cache["clips"])
    table = "\n\n".join(
        [
            "# Forklift near-miss rule (simulated clips)",
            f"Validation set: {scenes['images_with_person_and_forklift']} images show both a person and a forklift; "
            f"they hold {scenes['operators']} labelled operators (skipped by design) and {scenes['people_on_foot']} "
            f"people on foot, of whom {scenes['on_foot_within_0.5']} / {scenes['on_foot_within_1.0']} / "
            f"{scenes['on_foot_within_1.5']} are within 0.5 / 1.0 / 1.5 body heights of a forklift.",
            f"{n} clips of {FRAMES / FPS:.0f} s at {FPS} frames/s ({n * FRAMES / FPS / 60:.0f} min), detector "
            f"{cache['weights']} + ByteTrack, confidence floor {MIN_CONF}. Ground truth is the same geometric rule "
            "applied to the labelled boxes, so this measures detection, tracking and persistence, not whether the "
            "definition matches a safety officer's judgement. 95 % bootstrap intervals by clip.",
            md_table(
                [
                    "Distance (body heights)",
                    "Persistence",
                    "Near people (GT)",
                    "Alerts",
                    "Correct",
                    "Duplicates",
                    "Wrong",
                    "Precision [95% CI]",
                    "Recall [95% CI]",
                    "Wrong / hour [95% CI]",
                ],
                rows,
            ),
            f"## Paired test at {DEFAULT_DISTANCE:g} body heights: 6 of 10 frames minus single frame",
            md_table(["Metric", "Difference", "95% CI", "p"], test_rows),
            f"## Why the default rule's wrong alerts at {DEFAULT_DISTANCE:g} body heights were wrong",
            md_table(["Reason", "Alerts"], [[k, v] for k, v in reasons.most_common()]),
        ]
    )
    path = write(
        "near-miss",
        {
            "scenes": scenes,
            "clips": n,
            "weights": cache["weights"],
            "results": results,
            "paired_tests": tests,
            "wrong_reasons": dict(reasons),
        },
        table,
    )
    print(table)
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()
