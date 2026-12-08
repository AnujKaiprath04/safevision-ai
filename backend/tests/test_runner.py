"""Vision pipeline tests with a fake detector and fake video source (no PyTorch needed)."""

import threading
import time
from datetime import UTC, datetime

import cv2
import fakeredis
import numpy as np
import pytest
from bson import ObjectId

from app.ml import annotate
from app.ml.detector import Detection, ModelInfo, resolve_model_path
from app.ml.keys import frame_key, snapshot_key, status_key
from app.ml.runner import CameraConfig, CameraRunner, FrameSource, assign_zones, backoff_delay

ZONE = {"_id": ObjectId(), "name": "Bay", "polygon": [(0.0, 0.5), (0.5, 0.5), (0.5, 1.0), (0.0, 1.0)], "zone_type": "restricted"}


class FakeDetector:
    info = ModelInfo(name="fake-ppe", is_ppe=True, classes=["Person", "no_helmet"])

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, frame):
        self.calls += 1
        return [
            Detection("Person", 0.9, (0.1, 0.4, 0.3, 0.9), track_id=1),  # feet at (0.2, 0.9): inside ZONE
            Detection("Person", 0.8, (0.6, 0.1, 0.8, 0.4), track_id=2),  # feet at (0.7, 0.4): outside
            Detection("no_helmet", 0.7, (0.12, 0.4, 0.2, 0.5)),
        ]


class FakePublisher:
    def __init__(self) -> None:
        self.frames: list[tuple[bytes, bytes | None]] = []
        self.statuses: list[dict] = []
        self.dets: list[list[Detection]] = []
        self.got_frame = threading.Event()

    def frame(self, camera_id, annotated, raw):
        self.frames.append((annotated, raw))
        self.got_frame.set()

    def status(self, camera_id, fields):
        self.statuses.append(fields)

    def detections(self, camera_id, ts, dets, model):
        self.dets.append(dets)


def cfg(**kw) -> CameraConfig:
    base = dict(id=str(ObjectId()), name="Test", source_type="file", source="x.mp4", fps_target=30, version="1", zones=[ZONE])
    return CameraConfig(**{**base, **kw})


class FakeSource:
    def __init__(self, frames=3, fail_after=None):
        self.left = frames
        self.fail_after = fail_after
        self.reads = 0

    def read(self):
        self.reads += 1
        if self.fail_after is not None and self.reads > self.fail_after:
            raise ConnectionError("Stream dropped")
        return np.zeros((360, 640, 3), dtype=np.uint8)

    def close(self):
        pass


def test_backoff_grows_and_caps():
    assert [backoff_delay(i) for i in range(1, 8)] == [1, 2, 4, 8, 16, 30, 30]


def test_assign_zones_uses_feet_and_only_people():
    dets = FakeDetector()(None)
    assign_zones(dets, [ZONE])
    assert dets[0].zone_ids == [str(ZONE["_id"])]
    assert dets[1].zone_ids == []
    assert dets[2].zone_ids == []  # equipment boxes are not assigned


def test_process_draws_and_publishes_jpeg():
    pub = FakePublisher()
    runner = CameraRunner(cfg(), FakeDetector, pub)
    frame = np.zeros((720, 1920, 3), dtype=np.uint8)
    dets = runner.process(frame, FakeDetector(), include_raw=True)
    annotated, raw = pub.frames[0]
    img = cv2.imdecode(np.frombuffer(annotated, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[1] == 1280  # resized to max width
    assert img.sum() > 0  # overlays were drawn on a black frame
    assert raw is not None and cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR).sum() == 0  # raw has no overlays
    assert dets[0].zone_ids


def test_inactive_zones_are_ignored():
    pub = FakePublisher()
    runner = CameraRunner(cfg(zones=[{**ZONE, "active": False}]), FakeDetector, pub)
    dets = runner.process(np.zeros((360, 640, 3), np.uint8), FakeDetector(), include_raw=False)
    assert dets[0].zone_ids == []


def test_runner_goes_online_then_stops():
    pub = FakePublisher()
    runner = CameraRunner(cfg(), FakeDetector, pub, source_factory=lambda c: FakeSource())
    runner.start()
    assert pub.got_frame.wait(5)
    time.sleep(0.2)
    runner.stop()
    runner.join(5)
    states = [s["state"] for s in pub.statuses]
    assert states[0] == "starting" and "online" in states and states[-1] == "offline"
    online = next(s for s in pub.statuses if s["state"] == "online")
    assert online["people"] == 2 and "fake-ppe" in online["model"]
    assert pub.dets and len(pub.dets[0]) == 3


def test_runner_reconnects_after_drop(monkeypatch):
    monkeypatch.setattr("app.ml.runner.backoff_delay", lambda attempt: 0.01)
    pub = FakePublisher()
    opened = []

    def factory(c):
        opened.append(1)
        if len(opened) == 2:
            raise ConnectionError("Cannot open rtsp source")
        return FakeSource(fail_after=2)

    runner = CameraRunner(cfg(source_type="rtsp"), FakeDetector, pub, source_factory=factory)
    runner.start()
    deadline = time.time() + 5
    while len(opened) < 3 and time.time() < deadline:
        time.sleep(0.02)
    runner.stop()
    runner.join(5)
    assert len(opened) >= 3
    assert any(s["state"] == "reconnecting" for s in pub.statuses)


def test_model_load_failure_reports_error():
    pub = FakePublisher()

    def broken():
        raise RuntimeError("weights corrupt")

    runner = CameraRunner(cfg(), broken, pub)
    runner.run()
    assert pub.statuses[-1]["state"] == "error"
    assert "weights corrupt" in pub.statuses[-1]["message"]


def test_frame_source_loops_video_file(tmp_path):
    path = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
    for i in range(5):
        writer.write(np.full((48, 64, 3), i * 40, np.uint8))
    writer.release()
    src = FrameSource(cfg(source=str(path), fps_target=10))
    frames = [src.read() for _ in range(12)]  # more than the 5 in the file
    src.close()
    assert all(f is not None and f.shape == (48, 64, 3) for f in frames)


def test_file_cameras_start_at_different_points(tmp_path):
    path = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
    for i in range(50):
        writer.write(np.full((48, 64, 3), i * 5, np.uint8))
    writer.release()
    starts = set()
    for cam_id in ("cam-a", "cam-b", "cam-c", "cam-d"):
        src = FrameSource(cfg(id=cam_id, source=str(path), fps_target=10))
        starts.add(int(src.cap.get(cv2.CAP_PROP_POS_FRAMES)))
        again = FrameSource(cfg(id=cam_id, source=str(path), fps_target=10))
        assert int(again.cap.get(cv2.CAP_PROP_POS_FRAMES)) == int(src.cap.get(cv2.CAP_PROP_POS_FRAMES))  # stable per camera
        src.close()
        again.close()
    assert len(starts) > 1


def test_frame_source_bad_file_raises():
    with pytest.raises(ConnectionError):
        FrameSource(cfg(source="/nope/missing.mp4"))


def test_resolve_model_path(tmp_path):
    weights = tmp_path / "ppe.pt"
    assert resolve_model_path(str(weights), "yolo26n.pt") == ("yolo26n.pt", False)
    weights.write_bytes(b"x")
    assert resolve_model_path(str(weights), "yolo26n.pt") == (str(weights), True)


def test_violation_colour_and_label():
    d = Detection("no_helmet", 0.7, (0, 0, 1, 1))
    assert d.is_violation and annotate.color_for(d) == annotate.RED
    assert annotate.color_for(Detection("Person", 0.9, (0, 0, 1, 1))) == annotate.BLUE


def test_redis_mongo_publisher(app):
    from pymongo import MongoClient

    from app.core.config import get_settings
    from app.ml.worker import RedisMongoPublisher

    s = get_settings()
    db = MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]
    redis = fakeredis.FakeRedis()
    pub = RedisMongoPublisher(redis, db)
    cid = str(ObjectId())
    pub.frame(cid, b"annotated", b"raw")
    pub.status(cid, {"state": "online", "fps": 4.5})
    det = Detection("Person", 0.9, (0.1, 0.1, 0.2, 0.2), track_id=7, zone_ids=[str(ObjectId())])
    pub.detections(cid, datetime.now(UTC), [det], "fake")
    assert redis.get(frame_key(cid)) == b"annotated" and redis.get(snapshot_key(cid)) == b"raw"
    assert redis.hget(status_key(cid), "state") == b"online" and redis.ttl(status_key(cid)) > 0
    assert pub.flush() == 1 and pub.flush() == 0
    doc = db.detections.find_one({"camera_id": ObjectId(cid)})
    assert doc["track_id"] == 7 and doc["class_name"] == "Person" and len(doc["zone_ids"]) == 1
    db.client.close()


class FakeSink:
    def __init__(self) -> None:
        self.created: list = []
        self.seen_calls: list = []

    def create(self, alert, camera_id, camera_name, clean, frame_ts, model, dets=None):
        self.created.append((alert, clean.shape, model))
        self.dets = dets
        return f"inc-{len(self.created)}"

    def seen(self, incident_id, at, hits):
        self.seen_calls.append(incident_id)

    def compliance(self, camera_id, frame_ts, counts):
        self.compliance_calls = [*getattr(self, "compliance_calls", []), counts]


def test_runner_turns_detections_into_incidents():
    from app.ml.rules import RuleEngine, RuleSettings

    sink = FakeSink()
    runner = CameraRunner(
        cfg(), lambda: FakeDetector(), FakePublisher(), rules=RuleEngine(RuleSettings(window=3, min_hits=2)), incidents=sink
    )
    det = FakeDetector()
    frame = np.zeros((240, 320, 3), np.uint8)
    created = []
    for i in range(3):
        dets = runner.process(frame.copy(), det, include_raw=False)
        created += runner.apply_rules(dets, datetime.fromtimestamp(1000 + i * 0.2, UTC), "fake-ppe")
    assert created == ["inc-1"]  # person #1 stands in the restricted zone ZONE
    alert, shape, model = sink.created[0]
    assert alert.rule == "restricted_zone" and alert.person.track_id == 1
    assert shape == (240, 320, 3) and model == "fake-ppe"


def test_runner_without_rules_creates_nothing():
    runner = CameraRunner(cfg(), lambda: FakeDetector(), FakePublisher())
    dets = runner.process(np.zeros((240, 320, 3), np.uint8), FakeDetector(), include_raw=False)
    assert runner.apply_rules(dets, datetime.now(UTC), "m") == []
