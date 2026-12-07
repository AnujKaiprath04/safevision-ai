"""Worker side of incidents: build the document, store it, announce it, explain it.

Order matters for latency. When a rule fires:
  1. the snapshot (frame + red box) is written to storage      (~5 ms)
  2. the incident is inserted into MongoDB                      (~2 ms)
  3. an `incident.created` event is published on Redis          (<1 ms)
     -> every API process relays it to browsers over WebSocket
  4. the EigenCAM heatmap is computed in a background thread    (~150-250 ms on CPU)
     -> the incident is updated and `incident.updated` is published
so the heatmap never delays the alert.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from bson import ObjectId
from pymongo import UpdateOne

from app.core.logging import get_logger
from app.ml import annotate
from app.ml.detector import Detection
from app.ml.keys import INCIDENT_CHANNEL
from app.ml.risk import compute_risk
from app.ml.rules import Alert
from app.services.storage import path_for

log = get_logger(__name__)

RULE_LABELS = {
    "missing_ppe": "Missing PPE",
    "restricted_zone": "Restricted zone",
    "fall": "Possible fall",
    "near_miss": "Forklift near miss",
}
VIOLATION_LABELS = {
    "no_helmet": "No helmet",
    "no_vest": "No vest",
    "no_gloves": "No gloves",
    "no_boots": "No boots",
    "no_goggle": "No goggles",
    "no_mask": "No mask",
    "restricted_zone": "Entered restricted zone",
    "fall": "Person down",
    "near_miss": "Near miss with forklift",
}


def frame_detections(dets: list[Detection]) -> list[dict[str, Any]]:
    return [
        {"class_name": d.class_name, "confidence": round(d.confidence, 4), "bbox": [round(v, 5) for v in d.bbox]} for d in dets
    ]


def build_incident(
    alert: Alert,
    camera_id: str,
    camera_name: str,
    frame_ts: datetime,
    model: str,
    repeats_24h: int,
    risk_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """The MongoDB document for a new incident (pure function, unit-tested)."""
    zone = alert.zone or {}
    persistence = max(0.0, alert.confirmed_at - alert.first_seen)
    risk = compute_risk(alert.violation, zone.get("criticality"), alert.confidence, persistence, repeats_24h, risk_weights)
    trace = [*alert.trace, f"Risk {risk['score']} ({risk['severity']}): see the breakdown"]
    oid = ObjectId()
    now = datetime.now(UTC)
    return {
        "_id": oid,
        "camera_id": ObjectId(camera_id),
        "camera_name": camera_name,
        "zone_id": zone.get("_id"),
        "zone_name": zone.get("name"),
        "zone_type": zone.get("zone_type"),
        "rule": alert.rule,
        "violation": alert.violation,
        "title": VIOLATION_LABELS.get(alert.violation, alert.violation),
        "track_id": alert.person.track_id if alert.person else None,
        "confidence": alert.confidence,
        "bbox": list(alert.evidence.bbox),
        "person_bbox": list(alert.person.bbox) if alert.person else None,
        "risk": risk,
        "severity": risk["severity"],
        "risk_score": risk["score"],
        "status": "open",
        "acknowledged_at": None,
        "closed_at": None,
        "first_seen": datetime.fromtimestamp(alert.first_seen, UTC),
        "detected_at": frame_ts,
        "created_at": now,
        "updated_at": now,
        "last_seen": frame_ts,
        "sightings": 1,
        "rule_trace": trace,
        "model_version": model,
        "snapshot_key": f"incidents/{oid}/snapshot.jpg",
        # The clean frame and everything the model saw in it: if an officer marks the incident a false
        # positive, this becomes a retraining example (see app.scripts.export_feedback).
        "frame_key": None,
        "frame_detections": [],
        "heatmap_key": None,
        "xai": None,
        "timings": {
            "persistence_s": round(persistence, 2),
            "detect_to_store_ms": round((now - frame_ts).total_seconds() * 1000, 1),
        },
        "delivery": None,
        "history": [{"action": "created", "at": now, "by": None, "by_name": "SafeVision", "note": None}],
        "feedback": None,
    }


COMPLIANCE_BUCKET_MIN = 15  # fine enough for half- and quarter-hour time zones (IST is UTC+5:30)


def compliance_bucket(ts: datetime) -> datetime:
    return ts.replace(minute=ts.minute - ts.minute % COMPLIANCE_BUCKET_MIN, second=0, microsecond=0)


def event_payload(doc: dict[str, Any], kind: str = "incident.created") -> str:
    """Compact JSON for the WebSocket: enough for a toast and to refresh lists."""
    return json.dumps(
        {
            "type": kind,
            "published_at": datetime.now(UTC).isoformat(),
            "incident": {
                "id": str(doc["_id"]),
                "camera_id": str(doc["camera_id"]),
                "camera_name": doc.get("camera_name"),
                "zone_name": doc.get("zone_name"),
                "rule": doc.get("rule"),
                "violation": doc.get("violation"),
                "title": doc.get("title"),
                "severity": doc.get("severity"),
                "risk_score": doc.get("risk_score"),
                "status": doc.get("status"),
                "detected_at": doc["detected_at"].isoformat() if doc.get("detected_at") else None,
                "has_heatmap": bool(doc.get("heatmap_key")),
            },
        }
    )


def _write_jpeg(key: str, img: np.ndarray, quality: int = 85) -> None:
    path = path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(annotate.encode_jpeg(img, quality))


class Explainer:
    """One background thread with its own copy of the model, so EigenCAM hooks never
    interfere with the camera threads' tracking."""

    def __init__(self, model_path: str, imgsz: int, on_done) -> None:
        self.model_path = model_path
        self.imgsz = imgsz
        self.on_done = on_done
        self.jobs: queue.Queue = queue.Queue(maxsize=50)
        self._cam = None
        threading.Thread(target=self._run, daemon=True, name="explainer").start()

    def use_model(self, model_path: str) -> None:
        """Switch weights (Settings page); the model reloads on the next heatmap."""
        if model_path != self.model_path:
            self.model_path, self._cam = model_path, None

    def submit(self, incident_id: ObjectId, frame: np.ndarray, bbox: tuple) -> None:
        try:
            self.jobs.put_nowait((incident_id, frame, bbox))
        except queue.Full:
            log.warning("explainer_queue_full", incident=str(incident_id))

    def _run(self) -> None:
        from app.ml.xai import EigenCAM, attention_lift, evidence_share, overlay

        while True:
            incident_id, frame, bbox = self.jobs.get()
            try:
                if self._cam is None:
                    from ultralytics import YOLO

                    self._cam = EigenCAM(YOLO(self.model_path), self.imgsz)
                t0 = time.perf_counter()
                cam = self._cam(frame)
                ms = round((time.perf_counter() - t0) * 1000, 1)
                share = evidence_share(cam, bbox)
                key = f"incidents/{incident_id}/heatmap.jpg"
                _write_jpeg(key, overlay(frame, cam))
                xai = {
                    "method": "EigenCAM",
                    "evidence_share": share,
                    "attention_lift": attention_lift(share, bbox),
                    "compute_ms": ms,
                }
                self.on_done(incident_id, key, xai)
            except Exception:  # noqa: BLE001
                log.exception("heatmap_failed", incident=str(incident_id))


class IncidentWriter:
    """Stores incidents (MongoDB + storage) and announces them (Redis pub/sub)."""

    def __init__(self, redis: Any, db: Any, model_path: str | None = None, imgsz: int = 640, heatmaps: bool = True) -> None:
        self.redis = redis
        self.db = db
        self.explainer = Explainer(model_path, imgsz, self._heatmap_done) if model_path else None
        self._compliance: dict[tuple[str, str, datetime], list[int]] = {}
        self._compliance_lock = threading.Lock()
        self.risk_weights: dict[str, float] | None = None  # from runtime settings
        self.heatmaps = heatmaps

    def repeats_24h(self, camera_id: str, violation: str) -> int:
        since = datetime.now(UTC) - timedelta(hours=24)
        return self.db.incidents.count_documents(
            {"camera_id": ObjectId(camera_id), "violation": violation, "created_at": {"$gte": since}}
        )

    def create(
        self,
        alert: Alert,
        camera_id: str,
        camera_name: str,
        clean: np.ndarray,
        frame_ts: datetime,
        model: str,
        dets: list[Detection] | None = None,
    ) -> str:
        repeats = self.repeats_24h(camera_id, alert.violation)
        doc = build_incident(alert, camera_id, camera_name, frame_ts, model, repeats, self.risk_weights)
        _write_jpeg(doc["snapshot_key"], annotate.draw_incident(clean, alert.evidence, alert.person, doc["title"]))
        if dets is not None:
            doc["frame_key"] = f"incidents/{doc['_id']}/frame.jpg"
            doc["frame_detections"] = frame_detections(dets)
            _write_jpeg(doc["frame_key"], clean, 92)
        self.db.incidents.insert_one(doc)
        self.redis.publish(INCIDENT_CHANNEL, event_payload(doc))
        log.info(
            "incident_created",
            incident=str(doc["_id"]),
            camera=camera_id,
            violation=alert.violation,
            severity=doc["severity"],
            score=doc["risk_score"],
            detect_to_store_ms=doc["timings"]["detect_to_store_ms"],
        )
        if self.explainer is not None and self.heatmaps:
            self.explainer.submit(doc["_id"], clean, alert.evidence.bbox)
        return str(doc["_id"])

    def seen(self, incident_id: str, at: float, hits: int) -> None:
        self.db.incidents.update_one(
            {"_id": ObjectId(incident_id)},
            {"$set": {"last_seen": datetime.fromtimestamp(at, UTC)}, "$inc": {"sightings": hits}},
        )

    def compliance(self, camera_id: str, frame_ts: datetime, counts: dict[str, list[int]]) -> None:
        """Add one frame's person counts to its 15-minute bucket (flushed by `flush_compliance`)."""
        bucket = compliance_bucket(frame_ts)
        with self._compliance_lock:
            for zone_id, (people, compliant) in counts.items():
                row = self._compliance.setdefault((camera_id, zone_id, bucket), [0, 0])
                row[0] += people
                row[1] += compliant

    def flush_compliance(self) -> int:
        with self._compliance_lock:
            pending, self._compliance = self._compliance, {}
        if not pending:
            return 0
        ops = [
            UpdateOne(
                {"camera_id": ObjectId(cam), "zone_id": ObjectId(zone), "bucket": bucket},
                {"$inc": {"person_frames": people, "compliant_frames": compliant}},
                upsert=True,
            )
            for (cam, zone, bucket), (people, compliant) in pending.items()
        ]
        self.db.compliance.bulk_write(ops, ordered=False)
        return len(ops)

    def _heatmap_done(self, incident_id: ObjectId, key: str, xai: dict) -> None:
        trace_line = (
            f"EigenCAM: {xai['evidence_share']:.1%} of the model's attention falls inside the flagged box "
            f"({xai['attention_lift']}x what its size alone would get)"
        )
        doc = self.db.incidents.find_one_and_update(
            {"_id": incident_id},
            {"$set": {"heatmap_key": key, "xai": xai, "updated_at": datetime.now(UTC)}, "$push": {"rule_trace": trace_line}},
            return_document=True,
        )
        if doc:
            self.redis.publish(INCIDENT_CHANNEL, event_payload(doc, "incident.updated"))
