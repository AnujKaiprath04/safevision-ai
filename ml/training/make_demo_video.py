"""Build the demo camera's video from Construction-PPE validation images.

The images are shown as a slideshow (2.5 s each) so the demo camera always has
people with and without PPE. Source: Ultralytics Construction-PPE dataset,
CC BY 4.0 (changes: letterboxed to 960x540 and joined into a video).

    python ml/training/make_demo_video.py <dataset_dir> backend/demo/demo-site.mp4
"""

import sys
from pathlib import Path

import cv2
import numpy as np

W, H, FPS, SECONDS_PER_IMAGE, COUNT = 960, 540, 10, 2.5, 24
VIOLATIONS = {6, 11}  # no_helmet, no_vest


def score(label_file: Path) -> int:
    rows = [line.split() for line in label_file.read_text().splitlines() if line.strip()]
    return sum(int(r[0]) in VIOLATIONS for r in rows)


def letterbox(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    s = min(W / w, H / h)
    resized = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    canvas = np.full((H, W, 3), 32, dtype=np.uint8)
    y, x = (H - resized.shape[0]) // 2, (W - resized.shape[1]) // 2
    canvas[y : y + resized.shape[0], x : x + resized.shape[1]] = resized
    return canvas


def main(dataset: Path, out: Path) -> None:
    images = dataset / "images" / "val"
    labels = dataset / "labels" / "val"
    candidates = []
    for img_path in sorted(images.glob("*.jpg")):
        lbl = labels / f"{img_path.stem}.txt"
        if not lbl.exists():
            continue
        img = cv2.imread(str(img_path))
        if img is None or img.shape[1] < img.shape[0]:  # landscape only, like a CCTV view
            continue
        candidates.append((score(lbl), img_path))
    chosen = [p for _, p in sorted(candidates, key=lambda t: -t[0])[:COUNT]]
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for path in sorted(chosen):
        frame = letterbox(cv2.imread(str(path)))
        for _ in range(int(FPS * SECONDS_PER_IMAGE)):
            writer.write(frame)
    writer.release()
    print(f"wrote {out} from {len(chosen)} images")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
