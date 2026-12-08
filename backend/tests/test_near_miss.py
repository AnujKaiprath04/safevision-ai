"""Worker-forklift near-miss rule and its geometry."""

import math

import pytest

from app.ml.detector import Detection
from app.ml.geometry import ground_gap
from app.ml.incidents import VIOLATION_LABELS
from app.ml.risk import HAZARD
from app.ml.rules import RuleEngine, RuleSettings

FORKLIFT = (0.5, 0.4, 0.8, 0.9)


def walker(x1, tid=1, height=0.4, bottom=0.9):
    return Detection("Person", 0.9, (x1, bottom - height, x1 + 0.1, bottom), track_id=tid)


def forklift(box=FORKLIFT, conf=0.8):
    return Detection("forklift", conf, box)


def feed(engine, frames, aspect=1.0):
    out = []
    for i, dets in enumerate(frames):
        alerts, _ = engine.update(1000 + i * 0.2, dets, [], aspect=aspect)
        out += alerts
    return out


def test_ground_gap_zero_when_feet_touch_box():
    assert ground_gap((0.55, 0.5, 0.65, 0.9), FORKLIFT) == 0


def test_ground_gap_in_body_heights_and_aspect():
    # feet at x=0.35, forklift starts at 0.5: 0.15 wide; person 0.3 tall -> 0.5 heights
    p = (0.3, 0.6, 0.4, 0.9)
    assert ground_gap(p, FORKLIFT) == pytest.approx(0.5)
    # a wide frame stretches horizontal distance
    assert ground_gap(p, FORKLIFT, aspect=2.0) == pytest.approx(1.0)
    # diagonal: feet below and left of the box
    q = (0.3, 0.7, 0.4, 1.0)
    assert ground_gap(q, FORKLIFT) == pytest.approx(math.hypot(0.15, 0.1) / 0.3)


def test_ground_gap_degenerate_person():
    assert ground_gap((0.1, 0.5, 0.2, 0.5), FORKLIFT) == float("inf")


def test_near_miss_alerts_after_persistence():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3))
    alerts = feed(eng, [[walker(0.35), forklift()]] * 3)  # feet 0.1 wide, 0.4 tall -> 0.25 heights
    assert len(alerts) == 1
    a = alerts[0]
    assert (a.rule, a.violation, a.key) == ("near_miss", "near_miss", ("near_miss", 1))
    assert any("0.25 body heights" in line for line in a.trace)
    assert any("on foot" in line for line in a.trace)


def test_far_person_and_off_switch():
    far = [[walker(0.0), forklift()]] * 5  # feet at 0.05, 0.45 away = 1.1 heights
    assert feed(RuleEngine(RuleSettings(window=5, min_hits=3)), far) == []
    assert len(feed(RuleEngine(RuleSettings(window=5, min_hits=3, near_miss_distance=1.5)), far)) == 1
    near = [[walker(0.35), forklift()]] * 5
    assert feed(RuleEngine(RuleSettings(window=5, min_hits=3, near_miss_distance=0)), near) == []


def test_operator_inside_forklift_is_ignored():
    driver = Detection("Person", 0.9, (0.6, 0.45, 0.7, 0.75), track_id=2)
    assert feed(RuleEngine(RuleSettings(window=5, min_hits=3)), [[driver, forklift()]] * 5) == []


def test_no_forklift_or_low_confidence_forklift_is_silent():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, min_confidence=0.5))
    assert feed(eng, [[walker(0.35)]] * 5) == []
    assert feed(eng, [[walker(0.35), forklift(conf=0.3)]] * 5) == []


def test_near_miss_cooldown_and_nearest_forklift():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, cooldown_s=60))
    far_lift = forklift((0.0, 0.0, 0.05, 0.05))
    alerts = feed(eng, [[walker(0.35), far_lift, forklift()]] * 10)
    assert len(alerts) == 1
    assert any("0.25 body heights" in line for line in alerts[0].trace)


def test_labels_and_hazard():
    assert VIOLATION_LABELS["near_miss"] == "Near miss with forklift"
    assert HAZARD["near_miss"] > HAZARD["no_helmet"]


def test_depth_cues_and_same_depth():
    from app.ml.geometry import depth_cues, same_depth

    ratio, offset = depth_cues((0.4, 0.5, 0.45, 0.9), FORKLIFT)
    assert ratio == pytest.approx(0.8) and offset == pytest.approx(0.0)
    assert same_depth((0.4, 0.5, 0.45, 0.9), FORKLIFT)
    # small and standing high in the frame = far behind the forklift
    assert not same_depth((0.55, 0.35, 0.57, 0.45), FORKLIFT)
    assert depth_cues((0, 0, 1, 0), FORKLIFT) == (0.0, float("inf"))


def test_person_far_behind_forklift_is_suppressed_by_depth_check():
    behind = [[walker(0.55, height=0.1, bottom=0.45), forklift()]] * 5
    assert feed(RuleEngine(RuleSettings(window=5, min_hits=3)), behind) == []
    off = RuleEngine(RuleSettings(window=5, min_hits=3, near_miss_depth_check=False))
    assert len(feed(off, behind)) == 1


def test_trace_mentions_depth_cue():
    alerts = feed(RuleEngine(RuleSettings(window=5, min_hits=3)), [[walker(0.35), forklift()]] * 5)
    assert any("Similar distance from the camera" in line for line in alerts[0].trace)
