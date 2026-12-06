"""Reconcile logic: the worker starts, updates and stops camera threads to match MongoDB."""

from datetime import UTC, datetime

import fakeredis
from bson import ObjectId
from pymongo import MongoClient

from app.core.config import get_settings
from app.ml import worker as worker_mod


class FakeRunner:
    instances: list["FakeRunner"] = []

    def __init__(self, cfg, detector_factory, publisher, rules=None, incidents=None, pose=None):
        self.cfg = cfg
        self.rules, self.incidents, self.pose = rules, incidents, pose
        self.started = self.stopped = False
        self.zone_updates: list[list] = []
        FakeRunner.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def is_alive(self):
        return not self.stopped

    def set_zones(self, zones):
        self.zone_updates.append(zones)


def make_worker(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(worker_mod, "CameraRunner", FakeRunner)
    monkeypatch.setattr(worker_mod, "Redis", type("R", (), {"from_url": staticmethod(lambda url: fakeredis.FakeRedis())}))
    FakeRunner.instances = []
    w = worker_mod.VisionWorker()
    return w, MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]


def cam_doc(**kw):
    now = datetime.now(UTC)
    return {
        "_id": ObjectId(),
        "name": "Cam",
        "source_type": "rtsp",
        "source_uri": "rtsp://x/1",
        "fps_target": 5,
        "enabled": True,
        "updated_at": now,
        **kw,
    }


def test_reconcile_lifecycle(app, monkeypatch):
    w, db = make_worker(monkeypatch)
    assert w.rule_settings.min_hits == get_settings().rule_min_hits
    a, b = cam_doc(name="A"), cam_doc(name="B", enabled=False)
    db.cameras.insert_many([a, b])

    w.reconcile()
    assert set(w.runners) == {str(a["_id"])}  # disabled camera not started
    runner_a = w.runners[str(a["_id"])]
    assert runner_a.started

    # Zone added: applied live, no restart.
    db.zones.insert_one({"camera_id": a["_id"], "name": "Z", "polygon": [[0, 0], [1, 0], [1, 1]]})
    w.reconcile()
    assert w.runners[str(a["_id"])] is runner_a and len(runner_a.zone_updates[-1]) == 1

    # Camera edited: restarted with new config.
    db.cameras.update_one({"_id": a["_id"]}, {"$set": {"fps_target": 10, "updated_at": datetime.now(UTC)}})
    w.reconcile()
    assert runner_a.stopped
    assert w.runners[str(a["_id"])].cfg.fps_target == 10

    # Camera deleted: stopped and removed.
    db.cameras.delete_one({"_id": a["_id"]})
    w.reconcile()
    assert w.runners == {}
    db.client.close()


def test_camera_config_resolves_sources(app):
    file_cfg = worker_mod.camera_config(cam_doc(source_type="file", source_uri="videos/a.mp4"), [])
    assert str(file_cfg.source).endswith("videos/a.mp4") and str(file_cfg.source).startswith("/")
    dev_cfg = worker_mod.camera_config(cam_doc(source_type="device", source_uri="0"), [])
    assert dev_cfg.source == 0
