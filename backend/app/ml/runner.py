"""One CameraRunner thread per enabled camera.

Loop:  read frame -> detect + track -> tag people with the zones they stand in
       -> draw overlays -> publish JPEG + status to Redis -> queue detections.

Dropped streams are handled with exponential backoff (1 s, 2 s, 4 s ... 30 s):
the camera shows "Reconnecting" in the UI and recovers by itself.
"""

import contextlib
import threading
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import cv2
import numpy as np

from app.core.logging import get_logger
from app.ml import annotate
from app.ml.detector import Detection, ModelInfo
from app.ml.geometry import foot_point, point_in_polygon
from app.ml.rules import Alert, RuleEngine, compliance_counts

log = get_logger(__name__)

MAX_BACKOFF = 30.0


def backoff_delay(attempt: int) -> float:
    """1, 2, 4, 8, 16, 30, 30 ... seconds."""
    return min(MAX_BACKOFF, 2.0 ** max(attempt - 1, 0))


def assign_zones(detections: list[Detection], zones: list[dict]) -> None:
    """A person is in a zone if the bottom-centre of their box (their feet) is inside it."""
    for d in detections:
        if not d.is_person:
            continue
        pt = foot_point(d.bbox)
        d.zone_ids = [str(z["_id"]) for z in zones if point_in_polygon(pt, z["polygon"])]


class DetectorLike(Protocol):
    info: ModelInfo

    def __call__(self, frame: np.ndarray) -> list[Detection]: ...


class Publisher(Protocol):
    """Where results go. The real one writes to Redis/Mongo; tests use a fake."""

    def frame(self, camera_id: str, annotated: bytes, raw: bytes | None) -> None: ...
    def status(self, camera_id: str, fields: dict[str, Any]) -> None: ...
    def detections(self, camera_id: str, ts: datetime, dets: list[Detection], model: str) -> None: ...


class IncidentSink(Protocol):
    """Where alerts go. The real one is app.ml.incidents.IncidentWriter."""

    def create(
        self,
        alert: Alert,
        camera_id: str,
        camera_name: str,
        clean: np.ndarray,
        frame_ts: datetime,
        model: str,
        dets: list[Detection] | None = None,
    ) -> str: ...

    def seen(self, incident_id: str, at: float, hits: int) -> None: ...

    def compliance(self, camera_id: str, frame_ts: datetime, counts: dict[str, list[int]]) -> None: ...


@dataclass
class CameraConfig:
    id: str
    name: str
    source_type: str
    source: str | int  # URL, absolute file path, or device index
    fps_target: int
    version: str  # changes when the camera document changes -> runner restarts
    zones: list[dict] = field(default_factory=list)


class FrameSource:
    """Wraps cv2.VideoCapture.

    * file: frames are read in order, skipping to match fps_target, and loop at the end.
    * live (rtsp/http/device): a background thread keeps only the newest frame,
      so slow inference never builds up a backlog of old frames (no growing delay).
    """

    def __init__(self, cfg: CameraConfig, opener: Callable[[str | int], Any] = cv2.VideoCapture) -> None:
        self.cfg = cfg
        self.cap = opener(cfg.source)
        if not self.cap or not self.cap.isOpened():
            raise ConnectionError(f"Cannot open {cfg.source_type} source")
        self.is_file = cfg.source_type == "file"
        native = self.cap.get(cv2.CAP_PROP_FPS) or 25
        self.skip = max(1, round(native / cfg.fps_target)) if self.is_file else 1
        if self.is_file:
            self._seek_start()
        self._latest: np.ndarray | None = None
        self._lock = threading.Lock()
        self._alive = True
        self._failed = False
        if not self.is_file:
            threading.Thread(target=self._grab_loop, daemon=True, name=f"grab-{cfg.id}").start()

    def _seek_start(self) -> None:
        """Start each file camera at its own point in the clip (fixed per camera id), so several
        cameras playing the same demo video show different moments instead of identical tiles."""
        total = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total > 1:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, zlib.crc32(str(self.cfg.id).encode()) % total)

    def _grab_loop(self) -> None:
        while self._alive:
            ok, frame = self.cap.read()
            if not ok:
                self._failed = True
                return
            with self._lock:
                self._latest = frame

    def read(self) -> np.ndarray | None:
        if self.is_file:
            for _ in range(self.skip - 1):
                self.cap.grab()
            ok, frame = self.cap.read()
            if not ok:  # end of file: loop
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self.cap.read()
                if not ok:
                    raise ConnectionError("Video file could not be read")
            return frame
        if self._failed:
            raise ConnectionError("Stream dropped")
        with self._lock:
            frame, self._latest = self._latest, None
        return frame

    def close(self) -> None:
        self._alive = False
        with contextlib.suppress(Exception):
            self.cap.release()


class CameraRunner(threading.Thread):
    def __init__(
        self,
        cfg: CameraConfig,
        detector_factory: Callable[[], DetectorLike],
        publisher: Publisher,
        source_factory: Callable[[CameraConfig], FrameSource] = FrameSource,
        snapshot_every: float = 5.0,
        rules: RuleEngine | None = None,
        incidents: IncidentSink | None = None,
        pose: Any = None,
    ) -> None:
        super().__init__(daemon=True, name=f"camera-{cfg.id}")
        self.cfg = cfg
        self.detector_factory = detector_factory
        self.publisher = publisher
        self.source_factory = source_factory
        self.snapshot_every = snapshot_every
        self.rules = rules
        self.incidents = incidents
        self.pose = pose  # PoseFallConfirmer; needs the current clean frame
        self.last_clean: np.ndarray | None = None
        self._stop_event = threading.Event()
        self._zones_lock = threading.Lock()
        self.fps = 0.0

    def stop(self) -> None:
        self._stop_event.set()

    @property
    def stopped(self) -> bool:
        return self._stop_event.is_set()

    def set_zones(self, zones: list[dict]) -> None:
        with self._zones_lock:
            self.cfg.zones = zones

    def _status(self, state: str, message: str | None = None, **extra: Any) -> None:
        self.publisher.status(self.cfg.id, {"state": state, "message": message or "", **extra})

    def process(self, frame: np.ndarray, detector: DetectorLike, include_raw: bool) -> list[Detection]:
        """One frame through the pipeline. Separate method so tests can call it directly."""
        frame = annotate.resize_max(frame)
        dets = detector(frame)
        with self._zones_lock:
            zones = [z for z in self.cfg.zones if z.get("active", True)]
        assign_zones(dets, zones)
        raw = annotate.encode_jpeg(frame, 85) if include_raw else None
        self.last_clean = frame.copy() if self.rules is not None else None
        annotate.draw_zones(frame, zones)
        annotate.draw_detections(frame, dets)
        annotate.draw_hud(frame, self.fps, detector.info.name)
        self.publisher.frame(self.cfg.id, annotate.encode_jpeg(frame), raw)
        return dets

    def apply_rules(self, dets: list[Detection], frame_ts: datetime, model: str) -> list[str]:
        """Run the alert rules on one processed frame; store any new incidents. Returns new incident ids."""
        if self.rules is None or self.incidents is None or self.last_clean is None:
            return []
        with self._zones_lock:
            zones = list(self.cfg.zones)
        if self.pose is not None:
            self.pose.frame = self.last_clean
        h, w = self.last_clean.shape[:2]
        alerts, seen = self.rules.update(frame_ts.timestamp(), dets, zones, aspect=w / h)
        counts = compliance_counts(dets, zones, self.rules.s.min_confidence)
        if counts:
            try:
                self.incidents.compliance(self.cfg.id, frame_ts, counts)
            except Exception:  # noqa: BLE001
                log.exception("compliance_record_failed", camera=self.cfg.id)
        created = []
        for a in alerts:
            try:
                iid = self.incidents.create(a, self.cfg.id, self.cfg.name, self.last_clean, frame_ts, model, dets)
            except Exception:  # noqa: BLE001 - never let storage problems stop the camera
                log.exception("incident_create_failed", camera=self.cfg.id, rule=a.rule)
                continue
            self.rules.attach_incident(a.key, iid)
            created.append(iid)
        for s in seen:
            try:
                self.incidents.seen(s.incident_id, s.at, s.hits)
            except Exception:  # noqa: BLE001
                log.exception("incident_seen_failed", incident=s.incident_id)
        return created

    def run(self) -> None:
        self._status("starting", "Loading model")
        try:
            detector = self.detector_factory()
        except Exception as exc:  # noqa: BLE001
            log.exception("model_load_failed", camera=self.cfg.id)
            self._status("error", f"Model failed to load: {exc}")
            return
        model_label = detector.info.name + ("" if detector.info.is_ppe else " (people only)")
        attempt = 0
        while not self.stopped:
            try:
                source = self.source_factory(self.cfg)
            except Exception as exc:  # noqa: BLE001
                attempt += 1
                delay = backoff_delay(attempt)
                self._status("reconnecting", f"{exc}. Retrying in {delay:.0f}s", model=model_label)
                log.warning("camera_connect_failed", camera=self.cfg.id, attempt=attempt, error=str(exc))
                self._stop_event.wait(delay)
                continue
            attempt = 0
            log.info("camera_connected", camera=self.cfg.id, name=self.cfg.name)
            try:
                self._loop(source, detector, model_label)
            except ConnectionError as exc:
                attempt += 1
                self._status("reconnecting", f"{exc}. Retrying", model=model_label)
                log.warning("camera_dropped", camera=self.cfg.id, error=str(exc))
                self._stop_event.wait(backoff_delay(attempt))
            finally:
                source.close()
        self._status("offline", "Stopped")

    def _loop(self, source: FrameSource, detector: DetectorLike, model_label: str) -> None:
        interval = 1.0 / self.cfg.fps_target
        last_snapshot = 0.0
        ema = 0.0
        no_frame_since = time.monotonic()
        while not self.stopped:
            started = time.monotonic()
            frame = source.read()
            if frame is None:  # live source has no new frame yet
                if time.monotonic() - no_frame_since > 10:
                    raise ConnectionError("No frames for 10 seconds")
                self._stop_event.wait(0.02)
                continue
            no_frame_since = started
            include_raw = started - last_snapshot >= self.snapshot_every
            if include_raw:
                last_snapshot = started
            frame_ts = datetime.now(UTC)
            dets = self.process(frame, detector, include_raw)
            self.publisher.detections(self.cfg.id, frame_ts, dets, detector.info.name)
            self.apply_rules(dets, frame_ts, detector.info.name)
            elapsed = time.monotonic() - started
            # Smooth FPS with an exponential moving average so the number doesn't flicker.
            inst = 1.0 / max(elapsed, interval)
            ema = inst if ema == 0 else 0.8 * ema + 0.2 * inst
            self.fps = ema
            self._status(
                "online",
                None,
                fps=f"{ema:.1f}",
                last_frame_at=datetime.now(UTC).isoformat(),
                model=model_label,
                people=sum(d.is_person for d in dets),
            )
            self._stop_event.wait(max(0.0, interval - elapsed))
