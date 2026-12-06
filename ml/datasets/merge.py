"""Merge YOLO PPE datasets into the SafeVision 7-class schema.

    python ml/datasets/merge.py --config ml/datasets/merge.yaml --out datasets/safevision-ppe
    python ml/datasets/merge.py --config ml/datasets/merge.yaml --out datasets/sv-cppe --only cppe --link

What it does, per source:
  1. Renames classes with the source's mapping file (unlisted classes are dropped).
  2. Derives "missing PPE" classes where a source labels body parts instead (SH17: a Head with no
     overlapping Helmet becomes no_helmet).
  3. Drops exact duplicate images across sources (sha256 of the bytes; the first source wins).
  4. Keeps the source's own train/val/test split; a source with no val split gets a seeded one.
Writes images/, labels/, data.yaml, stats.json and SOURCES.md under --out.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yolo_io import Box, label_path_for, load_dataset, read_labels  # noqa: E402


@dataclass
class DeriveRule:
    src: str
    unless: list[str]
    target: str
    min_overlap: float = 0.2


@dataclass
class Mapping:
    source: str
    map: dict[str, str]
    derive: list[DeriveRule] = field(default_factory=list)
    license: str = ""
    url: str = ""

    @classmethod
    def load(cls, path: Path) -> Mapping:
        d = yaml.safe_load(Path(path).read_text())
        rules = [
            DeriveRule(r["from"], list(r.get("unless", [])), r["as"], float(r.get("min_overlap", 0.2)))
            for r in d.get("derive", []) or []
        ]
        return cls(d.get("source", Path(path).stem), dict(d.get("map", {})), rules, d.get("license", ""), d.get("url", ""))


def overlap_ratio(a: Box, b: Box) -> float:
    """Intersection area divided by the area of `a`."""
    ax1, ay1, ax2, ay2 = a.xyxy
    bx1, by1, bx2, by2 = b.xyxy
    iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    ih = max(0.0, min(ay2, by2) - max(ay1, by1))
    area = a.w * a.h
    return (iw * ih) / area if area > 0 else 0.0


def remap_boxes(boxes: list[Box], src_names: list[str], mapping: Mapping, target_names: list[str]) -> list[Box]:
    """Apply the name mapping and derive rules to one image's boxes."""
    tid = {n: i for i, n in enumerate(target_names)}
    for name in list(mapping.map.values()) + [r.target for r in mapping.derive]:
        if name not in tid:
            raise ValueError(f"{mapping.source}: '{name}' is not in the target schema {target_names}")

    def name_of(b: Box) -> str | None:
        return src_names[b.cls] if 0 <= b.cls < len(src_names) else None

    out: list[Box] = []
    for b in boxes:
        target = mapping.map.get(name_of(b) or "")
        if target is not None:
            out.append(Box(tid[target], b.cx, b.cy, b.w, b.h))
    for rule in mapping.derive:
        partners = [b for b in boxes if name_of(b) in rule.unless]
        for b in boxes:
            if name_of(b) != rule.src:
                continue
            if not any(overlap_ratio(b, p) >= rule.min_overlap for p in partners):
                out.append(Box(tid[rule.target], b.cx, b.cy, b.w, b.h))
    return out


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def assign_splits(splits: dict[str, list[Path]], val_fraction: float, seed: int) -> dict[str, list[Path]]:
    """Return splits unchanged if the source has val; otherwise carve a seeded val split out of train."""
    if splits.get("val"):
        return splits
    train = sorted(splits.get("train", []))
    random.Random(seed).shuffle(train)
    n_val = max(1, round(len(train) * val_fraction)) if train else 0
    out = dict(splits)
    out["val"], out["train"] = sorted(train[:n_val]), sorted(train[n_val:])
    return out


def _place(src: Path, dst: Path, link: bool) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    if link:
        os.symlink(src.resolve(), dst)
    else:
        shutil.copy2(src, dst)


def merge(config: dict, out: Path, only: set[str] | None = None, link: bool = False, root: Path = Path(".")) -> dict:
    target_names = yaml.safe_load((root / config["schema"]).read_text())["names"]
    val_fraction = float(config.get("val_fraction", 0.15))
    seed = int(config.get("seed", 42))
    out.mkdir(parents=True, exist_ok=True)

    seen: dict[str, str] = {}
    stats: dict = {"classes": target_names, "sources": {}, "totals": {}}
    totals: dict[str, Counter] = {}
    used_sources = []

    for src in config["sources"]:
        name = src["name"]
        if only and name not in only:
            continue
        data_yaml = root / src["data"]
        if not data_yaml.exists():
            print(f"[merge] skip {name}: {data_yaml} not found", file=sys.stderr)
            continue
        mapping = Mapping.load(root / src["mapping"])
        src_names, splits = load_dataset(data_yaml)
        splits = assign_splits(splits, val_fraction, seed)
        s_stats: dict = {"images": {}, "instances": {}, "duplicates_skipped": 0, "license": mapping.license}
        for split, images in splits.items():
            counts: Counter = Counter()
            n_img = 0
            for img in images:
                digest = file_sha256(img)
                if digest in seen:
                    s_stats["duplicates_skipped"] += 1
                    continue
                seen[digest] = name
                boxes = remap_boxes(read_labels(label_path_for(img)), src_names, mapping, target_names)
                stem = f"{name}_{img.stem}"
                _place(img, out / "images" / split / f"{stem}{img.suffix.lower()}", link)
                lbl = out / "labels" / split / f"{stem}.txt"
                lbl.parent.mkdir(parents=True, exist_ok=True)
                lbl.write_text("\n".join(b.line() for b in boxes) + ("\n" if boxes else ""))
                counts.update(target_names[b.cls] for b in boxes)
                n_img += 1
            s_stats["images"][split] = n_img
            s_stats["instances"][split] = {n: counts.get(n, 0) for n in target_names}
            totals.setdefault(split, Counter()).update(counts)
        stats["sources"][name] = s_stats
        used_sources.append((name, mapping))

    if not used_sources:
        raise SystemExit("[merge] no sources found; download at least one dataset first")

    stats["totals"] = {s: {n: c.get(n, 0) for n in target_names} for s, c in totals.items()}
    present = [s for s in ("train", "val", "test") if (out / "images" / s).exists()]
    data = {"path": str(out.resolve()), **{s: f"images/{s}" for s in present}, "names": dict(enumerate(target_names))}
    (out / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    (out / "stats.json").write_text(json.dumps(stats, indent=2))
    lines = ["# Sources\n", "| Prefix | Dataset | License | Link |", "| --- | --- | --- | --- |"]
    lines += [f"| `{n}_` | {m.source} | {m.license} | {m.url} |" for n, m in used_sources]
    (out / "SOURCES.md").write_text("\n".join(lines) + "\n")
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="ml/datasets/merge.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*", help="source names to include (default: all found)")
    ap.add_argument("--link", action="store_true", help="symlink images instead of copying")
    args = ap.parse_args()
    config = yaml.safe_load(Path(args.config).read_text())
    stats = merge(config, Path(args.out), set(args.only) if args.only else None, args.link)
    print(json.dumps(stats["totals"], indent=2))


if __name__ == "__main__":
    main()
