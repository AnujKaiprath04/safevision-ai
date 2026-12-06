"""phase8_tables builds the seed and cross-dataset tables from metrics.json files."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))

import phase8_tables as t  # noqa: E402


def put(root: Path, name: str, overall: float, per_class: dict | None = None, latency: float = 5.0) -> None:
    d = root / name
    d.mkdir(parents=True)
    (d / "metrics.json").write_text(
        json.dumps(
            {
                "name": name,
                "params_m": 3.1,
                "device_name": "Tesla T4",
                "overall": {"precision": 0.8, "recall": 0.7, "mAP50": 0.75, "mAP50_95": overall},
                "per_class": {k: {"mAP50_95": v} for k, v in (per_class or {}).items()},
                "latency_batch1": {"mean_ms": latency},
                "training": {"epochs_completed": 80},
            }
        )
    )


def test_fair_table_mean_sd_and_order(tmp_path: Path):
    put(tmp_path, "fair-yolov8n-s0", 0.50)
    put(tmp_path, "fair-yolov8n-s1", 0.52)
    put(tmp_path, "fair-yolo26n-s0", 0.60)
    put(tmp_path, "fair-yolo26n-s1", 0.60)
    data = t.fair_table(tmp_path)
    assert list(data) == ["yolo26n", "yolov8n"]  # best first
    md = (tmp_path / "fair-comparison" / "RESULTS.md").read_text()
    assert "0.510 ± 0.014" in md and "Tesla T4" in md


def test_cross_table_shared_classes(tmp_path: Path):
    put(tmp_path, "xd-cppe-on-sh17", 0.3, {"person": 0.6, "helmet": 0.4, "no_helmet": 0.2, "vest": 0.2})
    put(tmp_path, "xd-merged-on-sh17", 0.4, {"person": 0.7, "helmet": 0.5, "no_helmet": 0.3, "vest": 0.3, "no_mask": 0.25})
    data = t.cross_table(tmp_path)
    assert data["cppe -> sh17"]["shared_classes_mAP50_95"] == 0.35
    assert data["merged -> sh17"]["no_mask"] == 0.25
    assert "n/a" in (tmp_path / "cross-domain" / "RESULTS.md").read_text()


def test_no_runs(tmp_path: Path):
    assert t.fair_table(tmp_path) is None and t.cross_table(tmp_path) is None
