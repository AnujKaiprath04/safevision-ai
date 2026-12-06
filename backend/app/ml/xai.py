"""Explainability: EigenCAM heatmaps for YOLO detectors.

EigenCAM (Muhammad & Yeasin, 2020) needs no gradients and no class score, which
suits single-stage detectors: take the feature maps that feed the detection head,
project each one onto its first principal component (SVD), and use that as a
saliency map, after neutralising the zero-padding border. We do it for all three head inputs (strides 8, 16, 32), resize to
the frame and average, so small objects (helmets) and large ones (people) both show.

We also report `evidence_share`: the fraction of heatmap mass that falls inside the
flagged box. A high share means the model was "looking at" the thing it flagged;
a low share is a hint that the alert may be a false positive. This number is shown
in the incident page and logged for the paper's XAI evaluation.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from app.core.logging import get_logger

log = get_logger(__name__)


class EigenCAM:
    def __init__(self, yolo: Any, imgsz: int = 640, neutralise_border: bool = True) -> None:
        self.net = yolo.model  # ultralytics DetectionModel (torch.nn.Module)
        self.imgsz = imgsz
        self.neutralise_border = neutralise_border  # off only for the evaluation's ablation
        head = self.net.model[-1]
        self.layers = [self.net.model[i] for i in head.f]

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        """Heatmap in 0..1 with the frame's height and width."""
        import torch

        feats: list[Any] = []
        hooks = [layer.register_forward_hook(lambda _m, _i, out: feats.append(out)) for layer in self.layers]
        try:
            h, w = frame.shape[:2]
            rgb = cv2.cvtColor(cv2.resize(frame, (self.imgsz, self.imgsz)), cv2.COLOR_BGR2RGB)
            param = next(self.net.parameters())
            x = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).to(param.device, param.dtype) / 255.0
            with torch.no_grad():
                self.net(x)
        finally:
            for hk in hooks:
                hk.remove()
        maps = []
        for f in feats:
            a = f[0].float().cpu().numpy()  # C, h, w
            c, fh, fw = a.shape
            flat = a.reshape(c, -1).T  # hw, C
            energy = np.linalg.norm(flat, axis=1)  # activation strength per location
            centred = flat - flat.mean(axis=0, keepdims=True)
            _, _, vt = np.linalg.svd(centred, full_matrices=False)
            proj = centred @ vt[0]
            # The sign of a principal component is arbitrary: orient it so it agrees with
            # where the activations are strong (objects), not with the background.
            if np.corrcoef(proj, energy)[0, 1] < 0:
                proj = -proj
            proj = proj.reshape(fh, fw)
            # Zero padding makes the outermost cells of every feature map light up whatever is in
            # the picture, and the first component often latches onto that frame. Neutralise a
            # one-cell border so the map follows content (median person-box lift 0.96x -> 1.76x
            # on 40 demo incidents).
            if self.neutralise_border and fh > 2 and fw > 2:
                inner = proj[1:-1, 1:-1]
                proj = np.pad(inner, 1, constant_values=float(np.median(proj)))
            proj = np.maximum(proj - np.median(proj), 0)  # keep the clearly-above-typical part
            if proj.max() > 0:
                proj = proj / proj.max()
            maps.append(cv2.resize(proj.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR))
        cam = np.mean(maps, axis=0) if maps else np.zeros((h, w), np.float32)
        return cam / cam.max() if cam.max() > 0 else cam


def evidence_share(cam: np.ndarray, bbox: tuple[float, float, float, float]) -> float:
    """Fraction of heatmap mass inside a normalised x1, y1, x2, y2 box."""
    h, w = cam.shape[:2]
    x1, y1 = int(bbox[0] * w), int(bbox[1] * h)
    x2, y2 = max(x1 + 1, int(bbox[2] * w)), max(y1 + 1, int(bbox[3] * h))
    total = float(cam.sum())
    return round(float(cam[y1:y2, x1:x2].sum()) / total, 4) if total > 0 else 0.0


def attention_lift(share: float, bbox: tuple[float, float, float, float]) -> float:
    """How many times more heat the box holds than its area alone would get (1.0 = no focus)."""
    area = max((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]), 1e-6)
    return round(share / area, 2)


def overlay(frame: np.ndarray, cam: np.ndarray, alpha: float = 0.6) -> np.ndarray:
    """Heatmap over the frame. Opacity follows the heat, so cold areas stay clear.

    Inferno colour map: perceptually uniform and readable with colour-vision deficiencies.
    """
    colour = cv2.applyColorMap((cam * 255).astype(np.uint8), cv2.COLORMAP_INFERNO).astype(np.float32)
    a = (alpha * np.sqrt(cam))[..., None]  # sqrt lifts mid-level heat so small objects stay visible
    return (colour * a + frame.astype(np.float32) * (1 - a)).astype(np.uint8)
