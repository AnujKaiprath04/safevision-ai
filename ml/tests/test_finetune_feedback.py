"""finetune_feedback unpacks the exported zip safely and builds the merged dataset yaml."""

import io
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))

import finetune_feedback as ff  # noqa: E402


def make_zip(path: Path, extra: dict[str, bytes] | None = None) -> Path:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("images/train/fp_a.jpg", b"jpg-a")
        z.writestr("labels/train/fp_a.txt", "5 0.5 0.5 0.2 0.6\n")
        z.writestr("images/train/fp_b.jpg", b"jpg-b")  # no label file: background only
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    path.write_bytes(buf.getvalue())
    return path


def test_unpack_repeats_images_and_labels(tmp_path):
    n = ff.unpack_feedback(make_zip(tmp_path / "fb.zip"), tmp_path / "out", repeat=3)
    assert n == 6
    assert sorted(p.name for p in (tmp_path / "out" / "images").iterdir())[:3] == ["fp_a_r0.jpg", "fp_a_r1.jpg", "fp_a_r2.jpg"]
    assert (tmp_path / "out" / "labels" / "fp_a_r2.txt").read_text() == "5 0.5 0.5 0.2 0.6\n"
    assert (tmp_path / "out" / "labels" / "fp_b_r0.txt").read_text() == ""
    assert not (tmp_path / "out" / "_src").exists()


def test_unpack_rejects_path_traversal(tmp_path):
    bad = make_zip(tmp_path / "bad.zip", {"../../evil.txt": b"x"})
    with pytest.raises(ValueError, match="Unsafe path"):
        ff.unpack_feedback(bad, tmp_path / "out", repeat=1)
    assert not (tmp_path.parent / "evil.txt").exists()


def test_merged_yaml_adds_feedback_to_train_only(tmp_path):
    root = tmp_path / "ds"
    root.mkdir()
    (root / "data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\nnames:\n  0: helmet\n  1: Person\n")
    out = ff.merged_yaml(root / "data.yaml", tmp_path / "fb", tmp_path / "m.yaml")
    cfg = yaml.safe_load(out.read_text())
    assert cfg["train"] == [str(root.resolve() / "images/train"), str(tmp_path / "fb" / "images")]
    assert cfg["val"] == str(root.resolve() / "images/val") and cfg["names"] == {0: "helmet", 1: "Person"}
    control = yaml.safe_load(ff.merged_yaml(root / "data.yaml", None, tmp_path / "c.yaml").read_text())
    assert control["train"] == [str(root.resolve() / "images/train")]
