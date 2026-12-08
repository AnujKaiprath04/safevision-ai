"""SUS scoring follows Brooke (1996)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from sus_score import band, read, score, sus  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[2] / "docs/user-study/results-template.csv"


def test_sus_extremes_and_neutral():
    assert sus([5, 1] * 5) == 100
    assert sus([1, 5] * 5) == 0
    assert sus([3] * 10) == 50


def test_sus_rejects_bad_answers():
    with pytest.raises(ValueError):
        sus([3] * 9)
    with pytest.raises(ValueError):
        sus([0] + [3] * 9)


def test_bands():
    assert band(90) == "excellent" and band(75) == "good" and band(60) == "ok" and band(10) == "worst imaginable"


def test_template_scores_and_is_flagged_as_demo():
    res = score(read(TEMPLATE))
    assert res["participants"] == 3 and res["demo_rows"] == 3
    assert res["per_participant"]["P01"] == 80.0
    lo, hi = res["sus_ci95"]
    assert lo <= res["sus_mean"] <= hi
    assert res["tasks"]["t5"]["unassisted"] == 2
