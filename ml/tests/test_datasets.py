"""Tests for the dataset merge, EDA and comparison tools (no PyTorch needed)."""

import json
import sys
from pathlib import Path

import pytest
import yaml
from PIL import Image

ML = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "datasets"))
sys.path.insert(0, str(ML / "training"))

import compare  # noqa: E402
import eda  # noqa: E402
from merge import DeriveRule, Mapping, assign_splits, merge, overlap_ratio, remap_boxes  # noqa: E402
from yolo_io import Box, label_path_for, load_dataset, parse_label_line  # noqa: E402

SCHEMA = ["person", "helmet", "no_helmet", "vest", "no_vest", "mask", "no_mask"]


def make_dataset(root: Path, names: list[str], items: dict[str, list[tuple[str, list[str], tuple[int, int, int]]]]) -> Path:
    """items: split -> [(stem, label lines, rgb colour)]. Colour makes image bytes unique (or not)."""
    for split, rows in items.items():
        (root / "images" / split).mkdir(parents=True, exist_ok=True)
        (root / "labels" / split).mkdir(parents=True, exist_ok=True)
        for stem, lines, colour in rows:
            Image.new("RGB", (64, 48), colour).save(root / "images" / split / f"{stem}.png")
            if lines is not None:
                (root / "labels" / split / f"{stem}.txt").write_text("\n".join(lines) + "\n")
    data = {"path": str(root), **{s: f"images/{s}" for s in items}, "names": dict(enumerate(names))}
    (root / "data.yaml").write_text(yaml.safe_dump(data))
    return root / "data.yaml"


def test_parse_box_and_polygon():
    assert parse_label_line("2 0.5 0.5 0.2 0.4") == Box(2, 0.5, 0.5, 0.2, 0.4)
    poly = parse_label_line("1 0.1 0.1 0.3 0.1 0.3 0.5 0.1 0.5")
    assert poly.cls == 1
    assert poly.cx == pytest.approx(0.2) and poly.cy == pytest.approx(0.3)
    assert poly.w == pytest.approx(0.2) and poly.h == pytest.approx(0.4)
    assert parse_label_line("bad") is None
    assert parse_label_line("0 0.5 0.5 0 0.1") is None


def test_label_path_swaps_last_images_segment():
    assert label_path_for(Path("/d/images/x/images/train/a.jpg")) == Path("/d/images/x/labels/train/a.txt")


def test_overlap_ratio_is_relative_to_first_box():
    head = Box(0, 0.5, 0.5, 0.2, 0.2)
    helmet_on_top = Box(1, 0.5, 0.45, 0.2, 0.1)
    assert overlap_ratio(head, helmet_on_top) == pytest.approx(0.5)
    assert overlap_ratio(head, Box(1, 0.9, 0.9, 0.05, 0.05)) == 0.0


def test_remap_maps_drops_and_derives():
    src = ["Person", "Head", "Helmet", "Face", "Face-mask-medical", "Tools"]
    mapping = Mapping(
        "SH17",
        {"Person": "person", "Helmet": "helmet", "Face-mask-medical": "mask"},
        [DeriveRule("Head", ["Helmet"], "no_helmet", 0.2), DeriveRule("Face", ["Face-mask-medical"], "no_mask", 0.3)],
    )
    boxes = [
        Box(0, 0.3, 0.5, 0.2, 0.8),  # person
        Box(1, 0.3, 0.15, 0.08, 0.1),  # head with helmet -> no derived box
        Box(2, 0.3, 0.12, 0.09, 0.06),  # helmet
        Box(1, 0.8, 0.15, 0.08, 0.1),  # bare head -> no_helmet
        Box(3, 0.8, 0.17, 0.05, 0.05),  # face, no mask -> no_mask
        Box(5, 0.5, 0.9, 0.1, 0.1),  # tools -> dropped
    ]
    out = remap_boxes(boxes, src, mapping, SCHEMA)
    names = sorted(SCHEMA[b.cls] for b in out)
    assert names == ["helmet", "no_helmet", "no_mask", "person"]
    no_helmet = next(b for b in out if SCHEMA[b.cls] == "no_helmet")
    assert no_helmet.cx == pytest.approx(0.8)


def test_remap_rejects_unknown_target():
    with pytest.raises(ValueError, match="not in the target schema"):
        remap_boxes([], ["a"], Mapping("x", {"a": "goggles"}), SCHEMA)


def test_assign_splits_carves_seeded_val():
    train = [Path(f"/x/{i}.jpg") for i in range(20)]
    a = assign_splits({"train": train}, 0.25, 7)
    b = assign_splits({"train": train}, 0.25, 7)
    assert len(a["val"]) == 5 and len(a["train"]) == 15
    assert a == b
    assert set(a["val"]).isdisjoint(a["train"])
    kept = assign_splits({"train": train, "val": [Path("/v.jpg")]}, 0.25, 7)
    assert kept["val"] == [Path("/v.jpg")]


def test_merge_end_to_end(tmp_path):
    hhw = make_dataset(
        tmp_path / "hhw",
        ["head", "helmet", "person"],
        {
            "train": [("a", ["0 0.5 0.2 0.1 0.1", "2 0.5 0.5 0.3 0.9"], (10, 0, 0)), ("b", ["1 0.5 0.2 0.1 0.1"], (20, 0, 0))],
            "val": [("c", ["1 0.4 0.2 0.1 0.1"], (30, 0, 0))],
        },
    )
    cppe = make_dataset(
        tmp_path / "cppe",
        ["helmet", "gloves", "Person"],
        {
            "train": [
                ("dup", ["1 0.5 0.5 0.1 0.1"], (10, 0, 0)),
                ("d", ["0 0.5 0.5 0.1 0.1", "1 0.2 0.2 0.1 0.1"], (40, 0, 0)),
                ("e", None, (50, 0, 0)),
            ]
        },
    )
    maps = tmp_path / "maps"
    maps.mkdir()
    hhw_map = {"head": "no_helmet", "helmet": "helmet", "person": "person"}
    (maps / "hhw.yaml").write_text(yaml.safe_dump({"source": "HHW", "license": "PD", "map": hhw_map}))
    cppe_map = {"helmet": "helmet", "Person": "person"}
    (maps / "cppe.yaml").write_text(yaml.safe_dump({"source": "CPPE", "license": "CC BY 4.0", "map": cppe_map}))
    (tmp_path / "classes.yaml").write_text(yaml.safe_dump({"names": SCHEMA}))
    config = {
        "schema": "classes.yaml",
        "val_fraction": 0.34,
        "seed": 1,
        "sources": [
            {"name": "hhw", "data": str(hhw), "mapping": "maps/hhw.yaml"},
            {"name": "cppe", "data": str(cppe), "mapping": "maps/cppe.yaml"},
            {"name": "missing", "data": "nope/data.yaml", "mapping": "maps/cppe.yaml"},
        ],
    }
    out = tmp_path / "merged"
    stats = merge(config, out, root=tmp_path)

    assert stats["sources"]["cppe"]["duplicates_skipped"] == 1  # same bytes as hhw/a
    assert "missing" not in stats["sources"]
    names, splits = load_dataset(out / "data.yaml")
    assert names == SCHEMA
    assert len(splits["train"]) + len(splits["val"]) == 5  # 3 hhw + 2 cppe (one duplicate dropped)
    assert set(stats["sources"]["cppe"]["images"]) == {"train", "val"}  # val carved from train
    assert sum(stats["sources"]["cppe"]["images"].values()) == 2
    assert (out / "labels" / "train" / "hhw_a.txt").read_text().split()[0] == str(SCHEMA.index("no_helmet"))
    assert "CC BY 4.0" in (out / "SOURCES.md").read_text()
    total = sum(stats["totals"][s]["helmet"] for s in stats["totals"])
    assert total == 3


def test_eda_collect_and_plots(tmp_path):
    data = make_dataset(
        tmp_path / "d",
        ["helmet", "no_helmet"],
        {
            "train": [("a", ["0 0.5 0.5 0.1 0.1", "1 0.2 0.2 0.6 0.6"], (1, 2, 3)), ("b", [], (4, 5, 6))],
            "val": [("c", ["0 0.5 0.5 0.9 0.9"], (7, 8, 9))],
        },
    )
    result = eda.collect(data)
    assert result["splits"]["train"]["instances"] == {"helmet": 1, "no_helmet": 1}
    assert result["splits"]["train"]["background_images"] == 1
    assert result["cooccurrence"][0][1] == 1
    assert result["boxes_per_image"]["max"] == 2
    assert set(result["box_size_share"]) == {"small", "medium", "large"}
    files = eda.plot(result, tmp_path)
    assert {"class_counts.png", "boxes_per_image.png", "box_sizes.png", "cooccurrence.png"} <= set(files)
    assert "| helmet |" in eda.summary_md(result, files)


def _metrics(name, m5095, ms, dev="cpu-x"):
    return {
        "name": name,
        "overall": {"precision": 0.8, "recall": 0.6, "f1": 0.69, "mAP50": 0.7, "mAP50_95": m5095},
        "per_class": {"helmet": {"mAP50_95": m5095}},
        "latency_batch1": {"mean_ms": ms, "fps": 1000 / ms},
        "device_name": dev,
        "training": {"base_model": f"{name}.pt", "epochs_completed": 10},
    }


def test_compare_tables_and_plots(tmp_path):
    for name, m, ms in [("a", 0.4, 40), ("b", 0.5, 60)]:
        (tmp_path / name).mkdir()
        (tmp_path / name / "metrics.json").write_text(json.dumps(_metrics(name, m, ms)))
    runs = compare.load_runs(None, tmp_path)
    assert [r["name"] for r in runs] == ["b", "a"]  # best mAP50-95 first
    compare.write_tables(runs, tmp_path)
    md = (tmp_path / "comparison.md").read_text()
    assert "| b | b.pt |" in md and "mAP50-95 per class" in md
    assert (tmp_path / "comparison.csv").read_text().count("\n") == 3
    assert set(compare.plot(runs, tmp_path)) == {"accuracy_vs_latency.png", "per_class_map.png"}
