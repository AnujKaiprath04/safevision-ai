"""Build the model comparison table and figures from research/metrics/*/metrics.json.

    python ml/training/compare.py                          # all runs
    python ml/training/compare.py --runs y26n y11n y8n     # chosen runs, in this order

Writes research/metrics/comparison.{md,csv}, accuracy_vs_latency.png and per_class_map.png.
Latency is only comparable between runs measured on the same device; the table names the device.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "research" / "metrics"

TEXT, TEXT_2, GRID = "#191919", "#666666", "#e5e5e5"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]

COLUMNS = [
    ("Run", lambda m: m["name"]),
    ("Base model", lambda m: m.get("training", {}).get("base_model", "")),
    ("Params (M)", lambda m: m.get("params_m")),
    ("GFLOPs", lambda m: m.get("gflops")),
    ("Epochs", lambda m: m.get("training", {}).get("epochs_completed")),
    ("Train h", lambda m: m.get("training", {}).get("wall_time_h")),
    ("P", lambda m: m["overall"]["precision"]),
    ("R", lambda m: m["overall"]["recall"]),
    ("F1", lambda m: m["overall"]["f1"]),
    ("mAP50", lambda m: m["overall"]["mAP50"]),
    ("mAP50-95", lambda m: m["overall"]["mAP50_95"]),
    ("Latency ms (b=1)", lambda m: (m.get("latency_batch1") or {}).get("mean_ms")),
    ("FPS", lambda m: (m.get("latency_batch1") or {}).get("fps")),
    ("Device", lambda m: m.get("device_name", m.get("device"))),
]


def load_runs(names: list[str] | None, root: Path = METRICS) -> list[dict]:
    paths = [root / n / "metrics.json" for n in names] if names else sorted(root.glob("*/metrics.json"))
    runs = [json.loads(p.read_text()) for p in paths if p.exists()]
    if not names:
        runs.sort(key=lambda m: -m["overall"]["mAP50_95"])
    return runs


def fmt(v) -> str:
    return "" if v is None else str(v)


def write_tables(runs: list[dict], root: Path = METRICS) -> None:
    with open(root / "comparison.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _ in COLUMNS])
        for m in runs:
            w.writerow([fmt(get(m)) for _, get in COLUMNS])
    lines = ["# Model comparison", "", "| " + " | ".join(c for c, _ in COLUMNS) + " |", "|" + " --- |" * len(COLUMNS)]
    for m in runs:
        lines.append("| " + " | ".join(fmt(get(m)) for _, get in COLUMNS) + " |")
    classes = sorted({c for m in runs for c in m.get("per_class", {})})
    if classes:
        header = "| Class | " + " | ".join(m["name"] for m in runs) + " |"
        lines += ["", "## mAP50-95 per class", "", header, "| --- |" + " ---: |" * len(runs)]
        for c in classes:
            vals = [fmt(m.get("per_class", {}).get(c, {}).get("mAP50_95")) for m in runs]
            lines.append(f"| {c} | " + " | ".join(vals) + " |")
    lines += [
        "",
        "P, R, F1 at the confidence that maximises mean F1.",
        "Latency = predict() at batch 1, mean of the benchmark runs.",
    ]
    (root / "comparison.md").write_text("\n".join(lines) + "\n")


def plot(runs: list[dict], root: Path = METRICS) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "figure.dpi": 150})
    files = []

    timed = [m for m in runs if (m.get("latency_batch1") or {}).get("mean_ms")]
    if timed:
        devices = sorted({m.get("device_name", "") for m in timed})
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        for k, dev in enumerate(devices):
            pts = [m for m in timed if m.get("device_name", "") == dev]
            xs = [m["latency_batch1"]["mean_ms"] for m in pts]
            ys = [m["overall"]["mAP50_95"] for m in pts]
            ax.scatter(xs, ys, s=64, color=SERIES[k % len(SERIES)], edgecolor="white", linewidth=2, zorder=3, label=dev)
            for m, x, y in zip(pts, xs, ys, strict=True):
                ax.annotate(m["name"], (x, y), textcoords="offset points", xytext=(7, 4), fontsize=8, color=TEXT)
        ax.set_xlabel("Latency per frame, ms (batch 1, lower is better)")
        ax.set_ylabel("mAP50-95 (higher is better)")
        ax.set_title("Accuracy vs speed")
        ax.grid(color=GRID, zorder=0)
        if len(devices) > 1:
            ax.legend(frameon=False, fontsize=8, labelcolor=TEXT_2, title="Measured on", title_fontsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.tick_params(colors=TEXT_2, labelsize=9)
        fig.tight_layout()
        fig.savefig(root / "accuracy_vs_latency.png")
        plt.close(fig)
        files.append("accuracy_vs_latency.png")

    classes = sorted({c for m in runs for c in m.get("per_class", {})})
    if classes and runs:
        grid = [[m.get("per_class", {}).get(c, {}).get("mAP50_95", float("nan")) for m in runs] for c in classes]
        cmap = LinearSegmentedColormap.from_list("blues", ["#f5f9ff", "#9dc8f7", "#257de0", "#0e3d7e"])
        fig, ax = plt.subplots(figsize=(1.1 * len(runs) + 2.5, 0.42 * len(classes) + 1.5))
        ax.imshow(grid, cmap=cmap, vmin=0, vmax=1, aspect="auto")
        for i, row in enumerate(grid):
            for j, v in enumerate(row):
                if v == v:
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8, color="white" if v > 0.55 else TEXT)
        ax.set_xticks(range(len(runs)))
        ax.set_xticklabels([m["name"] for m in runs], rotation=30, ha="right")
        ax.set_yticks(range(len(classes)))
        ax.set_yticklabels(classes)
        ax.set_title("mAP50-95 per class")
        ax.tick_params(colors=TEXT_2, labelsize=9, length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        fig.tight_layout()
        fig.savefig(root / "per_class_map.png")
        plt.close(fig)
        files.append("per_class_map.png")
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", nargs="*", help="run names under research/metrics (default: all)")
    ap.add_argument("--root", default=str(METRICS))
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    runs = load_runs(args.runs, root)
    if not runs:
        raise SystemExit(f"no metrics.json found under {root}")
    write_tables(runs, root)
    files = [] if args.no_plots else plot(runs, root)
    print((root / "comparison.md").read_text())
    print("figures:", files)


if __name__ == "__main__":
    main()
