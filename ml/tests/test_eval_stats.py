"""Tests for the evaluation statistics and the real-footage scoring (pure functions, no model needed)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from real_footage import Event, read_labels, score_video  # noqa: E402
from stats import bootstrap_ci, bootstrap_diff, fmt_p, paired_bootstrap  # noqa: E402


def mean(xs):
    return sum(xs) / len(xs)


def test_bootstrap_ci_contains_the_mean_and_narrows_with_more_data():
    small = [0, 1] * 10
    big = [0, 1] * 500
    lo_s, hi_s = bootstrap_ci(small, mean)
    lo_b, hi_b = bootstrap_ci(big, mean)
    assert lo_s < 0.5 < hi_s and lo_b < 0.5 < hi_b
    assert (hi_b - lo_b) < (hi_s - lo_s) / 3


def test_bootstrap_is_reproducible():
    assert bootstrap_ci([1, 2, 3, 9], mean) == bootstrap_ci([1, 2, 3, 9], mean)


def test_paired_bootstrap_detects_a_consistent_difference():
    a = [1.0] * 40
    b = [0.0] * 30 + [1.0] * 10
    d, lo, hi, p = paired_bootstrap(a, b, mean)
    assert d == pytest.approx(0.75)
    assert lo > 0 and p < 0.01


def test_paired_bootstrap_sees_no_difference_between_identical_arms():
    a = [0, 1, 1, 0, 1] * 8
    d, lo, hi, p = paired_bootstrap(a, list(a), mean)
    assert d == 0 and lo == 0 and hi == 0 and p == 1.0


def test_bootstrap_diff_and_paired_lengths():
    units = [{"a": 1, "b": 0}] * 20
    d, lo, hi, p = bootstrap_diff(units, lambda us: mean([u["a"] - u["b"] for u in us]))
    assert d == 1 and lo == 1
    with pytest.raises(ValueError):
        paired_bootstrap([1, 2], [1], mean)


def test_fmt_p_does_not_print_zero():
    assert fmt_p(0.0).startswith("<")
    assert fmt_p(0.0312) == "0.031"


EVENTS = [Event("v", 10.0, 20.0, "no_helmet"), Event("v", 30.0, 40.0, "no_vest")]


def test_score_video_counts_correct_duplicate_and_false():
    alerts = [(5.0, "no_helmet"), (12.0, "no_helmet"), (15.0, "no_helmet"), (21.5, "no_vest"), (33.0, "no_vest")]
    s = score_video(alerts, EVENTS)
    assert s == {"alerts": 5, "correct": 2, "dup": 1, "false": 2, "events": 2, "found": 2, "delays": [2.0, 3.0]}


def test_score_video_grace_period_and_wrong_violation():
    assert score_video([(21.9, "no_helmet")], EVENTS)["correct"] == 1  # within 2 s grace
    assert score_video([(22.1, "no_helmet")], EVENTS)["false"] == 1
    assert score_video([(15.0, "no_vest")], EVENTS)["false"] == 1  # right time, wrong violation


def test_score_video_clean_clip_has_only_false_alerts():
    s = score_video([(1.0, "no_vest"), (70.0, "no_helmet")], [])
    assert s["false"] == 2 and s["events"] == 0


def test_read_labels(tmp_path: Path):
    p = tmp_path / "labels.csv"
    p.write_text("video,start_s,end_s,violation,note\na.mp4,1,5,no_helmet,x\nb.mp4,,,,\n")
    out = read_labels(p, ["a.mp4", "b.mp4"])
    assert len(out["a.mp4"]) == 1 and out["b.mp4"] == []
    with pytest.raises(ValueError, match="no row"):
        read_labels(p, ["a.mp4", "b.mp4", "c.mp4"])
    p.write_text("video,start_s,end_s,violation,note\na.mp4,5,1,no_helmet,\n")
    with pytest.raises(ValueError, match="start_s"):
        read_labels(p, ["a.mp4"])
    p.write_text("video,start_s,end_s,violation,note\na.mp4,1,5,no_gloves,\n")
    with pytest.raises(ValueError, match="violation"):
        read_labels(p, ["a.mp4"])
