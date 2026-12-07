"""Exploratory data analysis for a YOLO detection dataset. Writes stats + paper-ready figures.

    python ml/datasets/eda.py --data datasets/construction-ppe/data.yaml --out research/eda/construction-ppe

Outputs under --out:
  eda.json              counts per split/class, boxes per image, box size quantiles, image sizes
  SUMMARY.md            the same numbers as tables
  class_counts.png      instances per class and split
  boxes_per_image.png   histogram of labelled objects per image
  box_sizes.png         relative box width vs height (density), COCO small/medium/large shares
  cooccurrence.png      images in which two classes appear together
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yolo_io import label_path_for, load_dataset, read_labels  # noqa: E402

# Reference palette (light surface); text uses text inks, never series colours.
BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
SPLIT_COLORS = {"train": BLUE, "val": ORANGE, "test": AQUA}
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"


def image_size(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image

        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def quantiles(values: list[float], qs=(0.05, 0.25, 0.5, 0.75, 0.95)) -> dict[str, float]:
    if not values:
        return {}
    v = sorted(values)
    out = {}
    for q in qs:
        i = min(len(v) - 1, max(0, round(q * (len(v) - 1))))
        out[f"p{int(q * 100)}"] = round(v[i], 5)
    return out


def size_bucket(area_px: float) -> str:
    """COCO convention: small < 32², medium < 96², large otherwise (in pixels)."""
    if area_px < 32**2:
        return "small"
    if area_px < 96**2:
        return "medium"
    return "large"


def collect(data_yaml: Path) -> dict:
    names, splits = load_dataset(data_yaml)
    result: dict = {"data": str(data_yaml), "classes": names, "splits": {}}
    co = [[0] * len(names) for _ in names]
    all_w: list[float] = []
    all_h: list[float] = []
    sizes: Counter = Counter()
    buckets: Counter = Counter()
    per_image: list[int] = []
    for split, images in splits.items():
        counts: Counter = Counter()
        img_with: Counter = Counter()
        background = 0
        for img in images:
            boxes = read_labels(label_path_for(img))
            per_image.append(len(boxes))
            if not boxes:
                background += 1
            wh = image_size(img)
            if wh:
                sizes[f"{wh[0]}x{wh[1]}"] += 1
            present = sorted({b.cls for b in boxes if 0 <= b.cls < len(names)})
            for i in present:
                img_with[names[i]] += 1
                for j in present:
                    co[i][j] += 1
            for b in boxes:
                if not 0 <= b.cls < len(names):
                    continue
                counts[names[b.cls]] += 1
                all_w.append(b.w)
                all_h.append(b.h)
                if wh:
                    buckets[size_bucket(b.w * wh[0] * b.h * wh[1])] += 1
        result["splits"][split] = {
            "images": len(images),
            "background_images": background,
            "instances": {n: counts.get(n, 0) for n in names},
            "images_with_class": {n: img_with.get(n, 0) for n in names},
        }
    total_inst = Counter()
    for s in result["splits"].values():
        total_inst.update(s["instances"])
    nonzero = [c for c in total_inst.values() if c > 0]
    result["total_instances"] = sum(total_inst.values())
    result["imbalance_ratio"] = round(max(nonzero) / min(nonzero), 2) if nonzero else None
    result["boxes_per_image"] = {
        "mean": round(sum(per_image) / len(per_image), 2) if per_image else 0,
        "max": max(per_image) if per_image else 0,
        **quantiles([float(x) for x in per_image]),
    }
    result["box_rel_width"] = quantiles(all_w)
    result["box_rel_height"] = quantiles(all_h)
    total_b = sum(buckets.values())
    result["box_size_share"] = {k: round(buckets.get(k, 0) / total_b, 4) for k in ("small", "medium", "large")} if total_b else {}
    result["image_sizes"] = dict(sizes.most_common(10))
    result["cooccurrence"] = co
    result["_per_image"] = per_image
    result["_wh"] = (all_w, all_h)
    return result


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.yaxis.label.set_color(TEXT_2)
    ax.xaxis.label.set_color(TEXT_2)
    ax.title.set_color(TEXT)


def plot(result: dict, out: Path) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "figure.dpi": 150})
    names = result["classes"]
    files = []

    # 1. Instances per class, one bar group per class, split as series.
    splits = list(result["splits"])
    totals = [sum(result["splits"][s]["instances"][n] for s in splits) for n in names]
    order = sorted(range(len(names)), key=lambda i: -totals[i])
    fig, ax = plt.subplots(figsize=(max(6, 0.6 * len(names) + 2), 4))
    width = 0.8 / max(1, len(splits))
    for k, s in enumerate(splits):
        xs = [i + (k - (len(splits) - 1) / 2) * width for i in range(len(order))]
        ys = [result["splits"][s]["instances"][names[i]] for i in order]
        ax.bar(xs, ys, width=width * 0.92, color=SPLIT_COLORS.get(s, BLUE), label=s, zorder=2)
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels([names[i] for i in order], rotation=35, ha="right")
    ax.set_ylabel("Instances")
    ax.set_title("Labelled instances per class")
    ax.grid(axis="y", color=GRID, zorder=0)
    ax.legend(frameon=False, labelcolor=TEXT_2)
    _style(ax)
    fig.tight_layout()
    fig.savefig(out / "class_counts.png")
    plt.close(fig)
    files.append("class_counts.png")

    # 2. Boxes per image.
    per_image = result["_per_image"]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    bins = range(0, max(per_image + [1]) + 2)
    ax.hist(per_image, bins=bins, color=BLUE, edgecolor="white", linewidth=1, zorder=2)
    ax.axvline(result["boxes_per_image"]["mean"], color=TEXT_2, linestyle="--", linewidth=1)
    mean = result["boxes_per_image"]["mean"]
    ax.text(mean, ax.get_ylim()[1] * 0.95, f"  mean {mean}", color=TEXT_2, va="top", fontsize=9)
    ax.set_xlabel("Labelled objects in the image")
    ax.set_ylabel("Images")
    ax.set_title("Objects per image")
    ax.grid(axis="y", color=GRID, zorder=0)
    _style(ax)
    fig.tight_layout()
    fig.savefig(out / "boxes_per_image.png")
    plt.close(fig)
    files.append("boxes_per_image.png")

    # 3. Box width vs height (relative), as a density so dense clusters stay readable.
    w, h = result["_wh"]
    if w:
        cmap = LinearSegmentedColormap.from_list("blues", ["#ffffff", "#cce3fd", "#6aabf1", "#257de0", "#0e3d7e"])
        fig, ax = plt.subplots(figsize=(5.5, 4.5))
        hb = ax.hexbin(w, h, gridsize=40, bins="log", cmap=cmap, mincnt=1, extent=(0, 1, 0, 1))
        cb = fig.colorbar(hb, ax=ax)
        cb.set_label("Boxes (log scale)", color=TEXT_2)
        cb.ax.tick_params(colors=TEXT_2, labelsize=8)
        share = result.get("box_size_share") or {}
        if share:
            ax.text(
                0.97,
                0.97,
                "COCO size share\n" + "\n".join(f"{k}: {v * 100:.0f}%" for k, v in share.items()),
                transform=ax.transAxes,
                ha="right",
                va="top",
                fontsize=8,
                color=TEXT_2,
            )
        ax.set_xlabel("Box width / image width")
        ax.set_ylabel("Box height / image height")
        ax.set_title("Box sizes")
        _style(ax)
        fig.tight_layout()
        fig.savefig(out / "box_sizes.png")
        plt.close(fig)
        files.append("box_sizes.png")

    # 4. Co-occurrence: images where both classes appear.
    co = result["cooccurrence"]
    if any(any(r) for r in co):
        cmap = LinearSegmentedColormap.from_list("blues", ["#f5f9ff", "#9dc8f7", "#257de0", "#0e3d7e"])
        n = len(names)
        fig, ax = plt.subplots(figsize=(0.5 * n + 2.5, 0.5 * n + 2))
        vmax = max(max(r) for r in co)
        ax.imshow(co, cmap=cmap, vmin=0, vmax=vmax)
        for i in range(n):
            for j in range(n):
                v = co[i][j]
                if v:
                    ax.text(j, i, str(v), ha="center", va="center", fontsize=7, color="white" if v > vmax * 0.55 else TEXT)
        ax.set_xticks(range(n))
        ax.set_yticks(range(n))
        ax.set_xticklabels(names, rotation=45, ha="right")
        ax.set_yticklabels(names)
        ax.set_title("Images containing both classes")
        _style(ax)
        for side in ("left", "bottom"):
            ax.spines[side].set_visible(False)
        fig.tight_layout()
        fig.savefig(out / "cooccurrence.png")
        plt.close(fig)
        files.append("cooccurrence.png")
    return files


def summary_md(result: dict, figures: list[str]) -> str:
    names = result["classes"]
    splits = list(result["splits"])
    lines = [f"# EDA: `{result['data']}`", ""]
    lines.append("| Split | Images | Background | Instances |")
    lines.append("| --- | ---: | ---: | ---: |")
    for s in splits:
        d = result["splits"][s]
        lines.append(f"| {s} | {d['images']} | {d['background_images']} | {sum(d['instances'].values())} |")
    lines += ["", "| Class | " + " | ".join(splits) + " | Images with class |", "| --- |" + " ---: |" * (len(splits) + 1)]
    for n in names:
        row = [str(result["splits"][s]["instances"][n]) for s in splits]
        imgs = sum(result["splits"][s]["images_with_class"][n] for s in splits)
        lines.append(f"| {n} | " + " | ".join(row) + f" | {imgs} |")
    bpi = result["boxes_per_image"]
    lines += [
        "",
        f"- Objects per image: mean {bpi['mean']}, median {bpi.get('p50')}, max {bpi['max']}.",
        f"- Imbalance (largest / smallest non-empty class): {result['imbalance_ratio']}x.",
        f"- Box size share (COCO buckets): {result.get('box_size_share')}.",
        f"- Most common image sizes: {result['image_sizes']}.",
        "",
    ]
    lines += [f"![{f}]({f})" for f in figures]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="YOLO data.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result = collect(Path(args.data))
    figures = [] if args.no_plots else plot(result, out)
    public = {k: v for k, v in result.items() if not k.startswith("_")}
    (out / "eda.json").write_text(json.dumps(public, indent=2))
    (out / "SUMMARY.md").write_text(summary_md(result, figures))
    print(json.dumps({k: public[k] for k in ("total_instances", "imbalance_ratio", "boxes_per_image")}, indent=2))
    if math.isfinite(result["boxes_per_image"]["mean"]):
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
