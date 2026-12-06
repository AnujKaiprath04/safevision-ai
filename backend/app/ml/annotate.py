"""Draw zones and detections on a frame (OpenCV).

Colours follow the app's rules: missing PPE is red with a text label (never
colour alone), people are blue, equipment present is green, and zones are
outlined (restricted: red, PPE-required: amber) with their name.
"""

from collections.abc import Sequence

import cv2
import numpy as np

from app.ml.detector import Detection

# BGR colours
BLUE = (235, 99, 37)
GREEN = (80, 160, 40)
RED = (40, 40, 220)
AMBER = (0, 160, 230)
GREY = (160, 160, 160)
WHITE = (255, 255, 255)

FONT = cv2.FONT_HERSHEY_SIMPLEX


def _label(img: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int]) -> None:
    scale = max(0.4, img.shape[1] / 1600)
    (tw, th), base = cv2.getTextSize(text, FONT, scale, 1)
    y = max(y, th + base + 2)
    cv2.rectangle(img, (x, y - th - base - 2), (x + tw + 6, y), color, -1)
    cv2.putText(img, text, (x + 3, y - base), FONT, scale, WHITE, 1, cv2.LINE_AA)


def draw_zones(img: np.ndarray, zones: Sequence[dict]) -> None:
    h, w = img.shape[:2]
    overlay = img.copy()
    for z in zones:
        pts = np.array([[int(x * w), int(y * h)] for x, y in z["polygon"]], dtype=np.int32)
        color = RED if z.get("zone_type") == "restricted" else AMBER
        cv2.fillPoly(overlay, [pts], color)
        cv2.polylines(img, [pts], True, color, 2, cv2.LINE_AA)
    cv2.addWeighted(overlay, 0.12, img, 0.88, 0, dst=img)
    for z in zones:
        x, y = z["polygon"][0]
        color = RED if z.get("zone_type") == "restricted" else AMBER
        _label(img, z["name"], int(x * w), int(y * h), color)


def color_for(det: Detection) -> tuple[int, int, int]:
    if det.is_violation:
        return RED
    if det.is_person:
        return BLUE
    if det.class_name in {"helmet", "vest", "goggles", "gloves", "boots"}:
        return GREEN
    return GREY


def draw_detections(img: np.ndarray, detections: Sequence[Detection]) -> None:
    h, w = img.shape[:2]
    thickness = max(1, w // 640)
    for d in detections:
        x1, y1, x2, y2 = d.bbox
        p1, p2 = (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h))
        color = color_for(d)
        cv2.rectangle(img, p1, p2, color, thickness + (1 if d.is_violation else 0))
        name = d.class_name.replace("_", " ").replace("no ", "NO ").upper() if d.is_violation else d.class_name
        tid = f"#{d.track_id} " if d.track_id is not None and d.is_person else ""
        _label(img, f"{tid}{name} {d.confidence:.0%}", p1[0], p1[1], color)


def draw_hud(img: np.ndarray, fps: float, model_name: str) -> None:
    text = f"{fps:.1f} FPS | {model_name}"
    _label(img, text, 8, img.shape[0] - 8, (60, 60, 60))


def encode_jpeg(img: np.ndarray, quality: int = 80) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()


def resize_max(img: np.ndarray, max_width: int = 1280) -> np.ndarray:
    h, w = img.shape[:2]
    if w <= max_width:
        return img
    scale = max_width / w
    return cv2.resize(img, (max_width, int(h * scale)), interpolation=cv2.INTER_AREA)


def draw_incident(img: np.ndarray, evidence: Detection, person: Detection | None, label: str) -> np.ndarray:
    """Copy of the frame with the flagged box (red) and its owner (grey) for the incident snapshot."""
    out = img.copy()
    h, w = out.shape[:2]

    def box(d: Detection, color: tuple[int, int, int], thick: int) -> tuple[int, int]:
        x1, y1, x2, y2 = d.bbox
        p1, p2 = (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h))
        cv2.rectangle(out, p1, p2, color, thick)
        return p1

    if person is not None and person is not evidence:
        box(person, GREY, 2)
    x, y = box(evidence, RED, 3)
    _label(out, label, x, y, RED)
    return out
