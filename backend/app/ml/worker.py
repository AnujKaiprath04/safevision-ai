"""Vision worker process: runs one CameraRunner per enabled camera.

    python -m app.ml.worker

Every few seconds (or at once, when the API publishes on `vision:control`) it
compares the cameras in MongoDB with the running threads and starts, stops or
restarts them. Zone edits are applied to running cameras without a restart.
"""

import signal
import threading
import time
from collections import defaultdict
from datetime import datetime
from typing import Any

from pymongo import MongoClient
from redis import Redis

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.ml.detector import Detection, Detector, resolve_model_path
from app.ml.fall import PoseFallConfirmer
from app.ml.incidents import IncidentWriter
from app.ml.keys import (
    CONTROL_CHANNEL,
    FRAME_TTL_SECONDS,
    SNAPSHOT_TTL_SECONDS,
    STATUS_TTL_SECONDS,
    frame_key,
    snapshot_key,
    status_key,
)
from app.ml.rules import RuleEngine, RuleSettings
from app.ml.runner import CameraConfig, CameraRunner
from app.services import settings_service
from app.services.storage import path_for

log = get_logger("vision")

RECONCILE_SECONDS = 5.0


class RedisMongoPublisher:
    """Frames and status to Redis; detections buffered and bulk-inserted into MongoDB."""

    def __init__(self, redis: Redis, db: Any) -> None:
        self.redis = redis
        self.db = db
        self._buffer: list[dict] = []
        self._lock = threading.Lock()

    def frame(self, camera_id: str, annotated: bytes, raw: bytes | None) -> None:
        pipe = self.redis.pipeline()
        pipe.set(frame_key(camera_id), annotated, ex=FRAME_TTL_SECONDS)
        if raw is not None:
            pipe.set(snapshot_key(camera_id), raw, ex=SNAPSHOT_TTL_SECONDS)
        pipe.execute()

    def status(self, camera_id: str, fields: dict[str, Any]) -> None:
        key = status_key(camera_id)
        pipe = self.redis.pipeline()
        pipe.hset(key, mapping={k: str(v) for k, v in fields.items()})
        pipe.expire(key, STATUS_TTL_SECONDS)
        pipe.execute()

    def detections(self, camera_id: str, ts: datetime, dets: list[Detection], model: str) -> None:
        from bson import ObjectId

        docs = [
            {
                "camera_id": ObjectId(camera_id),
                "frame_ts": ts,
                "track_id": d.track_id,
                "class_name": d.class_name,
                "confidence": d.confidence,
                "bbox": list(d.bbox),
                "zone_ids": [ObjectId(z) for z in d.zone_ids],
                "model_version": model,
            }
            for d in dets
        ]
        if docs:
            with self._lock:
                self._buffer.extend(docs)

    def flush(self) -> int:
        with self._lock:
            batch, self._buffer = self._buffer, []
        if batch:
            self.db.detections.insert_many(batch, ordered=False)
        return len(batch)


def camera_config(cam: dict, zones: list[dict]) -> CameraConfig:
    source: str | int = cam["source_uri"]
    if cam["source_type"] == "file":
        source = str(path_for(cam["source_uri"]))
    elif cam["source_type"] == "device":
        source = int(cam["source_uri"])
    return CameraConfig(
        id=str(cam["_id"]),
        name=cam["name"],
        source_type=cam["source_type"],
        source=source,
        fps_target=int(cam.get("fps_target", 5)),
        version=str(cam.get("updated_at")),
        zones=zones,
    )


class VisionWorker:
    def __init__(self) -> None:
        s = get_settings()
        self.settings = s
        self.db = MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]
        self.redis = Redis.from_url(s.redis_url)
        self.publisher = RedisMongoPublisher(self.redis, self.db)
        model_file, _ = resolve_model_path(s.model_path, s.fallback_model)
        self.incidents = IncidentWriter(self.redis, self.db, model_file, s.detect_imgsz, heatmaps=s.enable_heatmaps)
        self.runtime: dict[str, Any] = settings_service.defaults(s)
        self.runtime_version = -1
        self.rule_settings = RuleSettings()
        self.apply_runtime(settings_service.load_sync(self.db))
        self.runners: dict[str, CameraRunner] = {}
        self.wake = threading.Event()
        self.stopping = threading.Event()

    def apply_runtime(self, rt: dict[str, Any]) -> bool:
        """Use the Settings-page values. Returns True when they changed (cameras then restart)."""
        if rt["version"] == self.runtime_version:
            return False
        self.runtime, self.runtime_version = rt, rt["version"]
        self.rule_settings = RuleSettings(
            window=rt["rule_window_frames"],
            min_hits=rt["rule_min_hits"],
            cooldown_s=rt["alert_cooldown_seconds"],
            min_confidence=rt["alert_min_confidence"],
            near_miss_distance=rt["near_miss_distance"],
            near_miss_depth_check=rt["near_miss_depth_check"],
        )
        self.incidents.risk_weights = rt["risk_weights"]
        self.incidents.heatmaps = rt["enable_heatmaps"]
        if self.incidents.explainer is not None:
            path, _ = resolve_model_path(self.model_path(), self.settings.fallback_model)
            self.incidents.explainer.use_model(path)
        log.info("runtime_settings_applied", version=rt["version"], model=rt["active_model"])
        return True

    def model_path(self) -> str:
        return str(settings_service.model_dir(self.settings) / self.runtime["active_model"])

    def make_detector(self) -> Detector:
        s = self.settings
        return Detector(self.model_path(), s.fallback_model, self.runtime["detect_confidence"], s.detect_imgsz)

    def reconcile(self) -> None:
        self.apply_runtime(settings_service.load_sync(self.db))
        cams = {str(c["_id"]): c for c in self.db.cameras.find({"enabled": True})}
        zones_by_cam: dict[str, list[dict]] = defaultdict(list)
        for z in self.db.zones.find({"camera_id": {"$in": [c["_id"] for c in cams.values()]}}):
            zones_by_cam[str(z["camera_id"])].append(z)

        # Stop cameras that were deleted, disabled or changed.
        for cid, runner in list(self.runners.items()):
            cam = cams.get(cid)
            if cam is None or runner.cfg.version != self.version_of(cam) or not runner.is_alive():
                runner.stop()
                del self.runners[cid]
                log.info("camera_stopped", camera=cid)

        for cid, cam in cams.items():
            if cid in self.runners:
                self.runners[cid].set_zones(zones_by_cam[cid])  # live zone update
                continue
            pose = PoseFallConfirmer(self.settings.fall_pose_model) if self.settings.fall_pose_model else None
            cfg = camera_config(cam, zones_by_cam[cid])
            cfg.version = self.version_of(cam)
            runner = CameraRunner(
                cfg,
                self.make_detector,
                self.publisher,
                rules=RuleEngine(self.rule_settings, confirm_fall=pose),
                incidents=self.incidents,
                pose=pose,
            )
            runner.start()
            self.runners[cid] = runner
            log.info("camera_started", camera=cid, name=cam["name"])

    def version_of(self, cam: dict) -> str:
        """A camera restarts when its document or the runtime settings change."""
        return f"{cam.get('updated_at')}|settings-{self.runtime_version}"

    def _listen(self) -> None:
        pubsub = self.redis.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(CONTROL_CHANNEL)
        while not self.stopping.is_set():
            msg = pubsub.get_message(timeout=1.0)
            if msg:
                self.wake.set()

    def _flusher(self) -> None:
        while not self.stopping.wait(self.settings.detection_flush_seconds):
            try:
                self.publisher.flush()
            except Exception:  # noqa: BLE001
                log.exception("detection_flush_failed")
            try:
                self.incidents.flush_compliance()
            except Exception:  # noqa: BLE001
                log.exception("compliance_flush_failed")

    def run(self) -> None:
        log.info("vision_worker_started", model=self.settings.model_path)
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._flusher, daemon=True).start()
        while not self.stopping.is_set():
            try:
                self.reconcile()
            except Exception:  # noqa: BLE001 - keep the worker alive if Mongo blips
                log.exception("reconcile_failed")
            self.wake.wait(RECONCILE_SECONDS)
            self.wake.clear()
        for r in self.runners.values():
            r.stop()
        time.sleep(0.5)
        self.publisher.flush()
        self.incidents.flush_compliance()
        log.info("vision_worker_stopped")

    def shutdown(self, *_: Any) -> None:
        self.stopping.set()
        self.wake.set()


def main() -> None:
    s = get_settings()
    configure_logging(s.log_level, json_logs=s.is_production)
    worker = VisionWorker()
    signal.signal(signal.SIGTERM, worker.shutdown)
    signal.signal(signal.SIGINT, worker.shutdown)
    worker.run()


if __name__ == "__main__":
    main()
