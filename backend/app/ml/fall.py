"""Pose check for the fall rule.

The rule engine flags a fall candidate from box shape alone (upright -> lying).
This confirmer crops the person and runs a small pose model; the person counts as
lying when the torso (mid-shoulders to mid-hips) is closer to horizontal than
`max_upright_deg` allows. It runs only on candidates, so it costs nothing on
normal frames. If the pose model cannot load or the keypoints are unclear it
returns None and the engine falls back to the box-shape evidence alone.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.core.logging import get_logger
from app.ml.detector import Detection

log = get_logger(__name__)

# COCO keypoint indices
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP = 5, 6, 11, 12


def torso_angle(kpts: np.ndarray, min_conf: float = 0.4) -> float | None:
    """Angle of the torso from vertical in degrees (0 = standing, 90 = lying). kpts: (17, 3) x, y, conf."""
    pts = kpts[[L_SHOULDER, R_SHOULDER, L_HIP, R_HIP]]
    if (pts[:, 2] < min_conf).any():
        return None
    shoulders = pts[:2, :2].mean(axis=0)
    hips = pts[2:, :2].mean(axis=0)
    dx, dy = hips - shoulders
    if dx == 0 and dy == 0:
        return None
    return math.degrees(math.atan2(abs(dx), abs(dy)))


class PoseFallConfirmer:
    def __init__(self, model_name: str, max_upright_deg: float = 50.0) -> None:
        self.model_name = model_name
        self.max_upright_deg = max_upright_deg
        self._model: Any = None
        self._failed = False
        self.frame: np.ndarray | None = None  # set by the runner before each rule update

    def _load(self) -> Any:
        if self._model is None and not self._failed:
            try:
                from ultralytics import YOLO

                self._model = YOLO(self.model_name)
            except Exception as exc:  # noqa: BLE001
                self._failed = True
                log.warning("pose_model_unavailable", model=self.model_name, error=str(exc))
        return self._model

    def __call__(self, person: Detection) -> tuple[bool | None, str]:
        model = self._load()
        if model is None or self.frame is None:
            return None, "pose model unavailable, using box shape only"
        h, w = self.frame.shape[:2]
        x1, y1, x2, y2 = person.bbox
        pad_x, pad_y = (x2 - x1) * 0.15, (y2 - y1) * 0.15
        cx1, cy1 = max(0, int((x1 - pad_x) * w)), max(0, int((y1 - pad_y) * h))
        cx2, cy2 = min(w, int((x2 + pad_x) * w)), min(h, int((y2 + pad_y) * h))
        crop = self.frame[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            return None, "person crop was empty"
        res = model.predict(crop, verbose=False, imgsz=320)
        kp = res[0].keypoints
        if kp is None or kp.data.shape[0] == 0:
            return None, "no body keypoints found, using box shape only"
        angle = torso_angle(kp.data[0].cpu().numpy())
        if angle is None:
            return None, "shoulders or hips not visible, using box shape only"
        lying = angle > self.max_upright_deg
        verdict = "lying" if lying else "upright"
        return lying, f"torso {angle:.0f}° from vertical ({verdict}; lying if > {self.max_upright_deg:.0f}°)"
