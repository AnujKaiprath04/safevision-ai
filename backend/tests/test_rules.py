"""Rule engine, risk score and pose geometry: pure functions, frame by frame."""

import numpy as np
import pytest
from bson import ObjectId

from app.ml.detector import Detection
from app.ml.fall import torso_angle
from app.ml.risk import WEIGHTS, compute_risk, severity_for
from app.ml.rules import RuleEngine, RuleSettings, owner_of

PPE_ZONE = {
    "_id": ObjectId(),
    "name": "Work area",
    "polygon": [(0.0, 0.0), (0.6, 0.0), (0.6, 1.0), (0.0, 1.0)],
    "zone_type": "ppe_required",
    "required_ppe": ["helmet", "vest"],
    "criticality": 4,
}
RESTRICTED = {
    "_id": ObjectId(),
    "name": "Crane bay",
    "polygon": [(0.6, 0.0), (1.0, 0.0), (1.0, 1.0), (0.6, 1.0)],
    "zone_type": "restricted",
    "criticality": 5,
}
ZONES = [PPE_ZONE, RESTRICTED]


def person(tid=1, box=(0.1, 0.2, 0.3, 0.9), zones=(PPE_ZONE,)):
    return Detection("Person", 0.9, box, track_id=tid, zone_ids=[str(z["_id"]) for z in zones])


def no_helmet(box=(0.15, 0.2, 0.25, 0.3)):
    return Detection("no_helmet", 0.8, box)


def run(engine, frames, start=1000.0, dt=0.2):
    """Feed frames; return all alerts and seen-updates with the frame index they came from."""
    alerts, seen = [], []
    for i, dets in enumerate(frames):
        a, s = engine.update(start + i * dt, dets, ZONES)
        alerts += [(i, x) for x in a]
        seen += [(i, x) for x in s]
    return alerts, seen


def test_missing_ppe_needs_persistence():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3))
    frames = [[person(), no_helmet()]] * 2 + [[person()]] + [[person(), no_helmet()]]
    alerts, _ = run(eng, frames)
    assert [i for i, _ in alerts] == [3]  # 3rd sighting within the 5-frame window
    a = alerts[0][1]
    assert a.rule == "missing_ppe" and a.violation == "no_helmet"
    assert a.zone["name"] == "Work area" and a.person.track_id == 1
    assert any("inside zone 'Work area'" in line for line in a.trace)
    assert any("3 of the last 5 frames" in line for line in a.trace)
    assert a.confirmed_at - a.first_seen == pytest.approx(0.6)


def test_single_flicker_never_alerts():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3))
    frames = [[person(), no_helmet()], [person()], [person()], [person(), no_helmet()], [person()], [person()]]
    alerts, _ = run(eng, frames)
    assert alerts == []


def test_violation_outside_zone_or_not_required_is_ignored():
    eng = RuleEngine(RuleSettings(window=3, min_hits=1))
    outside = person(zones=())
    gloves = Detection("no_gloves", 0.9, (0.12, 0.6, 0.18, 0.7))  # zone requires helmet + vest only
    alerts, _ = run(eng, [[outside, no_helmet()], [person(), gloves]])
    assert alerts == []


def test_unmatched_violation_uses_its_own_position():
    eng = RuleEngine(RuleSettings(window=1, min_hits=1))
    alerts, _ = run(eng, [[no_helmet(box=(0.1, 0.1, 0.2, 0.2))]])
    assert len(alerts) == 1 and alerts[0][1].person is None
    assert any("No person box matched" in line for line in alerts[0][1].trace)


def test_cooldown_and_seen_updates():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, cooldown_s=60, seen_update_s=5))
    frames = [[person(), no_helmet()]] * 60  # 12 s of continuous violation at 5 FPS
    first, _ = run(eng, frames[:3])
    assert len(first) == 1
    eng.attach_incident(first[0][1].key, "inc-1")
    alerts, seen = run(eng, frames[3:], start=1000.6)
    assert alerts == []  # same person + rule stays quiet during cooldown
    assert [s.incident_id for _, s in seen] == ["inc-1", "inc-1"]  # an update every 5 s
    assert all(s.hits >= 20 for _, s in seen)


def test_new_alert_after_cooldown():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, cooldown_s=1.0))
    alerts, _ = run(eng, [[person(), no_helmet()]] * 12)  # 2.4 s
    assert len(alerts) == 2


def test_different_people_alert_separately():
    eng = RuleEngine(RuleSettings(window=3, min_hits=2))
    p2 = person(tid=2, box=(0.35, 0.2, 0.55, 0.9))
    h2 = no_helmet(box=(0.4, 0.2, 0.5, 0.3))
    alerts, _ = run(eng, [[person(), no_helmet(), p2, h2]] * 2)
    assert sorted(a.person.track_id for _, a in alerts) == [1, 2]


def test_track_id_switch_on_same_person_keeps_one_incident():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, cooldown_s=60, seen_update_s=0.5))
    first, _ = run(eng, [[person(tid=1), no_helmet()]] * 3)
    eng.attach_incident(first[0][1].key, "inc-1")
    moved = person(tid=7, box=(0.12, 0.2, 0.32, 0.9))  # tracker lost #1 and re-acquired as #7
    alerts, seen = run(eng, [[moved, no_helmet(box=(0.17, 0.2, 0.27, 0.3))]] * 5, start=1000.6)
    assert alerts == []
    assert {s.incident_id for _, s in seen} == {"inc-1"}


def test_restricted_zone():
    eng = RuleEngine(RuleSettings(window=3, min_hits=2))
    intruder = person(tid=7, box=(0.7, 0.2, 0.9, 0.9), zones=(RESTRICTED,))
    alerts, _ = run(eng, [[intruder]] * 2)
    assert len(alerts) == 1
    a = alerts[0][1]
    assert a.rule == "restricted_zone" and a.zone["name"] == "Crane bay"


def _fall_frames():
    upright = person(tid=3, box=(0.2, 0.2, 0.3, 0.9), zones=())  # w/h = 0.14
    lying = person(tid=3, box=(0.1, 0.75, 0.5, 0.95), zones=())  # w/h = 2.0
    return [[upright]] * 3 + [[lying]] * 4


def test_fall_from_upright_to_lying():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3))
    alerts, _ = run(eng, _fall_frames())
    assert len(alerts) == 1 and alerts[0][1].rule == "fall"
    assert any("upright" in line and "lying" in line for line in alerts[0][1].trace)


def test_lying_without_prior_upright_is_not_a_fall():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3))
    lying = person(tid=4, box=(0.1, 0.75, 0.5, 0.95), zones=())
    alerts, _ = run(eng, [[lying]] * 8)
    assert alerts == []


@pytest.mark.parametrize(("verdict", "expected"), [(False, 0), (None, 1), (True, 1)])
def test_fall_pose_confirmation(verdict, expected):
    calls = []

    def confirm(p):
        calls.append(p.track_id)
        return verdict, "torso check"

    eng = RuleEngine(RuleSettings(window=5, min_hits=3), confirm_fall=confirm)
    alerts, _ = run(eng, _fall_frames())
    assert len(alerts) == expected and calls
    if expected:
        assert any("Pose check: torso check" in line for line in alerts[0][1].trace)


def test_owner_of_picks_containing_person():
    a = person(tid=1, box=(0.0, 0.0, 0.3, 1.0))
    b = person(tid=2, box=(0.5, 0.0, 0.8, 1.0))
    assert owner_of(no_helmet(box=(0.55, 0.05, 0.65, 0.15)), [a, b]).track_id == 2
    assert owner_of(no_helmet(box=(0.35, 0.05, 0.45, 0.15)), [a, b]) is None


def test_risk_score_breakdown_adds_up():
    r = compute_risk("no_helmet", 4, 0.8, 3.0, 2)
    assert r["score"] == round(sum(f["contribution"] for f in r["factors"]))
    assert {f["name"] for f in r["factors"]} == set(WEIGHTS)
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9
    worst = compute_risk("fall", 5, 1.0, 30, 10)
    assert worst["score"] == 100 and worst["severity"] == "critical"
    mild = compute_risk("no_boots", 1, 0.4, 0.5, 0)
    assert mild["severity"] == "low"
    assert compute_risk("no_vest", None, 0.7, 1, 0)["factors"][1]["value"] == 0.5


def test_severity_bands():
    assert [severity_for(s) for s in (0, 34, 35, 54, 55, 74, 75, 100)] == [
        "low",
        "low",
        "medium",
        "medium",
        "high",
        "high",
        "critical",
        "critical",
    ]


def test_torso_angle():
    k = np.zeros((17, 3))
    k[:, 2] = 1.0
    k[[5, 6], :2] = [[10, 0], [20, 0]]  # shoulders
    k[[11, 12], :2] = [[10, 50], [20, 50]]  # hips straight below -> standing
    assert torso_angle(k) == pytest.approx(0.0)
    k[[11, 12], :2] = [[60, 0], [70, 0]]  # hips level with shoulders -> lying
    assert torso_angle(k) == pytest.approx(90.0)
    k[5, 2] = 0.1
    assert torso_angle(k) is None


def test_low_confidence_sightings_do_not_count():
    eng = RuleEngine(RuleSettings(window=5, min_hits=3, min_confidence=0.85))
    alerts, _ = run(eng, [[person(), no_helmet()]] * 5)  # no_helmet() is 0.8
    assert alerts == []
