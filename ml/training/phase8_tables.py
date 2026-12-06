"""Tables for the Phase 8 GPU experiments (ml/notebooks/phase8_results_colab.ipynb). No PyTorch needed.

    python ml/training/phase8_tables.py

Reads research/metrics/<run>/metrics.json written by train.py / evaluate.py and builds:

  fair-comparison/   runs named  fair-<model>-s<seed>      same GPU, same epochs, several seeds per model:
                     mean ± standard deviation over seeds, so model differences can be told from seed noise.
  cross-domain/      runs named  xd-<train set>-on-<test set>   a model trained on one dataset, tested on another:
                     mAP50-95 over the classes both datasets label, and the per-class numbers that matter.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "research" / "metrics"
SHARED = ["person", "helmet", "no_helmet", "vest"]  # labelled in both Construction-PPE (7-class map) and SH17
FOCUS = ["no_helmet", "no_mask", "mask"]


def md_table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def write(name: str, data: dict, text: str, root: Path = METRICS) -> None:
    out = root / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(data, indent=2) + "\n")
    (out / "RESULTS.md").write_text(text.rstrip() + "\n")
    print(text)


def ms(values: list[float], digits: int = 3) -> str:
    if not values:
        return ""
    if len(values) == 1:
        return f"{values[0]:.{digits}f}"
    return f"{statistics.fmean(values):.{digits}f} ± {statistics.stdev(values):.{digits}f}"


def fair_table(root: Path = METRICS) -> dict | None:
    runs: dict[str, list[dict]] = {}
    for p in sorted(root.glob("fair-*-s*/metrics.json")):
        m = re.fullmatch(r"fair-(.+)-s(\d+)", p.parent.name)
        if m:
            runs.setdefault(m.group(1), []).append(json.loads(p.read_text()))
    if not runs:
        return None
    rows, data = [], {}
    for model, rs in sorted(runs.items(), key=lambda kv: -statistics.fmean(r["overall"]["mAP50_95"] for r in kv[1])):
        o = {k: [r["overall"][k] for r in rs] for k in ("precision", "recall", "mAP50", "mAP50_95")}
        lat = [r["latency_batch1"]["mean_ms"] for r in rs if r.get("latency_batch1")]
        epochs = sorted({r.get("training", {}).get("epochs_completed") for r in rs} - {None})
        data[model] = {"seeds": len(rs), "epochs": epochs, **o, "latency_ms": lat, "device": rs[0].get("device_name")}
        rows.append(
            [
                model,
                len(rs),
                "/".join(str(e) for e in epochs),
                rs[0].get("params_m"),
                ms(o["precision"]),
                ms(o["recall"]),
                ms(o["mAP50"]),
                ms(o["mAP50_95"]),
                ms(lat, 1),
            ]
        )
    device = next(iter(data.values()))["device"]
    text = "\n\n".join(
        [
            "# Detector comparison: same GPU, same epochs, several seeds",
            f"Construction-PPE (12 classes), validation split. Every run trained and timed on {device}. "
            "Values are mean ± standard deviation over seeds; a gap smaller than about two standard deviations "
            "is within seed noise.",
            md_table(["Model", "Seeds", "Epochs", "Params (M)", "P", "R", "mAP50", "mAP50-95", "Latency ms (b=1)"], rows),
        ]
    )
    write("fair-comparison", data, text, root)
    return data


def cross_table(root: Path = METRICS) -> dict | None:
    runs = {}
    for p in sorted(root.glob("xd-*-on-*/metrics.json")):
        m = re.fullmatch(r"xd-(.+)-on-(.+)", p.parent.name)
        if m:
            runs[(m.group(1), m.group(2))] = json.loads(p.read_text())
    if not runs:
        return None
    rows, data = [], {}
    for (train, test), r in sorted(runs.items()):
        pc = r.get("per_class", {})
        shared = [pc[c]["mAP50_95"] for c in SHARED if c in pc]
        entry = {
            "shared_classes_mAP50_95": round(statistics.fmean(shared), 4) if shared else None,
            "shared_classes_present": [c for c in SHARED if c in pc],
            **{c: pc[c]["mAP50_95"] for c in FOCUS if c in pc},
        }
        data[f"{train} -> {test}"] = entry
        rows.append([train, test, entry["shared_classes_mAP50_95"], *[entry.get(c, "n/a") for c in FOCUS]])
    text = "\n\n".join(
        [
            "# Cross-dataset generalisation",
            f"7-class SafeVision schema. Shared-class mAP50-95 averages {', '.join(SHARED)}: the classes both "
            "datasets label (no_vest is not derived for SH17, and Construction-PPE has no masks). A large drop from "
            "the in-domain row to the cross-domain row is domain shift: new cameras, sites and people.",
            md_table(["Trained on", "Tested on", "Shared-class mAP50-95", *[f"{c} mAP50-95" for c in FOCUS]], rows),
        ]
    )
    write("cross-domain", data, text, root)
    return data


def main() -> int:
    a, b = fair_table(), cross_table()
    if a is None and b is None:
        print("no fair-* or xd-* runs under research/metrics/", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
