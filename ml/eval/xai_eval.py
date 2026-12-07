"""Is the EigenCAM heatmap looking at the right things? Energy-in-box, pointing game and a randomisation check.

    python ml/eval/xai_eval.py --dataset <construction-ppe dir> --weights ml/weights/ppe-yolov8n.pt

For every validation image the app's own EigenCAM (backend/app/ml/xai.py) makes a heatmap, and we score it
against the ground-truth boxes, which do not depend on the model:

  * Energy-in-box lift: the share of heat inside a box divided by the box's share of the image.
    1.0 means no focus (heat spread evenly); 2.0 means the box gets twice the heat its size would.
  * Pointing game (Zhang et al., 2016): does the hottest pixel fall inside any labelled object? Compared with
    the hit rate of a random point, which is the area the labelled objects cover.
  * Model-randomisation sanity check (Adebayo et al., 2018): the same heatmaps from a network with re-initialised
    weights. A faithful explanation must change, so its lift should fall towards 1.
  * Border ablation: the trained model without the one-cell border neutralisation added in Phase 3.

Uncertainty: 95 % percentile-bootstrap intervals resample whole images (boxes in one image move together), and
paired bootstrap tests compare two heatmaps on the same images.

Writes research/metrics/xai/{results.json,RESULTS.md} and research/figures/xai_examples.png.
"""

from __future__ import annotations

import argparse
import statistics
from pathlib import Path

import cv2
import numpy as np
from common import FIGURES, ROOT, environment, load_val, md_table, write
from stats import bootstrap_ci, bootstrap_diff, fmt_p

GROUPS = {
    "Person": {"Person"},
    "Head (helmet / no_helmet)": {"helmet", "no_helmet"},
    "Torso (vest / no_vest)": {"vest", "no_vest"},
}


def lift(cam: np.ndarray, box: tuple) -> float | None:
    h, w = cam.shape
    x1, y1 = max(0, int(box[0] * w)), max(0, int(box[1] * h))
    x2, y2 = min(w, max(x1 + 1, int(box[2] * w))), min(h, max(y1 + 1, int(box[3] * h)))
    area = (x2 - x1) * (y2 - y1) / (w * h)
    total = float(cam.sum())
    if total <= 0 or area <= 0:
        return None
    return float(cam[y1:y2, x1:x2].sum()) / total / area


def union_mask(gt, h: int, w: int) -> np.ndarray:
    m = np.zeros((h, w), bool)
    for g in gt:
        x1, y1 = max(0, int(g.box[0] * w)), max(0, int(g.box[1] * h))
        x2, y2 = min(w, int(np.ceil(g.box[2] * w))), min(h, int(np.ceil(g.box[3] * h)))
        m[y1:y2, x1:x2] = True
    return m


def randomised(weights: str):
    import torch
    from ultralytics import YOLO

    y = YOLO(weights)
    torch.manual_seed(0)
    for mod in y.model.modules():
        if hasattr(mod, "reset_parameters"):
            mod.reset_parameters()
    for mod in y.model.modules():  # BatchNorm statistics too, so nothing learned survives
        if hasattr(mod, "reset_running_stats"):
            mod.reset_running_stats()
    y.model.eval()
    return y


def summarise(lifts: dict[str, list[float]], hits: list[bool]) -> dict:
    out = {}
    for g, v in lifts.items():
        out[g] = {
            "boxes": len(v),
            "median_lift": round(statistics.median(v), 2) if v else None,
            "share_above_1": round(sum(x > 1 for x in v) / len(v), 3) if v else None,
        }
    out["pointing_game"] = round(sum(hits) / len(hits), 3) if hits else None
    return out


def main() -> None:
    from app.ml.xai import EigenCAM, overlay
    from ultralytics import YOLO

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    ap.add_argument("--limit", type=int, default=0, help="only the first N images (0 = all)")
    args = ap.parse_args()

    samples = [s for s in load_val(args.dataset) if s.gt]
    if args.limit:
        samples = samples[: args.limit]
    trained = YOLO(args.weights)
    variants = {
        "Trained model": EigenCAM(trained),
        "Trained, no border fix": EigenCAM(trained, neutralise_border=False),
        "Randomised weights": EigenCAM(randomised(args.weights)),
    }
    lifts = {v: {g: [] for g in GROUPS} for v in variants}
    hits = {v: [] for v in variants}
    chance: list[float] = []
    units: list[dict] = []  # per image, for the bootstrap
    examples = []
    for i, smp in enumerate(samples):
        img = cv2.imread(str(smp.image))
        h, w = img.shape[:2]
        mask = union_mask(smp.gt, h, w)
        chance.append(float(mask.mean()))
        cams = {}
        unit: dict = {"chance": float(mask.mean())}
        for v, cam_fn in variants.items():
            cam = cam_fn(img)
            cams[v] = cam
            unit[v] = {"lifts": {g: [] for g in GROUPS}}
            for g, classes in GROUPS.items():
                for gt in smp.gt:
                    if gt.cls in classes:
                        x = lift(cam, gt.box)
                        if x is not None:
                            lifts[v][g].append(x)
                            unit[v]["lifts"][g].append(x)
            y, x = np.unravel_index(int(np.argmax(cam)), cam.shape)
            hits[v].append(bool(mask[y, x]))
            unit[v]["hit"] = bool(mask[y, x])
        units.append(unit)
        if len(examples) < 4 and sum(g.cls == "Person" for g in smp.gt) >= 2 and i % 7 == 0:
            examples.append((img, cams))
        if i % 25 == 0:
            print(f"  {i + 1}/{len(samples)} images")

    results = {v: summarise(lifts[v], hits[v]) for v in variants}

    def median_lift(v: str, g: str):
        return lambda us: (
            statistics.median(x for u in us for x in u[v]["lifts"][g]) if any(u[v]["lifts"][g] for u in us) else None
        )

    def pointing(v: str):
        return lambda us: sum(u[v]["hit"] for u in us) / len(us)

    def chance_rate(us):
        return sum(u["chance"] for u in us) / len(us)

    for v in variants:
        for g in GROUPS:
            results[v][g]["median_lift_ci95"] = [round(x, 2) for x in bootstrap_ci(units, median_lift(v, g))]
        results[v]["pointing_game_ci95"] = [round(x, 3) for x in bootstrap_ci(units, pointing(v))]

    rows = []
    for v, r in results.items():
        rows.append(
            [
                v,
                *[
                    f"{r[g]['median_lift']}× [{r[g]['median_lift_ci95'][0]:.2f}, {r[g]['median_lift_ci95'][1]:.2f}]"
                    f" ({r[g]['share_above_1']:.0%} > 1)"
                    for g in GROUPS
                ],
                f"{r['pointing_game']:.1%} [{r['pointing_game_ci95'][0]:.1%}, {r['pointing_game_ci95'][1]:.1%}]",
            ]
        )
    ch_ci = bootstrap_ci(units, chance_rate)
    rows.append(
        ["Random point (chance)", "1.00×", "1.00×", "1.00×", f"{statistics.mean(chance):.1%} [{ch_ci[0]:.1%}, {ch_ci[1]:.1%}]"]
    )

    # Paired tests on the same images.
    head = "Head (helmet / no_helmet)"
    trained, nofix, rand = pointing("Trained model"), pointing("Trained, no border fix"), pointing("Randomised weights")
    lift_t, lift_r = median_lift("Trained model", head), median_lift("Randomised weights", head)
    comparisons = [
        ("Pointing game: trained − chance", lambda us: trained(us) - chance_rate(us)),
        ("Pointing game: trained − no border fix", lambda us: trained(us) - nofix(us)),
        ("Pointing game: trained − randomised", lambda us: trained(us) - rand(us)),
        ("Median head lift: trained − randomised", lambda us: lift_t(us) - lift_r(us)),
    ]
    tests = []
    for label, fn in comparisons:
        d = bootstrap_diff(units, fn)
        tests.append({"comparison": label, "difference": round(d[0], 3), "ci95": [round(d[1], 3), round(d[2], 3)], "p": d[3]})
    test_rows = [
        [t["comparison"], f"{t['difference']:+.3f}", f"[{t['ci95'][0]:+.3f}, {t['ci95'][1]:+.3f}]", fmt_p(t["p"])] for t in tests
    ]
    counts = ", ".join(f"{g}: {results['Trained model'][g]['boxes']}" for g in GROUPS)
    table = "\n\n".join(
        [
            "# XAI evaluation: EigenCAM on the validation set",
            f"{len(samples)} validation images, weights {Path(args.weights).name}. Ground-truth boxes ({counts}). "
            "Lift = share of heat in the box / share of the image the box covers (1.0 = no focus). "
            "Pointing game = hottest pixel inside any labelled object.",
            md_table(["Heatmap", *[f"Median lift [95% CI]: {g}" for g in GROUPS], "Pointing game [95% CI]"], rows),
            "95% CI: percentile bootstrap over images (2,000 resamples).",
            "## Paired comparisons (same images)",
            md_table(["Comparison", "Difference", "95% CI", "p (two-sided)"], test_rows),
            "Randomised weights = every layer re-initialised (Adebayo et al., 2018). A heatmap that still focused on "
            "objects after this would be showing image edges, not what the model learned.",
        ]
    )
    write(
        "xai",
        {
            "environment": environment(),
            "images": len(samples),
            "weights": Path(args.weights).name,
            "chance_pointing": round(statistics.mean(chance), 3),
            "results": results,
            "paired_tests": tests,
        },
        table,
    )

    if examples:
        FIGURES.mkdir(parents=True, exist_ok=True)
        tiles = []
        for img, cams in examples:
            row = [cv2.resize(img, (320, 240))]
            for v in ("Trained model", "Randomised weights"):
                row.append(cv2.resize(overlay(img, cams[v]), (320, 240)))
            tiles.append(np.hstack(row))
        grid = np.vstack(tiles)
        header = np.full((28, grid.shape[1], 3), 255, np.uint8)
        for k, label in enumerate(("Frame", "EigenCAM, trained", "EigenCAM, randomised weights")):
            cv2.putText(header, label, (8 + k * 320, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (30, 30, 30), 1, cv2.LINE_AA)
        cv2.imwrite(str(FIGURES / "xai_examples.png"), np.vstack([header, grid]))


if __name__ == "__main__":
    main()
