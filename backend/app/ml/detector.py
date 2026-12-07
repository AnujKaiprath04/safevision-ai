"""YOLO detector + ByteTrack tracker (Ultralytics).

The model is loaded once per camera so each camera keeps its own tracker state
(track ids must not mix between cameras). The YOLO26n model is small (~5 MB),
so this costs little memory.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from app.core.logging import get_logger

log = get_logger(__name__)

# Classes that mean "required equipment is missing" in the Construction-PPE label set.
VIOLATION_CLASSES = {"no_helmet", "no_vest", "no_mask", "no_goggle", "no_gloves", "no_boots"}
PPE_CLASSES = {"helmet", "vest", "goggles", "gloves", "boots"}
PERSON_CLASSES = {"person", "Person"}


@dataclass
class Detection:
    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 normalised 0..1
    track_id: int | None = None
    zone_ids: list[str] = field(default_factory=list)

    @property
    def is_person(self) -> bool:
        return self.class_name in PERSON_CLASSES

    @property
    def is_violation(self) -> bool:
        return self.class_name in VIOLATION_CLASSES


@dataclass
class ModelInfo:
    name: str
    is_ppe: bool
    classes: list[str]


def resolve_model_path(model_path: str, fallback: str) -> tuple[str, bool]:
    """Use the fine-tuned PPE weights if present; else the COCO fallback (people only)."""
    if Path(model_path).is_file():
        return model_path, True
    log.warning("ppe_weights_missing", path=model_path, fallback=fallback)
    return fallback, False


class Detector:
    def __init__(self, model_path: str, fallback: str, conf: float, imgsz: int) -> None:
        from ultralytics import YOLO  # imported lazily: the API process never needs torch

        path, is_ppe = resolve_model_path(model_path, fallback)
        self.model: Any = YOLO(path)
        self.conf = conf
        self.imgsz = imgsz
        names = self.model.names
        self.names: dict[int, str] = names if isinstance(names, dict) else dict(enumerate(names))
        # The COCO model knows 80 classes; we keep only "person" from it.
        self.keep = None if is_ppe else {i for i, n in self.names.items() if n == "person"}
        self.info = ModelInfo(name=Path(path).stem, is_ppe=is_ppe, classes=list(self.names.values()))

    def __call__(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        results = self.model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=self.conf,
            imgsz=self.imgsz,
            classes=sorted(self.keep) if self.keep else None,
            verbose=False,
        )
        out: list[Detection] = []
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return out
        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy().astype(int)
        ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else [None] * len(clss)
        for (x1, y1, x2, y2), c, k, tid in zip(xyxy, confs, clss, ids, strict=True):
            out.append(
                Detection(
                    class_name=self.names[int(k)],
                    confidence=round(float(c), 3),
                    bbox=(
                        round(float(x1) / w, 4),
                        round(float(y1) / h, 4),
                        round(float(x2) / w, 4),
                        round(float(y2) / h, 4),
                    ),
                    track_id=int(tid) if tid is not None else None,
                )
            )
        return out
