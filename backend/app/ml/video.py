"""Offline video analysis: run an uploaded clip through the same detector and alert rules as a live camera.

The whole frame is treated as one PPE zone that requires the items the uploader chose (there are no drawn
zones for a one-off clip), plus the fall rule. Time is video time: a finding at 00:42 means 42 seconds
into the clip. Results:

* `video_findings`: one document per alert (violation, start/end time, confidence, risk, rule trace,
  annotated snapshot), so the officer can jump to it in the player;
* a per-second timeline on the job (people seen, violation boxes by class), drawn as a chart.

The detector is injectable so the loop is tested without PyTorch.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Protocol

import cv2
import numpy as np
from bson import ObjectId

from app.core.logging import get_logger
from app.ml import annotate
from app.ml.detector import Detection, ModelInfo
from app.ml.incidents import RULE_LABELS, VIOLATION_LABELS, _write_jpeg
from app.ml.risk import compute_risk
from app.ml.rules import RuleEngine, RuleSettings
from app.ml.runner import assign_zones

log = get_logger(__name__)

MAX_TIMELINE_POINTS = 600
PROGRESS_EVERY_S = 1.0
VIDEO_ZONE_ID = ObjectId("000000000000000000000001")  # stable id for the synthetic whole-frame zone


class DetectorLike(Protocol):
    info: ModelInfo

    def __call__(self, frame: np.ndarray) -> list[Detection]: ...


class Cancelled(Exception):
    pass


def whole_frame_zone(required_ppe: list[str]) -> dict[str, Any]:
    return {
        "_id": VIDEO_ZONE_ID,
        "name": "Whole frame",
        "zone_type": "ppe_required",
        "required_ppe": required_ppe,
        "criticality": 3,
        "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        "active": True,
    }


def fmt_ts(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def bucket_timeline(per_second: dict[int, dict[str, int]], duration_s: float) -> dict[str, Any]:
    """Per-second counts, merged into at most MAX_TIMELINE_POINTS buckets for long clips."""
    seconds = max(1, int(np.ceil(duration_s)))
    step = max(1, int(np.ceil(seconds / MAX_TIMELINE_POINTS)))
    points = []
    for start in range(0, seconds, step):
        people = 0
        viol: Counter[str] = Counter()
        for s in range(start, min(start + step, seconds)):
            row = per_second.get(s)
            if row:
                people = max(people, row.get("people", 0))
                viol.update({k: v for k, v in row.items() if k != "people"})
        points.append({"t": start, "people": people, "violations": dict(viol)})
    return {"step_s": step, "points": points}


def analyze(
    db: Any,
    job_id: str,
    path: str,
    detector: DetectorLike,
    *,
    sample_fps: float,
    required_ppe: list[str],
    rule_settings: RuleSettings,
    risk_weights: dict[str, float] | None = None,
    opener: Callable[[str], Any] = cv2.VideoCapture,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Process the whole clip; write findings and progress. Returns the summary stored on the job."""
    oid = ObjectId(job_id)
    cap = opener(path)
    if not cap or not cap.isOpened():
        raise ValueError("The video could not be opened. Try an MP4 (H.264) file.")
    native_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total / native_fps if total else 0.0
    skip = max(1, round(native_fps / sample_fps))
    to_process = max(1, (total + skip - 1) // skip) if total else 0
    db.video_jobs.update_one(
        {"_id": oid},
        {"$set": {"native_fps": round(native_fps, 2), "frames_total": total, "duration_s": round(duration, 2), "skip": skip}},
    )

    zone = whole_frame_zone(required_ppe)
    # Update a finding's end time often: the timeline shows how long each violation lasted.
    engine = RuleEngine(replace(rule_settings, seen_update_s=min(rule_settings.seen_update_s, 0.5)))
    findings: dict[str, dict[str, Any]] = {}
    per_second: dict[int, dict[str, int]] = {}
    processed = 0
    frame_idx = -1
    last_progress = clock()
    started = clock()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_idx += 1
            if frame_idx % skip:
                continue
            t = frame_idx / native_fps
            frame = annotate.resize_max(frame)
            dets = detector(frame)
            assign_zones(dets, [zone])
            sec = per_second.setdefault(int(t), {})
            sec["people"] = max(sec.get("people", 0), sum(d.is_person for d in dets))
            for d in dets:
                if d.is_violation and d.confidence >= rule_settings.min_confidence:
                    sec[d.class_name] = sec.get(d.class_name, 0) + 1
            alerts, seen = engine.update(t, dets, [zone], aspect=frame.shape[1] / frame.shape[0])
            for a in alerts:
                fid = ObjectId()
                persistence = max(0.0, a.confirmed_at - a.first_seen)
                risk = compute_risk(a.violation, zone["criticality"], a.confidence, persistence, 0, risk_weights)
                key = f"video_jobs/{job_id}/findings/{fid}.jpg"
                title = VIOLATION_LABELS.get(a.violation, a.violation)
                _write_jpeg(key, annotate.draw_incident(frame, a.evidence, a.person, f"{title} at {fmt_ts(t)}"))
                findings[str(fid)] = {
                    "_id": fid,
                    "job_id": oid,
                    "rule": a.rule,
                    "rule_label": RULE_LABELS.get(a.rule, a.rule),
                    "violation": a.violation,
                    "title": title,
                    "t_start": round(a.first_seen, 2),
                    "t_alert": round(t, 2),
                    "t_end": round(t, 2),
                    "confidence": round(a.confidence, 3),
                    "track_id": a.person.track_id if a.person else None,
                    "bbox": list(a.evidence.bbox),
                    "risk_score": risk["score"],
                    "severity": risk["severity"],
                    "risk": risk,
                    "rule_trace": [*a.trace, f"Seen at {fmt_ts(a.first_seen)}, confirmed at {fmt_ts(t)}"],
                    "sightings": 1,
                    "snapshot_key": key,
                }
                engine.attach_incident(a.key, str(fid))
            for s in seen:
                f = findings.get(s.incident_id)
                if f:
                    f["t_end"] = round(max(f["t_end"], s.at), 2)
                    f["sightings"] += s.hits
            processed += 1
            now = clock()
            if now - last_progress >= PROGRESS_EVERY_S:
                last_progress = now
                pct = min(99, round(100 * processed / to_process)) if to_process else 0
                job = db.video_jobs.find_one_and_update(
                    {"_id": oid},
                    {"$set": {"progress": pct, "frames_done": processed, "findings_count": len(findings)}},
                    projection={"cancel_requested": 1},
                )
                if job and job.get("cancel_requested"):
                    raise Cancelled()
    finally:
        cap.release()
        if findings:
            db.video_findings.insert_many(list(findings.values()))

    by_violation = Counter(f["violation"] for f in findings.values())
    by_severity = Counter(f["severity"] for f in findings.values())
    elapsed = clock() - started
    return {
        "frames_done": processed,
        "findings_count": len(findings),
        "by_violation": dict(by_violation),
        "by_severity": dict(by_severity),
        "timeline": bucket_timeline(per_second, duration or (frame_idx + 1) / native_fps),
        "processing_s": round(elapsed, 1),
        "speed": round(duration / elapsed, 2) if elapsed > 0 and duration else None,  # x real time
        "model": detector.info.name,
    }


_detector_factory: Callable[[], DetectorLike] | None = None


def set_detector_factory(factory: Callable[[], DetectorLike] | None) -> None:
    """Tests install a fake detector here."""
    global _detector_factory
    _detector_factory = factory


def run_job(db: Any, job_id: str) -> str:
    """Celery entry point (sync PyMongo). Returns the final status."""
    from app.core.config import get_settings
    from app.services import settings_service
    from app.services.storage import path_for

    oid = ObjectId(job_id)
    job = db.video_jobs.find_one({"_id": oid})
    if job is None:
        return "missing"
    if job.get("cancel_requested"):
        db.video_jobs.update_one({"_id": oid}, {"$set": {"status": "cancelled", "finished_at": datetime.now(UTC)}})
        return "cancelled"
    rt = settings_service.load_sync(db)
    s = get_settings()
    db.video_jobs.update_one({"_id": oid}, {"$set": {"status": "running", "started_at": datetime.now(UTC), "progress": 0}})
    try:
        if _detector_factory is not None:
            detector = _detector_factory()
        else:  # pragma: no cover - needs PyTorch (vision image)
            from app.ml.detector import Detector

            model = str(settings_service.model_dir(s) / rt["active_model"])
            detector = Detector(model, s.fallback_model, rt["detect_confidence"], s.detect_imgsz)
        summary = analyze(
            db,
            job_id,
            str(path_for(job["file_key"])),
            detector,
            sample_fps=job.get("sample_fps", 5),
            required_ppe=job.get("required_ppe", ["helmet", "vest"]),
            rule_settings=RuleSettings(
                window=rt["rule_window_frames"],
                min_hits=rt["rule_min_hits"],
                cooldown_s=rt["alert_cooldown_seconds"],
                min_confidence=rt["alert_min_confidence"],
                near_miss_distance=rt["near_miss_distance"],
                near_miss_depth_check=rt["near_miss_depth_check"],
            ),
            risk_weights=rt["risk_weights"],
        )
    except Cancelled:
        db.video_jobs.update_one({"_id": oid}, {"$set": {"status": "cancelled", "finished_at": datetime.now(UTC)}})
        log.info("video_job_cancelled", job=job_id)
        return "cancelled"
    except Exception as exc:  # noqa: BLE001 - shown on the job page
        log.exception("video_job_failed", job=job_id)
        db.video_jobs.update_one(
            {"_id": oid}, {"$set": {"status": "failed", "error": str(exc)[:300], "finished_at": datetime.now(UTC)}}
        )
        return "failed"
    db.video_jobs.update_one(
        {"_id": oid},
        {"$set": {**summary, "status": "done", "progress": 100, "finished_at": datetime.now(UTC), "error": None}},
    )
    log.info("video_job_done", job=job_id, findings=summary["findings_count"], speed=summary["speed"])
    return "done"
