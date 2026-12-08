"""Rule engine: turns per-frame detections into alerts.

Four rules:

* missing_ppe      a `no_<item>` box belongs to a person standing in a PPE-required zone
                   that requires <item>.
* restricted_zone  a person's feet are inside a restricted zone.
* fall             a tracked person goes from upright (box taller than wide) to lying
                   (box wider than tall) within a short window; optionally confirmed
                   by a pose model (torso angle).
* near_miss        a person on foot is within `near_miss_distance` body heights of a
                   forklift (feet to forklift box). People whose box lies mostly inside
                   the forklift box are taken to be the operator and are skipped.
                   Depth check (single camera, no 3D): the pair must look about the
                   same distance from the camera, i.e. person height 0.4-2.5x the
                   forklift's and feet within one forklift height of its ground line.
                   This drops workers who only overlap a forklift in the image.

Two filters stop alert spam:

* persistence  a candidate must be seen in `min_hits` of the last `window` frames
               (default 3 of 5, about 0.6 s at 5 FPS), so one bad frame never alerts.
* cooldown     once alerted, the same person + rule (+ zone) stays quiet for
               `cooldown_s` seconds; repeated sightings only update the open incident.

Every alert carries a human-readable rule trace: the exact checks that fired.
The engine is pure Python and has no I/O, so it is unit-tested frame by frame.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from app.ml.detector import Detection
from app.ml.geometry import depth_cues, foot_point, ground_gap, point_in_polygon, same_depth

VIOLATION_ITEM = {
    "no_helmet": "helmet",
    "no_vest": "vest",
    "no_gloves": "gloves",
    "no_boots": "boots",
    "no_goggle": "goggles",
    "no_mask": "mask",
}

VEHICLE_CLASSES = {"forklift"}

# confirm(person) -> (True/False, explanation) or (None, why it could not decide)
FallConfirmer = Callable[[Detection], tuple[bool | None, str]]


@dataclass
class RuleSettings:
    window: int = 5
    min_hits: int = 3
    cooldown_s: float = 60.0
    seen_update_s: float = 5.0  # how often an ongoing incident gets a "still happening" update
    fall_lying_ratio: float = 1.2  # width / height above this = lying
    fall_upright_ratio: float = 0.8  # below this = upright
    fall_window_s: float = 2.0  # the change upright -> lying must happen within this time
    min_confidence: float = 0.0  # sightings below this confidence do not count
    same_subject_iou: float = 0.2  # a new track id overlapping an alerted box this much is the same subject
    near_miss_distance: float = 1.0  # body heights from feet to forklift box; 0 turns the rule off
    near_miss_operator_share: float = 0.6  # a person box this much inside a forklift box is its operator
    near_miss_depth_check: bool = True  # skip pairs at clearly different distances from the camera


@dataclass
class Alert:
    key: tuple
    rule: str
    violation: str
    zone: dict | None
    person: Detection | None
    evidence: Detection
    confidence: float
    first_seen: float
    confirmed_at: float
    trace: list[str] = field(default_factory=list)


@dataclass
class Seen:
    """An already-alerted key that is still being observed."""

    incident_id: str
    at: float
    hits: int


@dataclass
class _Candidate:
    key: tuple
    rule: str
    violation: str
    zone: dict | None
    person: Detection | None
    evidence: Detection
    trace: list[str]


@dataclass
class _KeyState:
    hits: deque  # frame numbers in which the key was seen
    first_seen: float
    alerted_at: float | None = None
    incident_id: str | None = None
    last_update: float = 0.0
    hits_since_update: int = 0
    box: tuple | None = None  # last subject box (person, or the violation box)


def _contains(outer: tuple, inner: tuple) -> float:
    """Share of `inner` box area that lies inside `outer`."""
    ix = max(0.0, min(outer[2], inner[2]) - max(outer[0], inner[0]))
    iy = max(0.0, min(outer[3], inner[3]) - max(outer[1], inner[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return (ix * iy) / area if area > 0 else 0.0


def iou(a: tuple, b: tuple) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _same_subject(a: tuple, b: tuple, s: RuleSettings) -> bool:
    """Boxes overlap enough, or (small, fast-moving boxes) centres are within half a box of each other."""
    if iou(a, b) >= s.same_subject_iou:
        return True
    dx = abs((a[0] + a[2]) - (b[0] + b[2])) / 2
    dy = abs((a[1] + a[3]) - (b[1] + b[3])) / 2
    w = max(a[2] - a[0], b[2] - b[0])
    h = max(a[3] - a[1], b[3] - b[1])
    return dx <= w / 2 and dy <= h / 2


def owner_of(violation: Detection, people: list[Detection]) -> Detection | None:
    """The person whose box contains most of the violation box (at least half of it)."""
    best, best_share = None, 0.5
    for p in people:
        share = _contains(p.bbox, violation.bbox)
        if share >= best_share:
            best, best_share = p, share
    return best


def _fmt_pt(pt: tuple[float, float]) -> str:
    return f"({pt[0]:.2f}, {pt[1]:.2f})"


def _who(person: Detection | None) -> str:
    if person is None:
        return "an unmatched person"
    return f"person #{person.track_id}" if person.track_id is not None else "a person (no track id yet)"


def compliance_counts(dets: list[Detection], zones: list[dict], min_confidence: float = 0.0) -> dict[str, list[int]]:
    """Person-frame compliance for one frame: {zone_id: [people in zone, people without a violation]}.

    Only PPE-required zones count. A person is non-compliant in a zone when they own a violation
    box (at or above `min_confidence`) for an item that zone requires. This is the denominator
    the analytics "compliance %" needs; incidents alone can't give it.
    """
    zmap = {str(z["_id"]): z for z in zones if z.get("active", True) and z.get("zone_type") == "ppe_required"}
    if not zmap:
        return {}
    people = [d for d in dets if d.is_person]
    missing: dict[int, set[str]] = {}  # id(person) -> items they are missing
    for v in dets:
        item = VIOLATION_ITEM.get(v.class_name)
        if item is None or v.confidence < min_confidence:
            continue
        owner = owner_of(v, people)
        if owner is not None:
            missing.setdefault(id(owner), set()).add(item)
    out: dict[str, list[int]] = {}
    for p in people:
        for zid in p.zone_ids:
            z = zmap.get(zid)
            if z is None:
                continue
            row = out.setdefault(zid, [0, 0])
            row[0] += 1
            if not (missing.get(id(p), set()) & set(z.get("required_ppe", []))):
                row[1] += 1
    return out


class RuleEngine:
    def __init__(self, settings: RuleSettings | None = None, confirm_fall: FallConfirmer | None = None) -> None:
        self.s = settings or RuleSettings()
        self.confirm_fall = confirm_fall
        self.frame_no = 0
        self.keys: dict[tuple, _KeyState] = {}
        self.shapes: dict[int, deque] = {}  # track_id -> deque[(t, width/height)]

    # ---- candidates per rule -------------------------------------------------------------

    def _missing_ppe(self, dets: list[Detection], zones: dict[str, dict]) -> list[_Candidate]:
        people = [d for d in dets if d.is_person]
        out = []
        for v in dets:
            item = VIOLATION_ITEM.get(v.class_name)
            if item is None:
                continue
            person = owner_of(v, people)
            if person is not None:
                zone_ids = person.zone_ids
                where = f"feet at {_fmt_pt(foot_point(person.bbox))}"
            else:  # model missed the person: fall back to where the violation box itself is
                pt = foot_point(v.bbox)
                zone_ids = [zid for zid, z in zones.items() if point_in_polygon(pt, z["polygon"])]
                where = f"violation box bottom at {_fmt_pt(pt)}"
            for zid in zone_ids:
                z = zones.get(zid)
                if not z or z.get("zone_type") != "ppe_required" or item not in z.get("required_ppe", []):
                    continue
                track = person.track_id if person and person.track_id is not None else f"box:{round(v.bbox[0], 1)}"
                trace = [
                    f"Detected {v.class_name} ({v.confidence:.0%} confidence)",
                    (
                        f"Matched to {_who(person)} ({person.confidence:.0%}): the {v.class_name} box lies inside their box"
                        if person
                        else "No person box matched; used the violation box position"
                    ),
                    f"{where.capitalize()} inside zone '{z['name']}' (PPE required: {', '.join(z['required_ppe'])})",
                    f"Zone requires {item}, so {v.class_name} is a violation",
                ]
                key = ("missing_ppe", v.class_name, zid, track)
                out.append(_Candidate(key, "missing_ppe", v.class_name, z, person, v, trace))
        return out

    def _restricted(self, dets: list[Detection], zones: dict[str, dict]) -> list[_Candidate]:
        out = []
        for p in dets:
            if not p.is_person:
                continue
            for zid in p.zone_ids:
                z = zones.get(zid)
                if not z or z.get("zone_type") != "restricted":
                    continue
                track = p.track_id if p.track_id is not None else f"box:{round(p.bbox[0], 1)}"
                trace = [
                    f"Detected {_who(p)} ({p.confidence:.0%} confidence)",
                    f"Feet at {_fmt_pt(foot_point(p.bbox))} inside restricted zone '{z['name']}'",
                    "Nobody may enter a restricted zone",
                ]
                out.append(_Candidate(("restricted_zone", zid, track), "restricted_zone", "restricted_zone", z, p, p, trace))
        return out

    def _falls(self, now: float, dets: list[Detection], zones: dict[str, dict]) -> list[_Candidate]:
        out = []
        live = set()
        for p in dets:
            if not p.is_person or p.track_id is None:
                continue
            live.add(p.track_id)
            w, h = p.bbox[2] - p.bbox[0], p.bbox[3] - p.bbox[1]
            ratio = w / h if h > 0 else 0.0
            hist = self.shapes.setdefault(p.track_id, deque(maxlen=60))
            hist.append((now, ratio))
            if ratio < self.s.fall_lying_ratio:
                continue
            upright = [t for t, r in hist if r <= self.s.fall_upright_ratio and now - t <= self.s.fall_window_s]
            if not upright:
                continue
            trace = [
                f"Tracked {_who(p)} ({p.confidence:.0%} confidence)",
                f"Box went from upright (width/height ≤ {self.s.fall_upright_ratio}) to lying "
                f"(now {ratio:.2f} ≥ {self.s.fall_lying_ratio}) within {now - min(upright):.1f} s",
            ]
            if self.confirm_fall is not None:
                ok, why = self.confirm_fall(p)
                if ok is False:
                    continue
                trace.append(f"Pose check: {why}")
            zone = next((zones[z] for z in p.zone_ids if z in zones), None)
            out.append(_Candidate(("fall", p.track_id), "fall", "fall", zone, p, p, trace))
        for tid in list(self.shapes):
            if tid not in live and now - self.shapes[tid][-1][0] > 10:
                del self.shapes[tid]
        return out

    def _near_miss(self, dets: list[Detection], zones: dict[str, dict], aspect: float) -> list[_Candidate]:
        limit = self.s.near_miss_distance
        vehicles = [d for d in dets if d.class_name in VEHICLE_CLASSES and d.confidence >= self.s.min_confidence]
        if limit <= 0 or not vehicles:
            return []
        out = []
        for p in dets:
            if not p.is_person:
                continue
            if any(_contains(v.bbox, p.bbox) >= self.s.near_miss_operator_share for v in vehicles):
                continue  # riding or driving the forklift
            nearby = [v for v in vehicles if not self.s.near_miss_depth_check or same_depth(p.bbox, v.bbox)]
            if not nearby:
                continue  # every forklift is clearly nearer to or farther from the camera
            gap, v = min(((ground_gap(p.bbox, v.bbox, aspect), v) for v in nearby), key=lambda x: x[0])
            if gap > limit:
                continue
            track = p.track_id if p.track_id is not None else f"box:{round(p.bbox[0], 1)}"
            trace = [
                f"Detected {_who(p)} ({p.confidence:.0%}) and a {v.class_name} ({v.confidence:.0%})",
                f"Person is on foot: less than {self.s.near_miss_operator_share:.0%} of their box "
                f"is inside the {v.class_name} box",
                f"Feet at {_fmt_pt(foot_point(p.bbox))} are {gap:.2f} body heights from the {v.class_name} (limit {limit:.2f})",
            ]
            if self.s.near_miss_depth_check:
                ratio, offset = depth_cues(p.bbox, v.bbox)
                trace.append(
                    f"Similar distance from the camera: person is {ratio:.2f}x the {v.class_name}'s height "
                    f"and stands {abs(offset):.2f} {v.class_name} heights from its ground line"
                )
            zone = next((zones[z] for z in p.zone_ids if z in zones), None)
            out.append(_Candidate(("near_miss", track), "near_miss", "near_miss", zone, p, p, trace))
        return out

    # ---- main entry ---------------------------------------------------------------------

    def update(
        self, now: float, dets: list[Detection], zones: list[dict], aspect: float = 16 / 9
    ) -> tuple[list[Alert], list[Seen]]:
        """Feed one frame. `now` is wall-clock seconds, `aspect` the frame's width / height.

        Returns (new alerts, updates for open incidents).
        """
        self.frame_no += 1
        zmap = {str(z["_id"]): z for z in zones if z.get("active", True)}
        candidates = self._missing_ppe(dets, zmap) + self._restricted(dets, zmap) + self._falls(now, dets, zmap)
        candidates += self._near_miss(dets, zmap, aspect)
        candidates = [c for c in candidates if c.evidence.confidence >= self.s.min_confidence]

        alerts: list[Alert] = []
        seen: list[Seen] = []
        for c in {c.key: c for c in candidates}.values():
            st = self.keys.get(c.key)
            if st is None:
                st = self.keys[c.key] = _KeyState(hits=deque(maxlen=self.s.window), first_seen=now)
            st.hits.append(self.frame_no)
            st.box = (c.person or c.evidence).bbox
            if st.alerted_at is None:
                self._adopt_if_same_subject(c.key, st, now)
            recent = sum(1 for f in st.hits if f > self.frame_no - self.s.window)

            if st.alerted_at is not None and now - st.alerted_at < self.s.cooldown_s:
                st.hits_since_update += 1
                if st.incident_id and now - st.last_update >= self.s.seen_update_s:
                    seen.append(Seen(st.incident_id, now, st.hits_since_update))
                    st.last_update, st.hits_since_update = now, 0
                continue
            if recent < self.s.min_hits:
                continue
            if st.alerted_at is not None:  # cooldown over and still happening: a fresh incident
                st.first_seen = st.alerted_at + self.s.cooldown_s
            persistence = now - st.first_seen
            trace = [
                *c.trace,
                f"Seen in {recent} of the last {self.s.window} frames (needs {self.s.min_hits}) over {persistence:.1f} s",
                f"No alert for this {('person and ' if c.person else '')}rule in the last {self.s.cooldown_s:.0f} s",
            ]
            alerts.append(
                Alert(
                    key=c.key,
                    rule=c.rule,
                    violation=c.violation,
                    zone=c.zone,
                    person=c.person,
                    evidence=c.evidence,
                    confidence=c.evidence.confidence,
                    first_seen=st.first_seen,
                    confirmed_at=now,
                    trace=trace,
                )
            )
            st.alerted_at, st.incident_id, st.last_update, st.hits_since_update = now, None, now, 0

        # Forget keys that have not been seen for a full window and are out of cooldown.
        for key, st in list(self.keys.items()):
            stale = st.hits[-1] <= self.frame_no - self.s.window
            cooling = st.alerted_at is not None and now - st.alerted_at < self.s.cooldown_s
            if stale and not cooling:
                del self.keys[key]
        return alerts, seen

    def _adopt_if_same_subject(self, key: tuple, st: _KeyState, now: float) -> None:
        """Tracker ids churn (occlusion, video loops), and untracked keys use box positions.

        If another key for the same rule, violation and zone alerted recently and its last box
        overlaps this one, it is the same subject: share its incident instead of opening a new one.
        """
        for other_key, other in self.keys.items():
            if other_key == key or other_key[:-1] != key[:-1] or other.alerted_at is None or other.box is None:
                continue
            if now - other.alerted_at >= self.s.cooldown_s or not _same_subject(other.box, st.box, self.s):
                continue
            st.alerted_at, st.incident_id, st.last_update = other.alerted_at, other.incident_id, other.last_update
            st.first_seen = other.first_seen
            return

    def attach_incident(self, key: tuple, incident_id: str) -> None:
        """Called after the incident is stored, so later sightings update it."""
        st = self.keys.get(key)
        if st is not None:
            st.incident_id = incident_id
