# Phase 2: Cameras, zones and live detection

Cameras can be connected (IP camera, phone stream, video file or webcam), zones drawn on their view,
and every enabled camera is analysed live by a YOLO26 PPE detector with ByteTrack tracking. The
annotated video streams to the browser.

## What was built

### How a frame travels

```mermaid
flowchart LR
  SRC["Camera source<br/>RTSP / HTTP / file / webcam"] --> FS["FrameSource<br/>(latest frame only for live streams)"]
  FS --> DET["Detector<br/>YOLO26n + ByteTrack"]
  DET --> Z["assign_zones<br/>feet point in polygon"]
  Z --> ANN["annotate<br/>zones, boxes, labels, FPS"]
  ANN -->|"JPEG, 5 s TTL"| R[("Redis")]
  DET -->|"batched every 1 s"| M[("MongoDB detections<br/>7-day TTL")]
  R --> API["FastAPI MJPEG<br/>/cameras/{id}/stream"]
  API --> B["Browser &lt;img&gt;"]
```

The vision worker is its own process (`python -m app.ml.worker`, the `vision` service in Compose), so
heavy inference never slows the API. The API and the worker only share MongoDB, Redis and the storage
folder.

### Backend

| File | What it does |
| --- | --- |
| `app/models/camera.py` | Camera schemas. Source rules per type (rtsp://, http://, device 0 to 15, uploaded file key). |
| `app/models/zone.py` | Zone schemas. Polygons in 0..1 coordinates; rejects fewer than 3 points, points outside the frame, outlines that cross themselves and tiny zones. |
| `app/ml/geometry.py` | Point-in-polygon (ray casting), segment intersection, simple-polygon test, area, a person's "feet" point. |
| `app/services/camera_service.py` | Camera CRUD; hides passwords in RTSP URLs; merges live status from Redis; tells the worker about changes over Redis pub/sub. |
| `app/services/zone_service.py` | Zone CRUD; every change reaches running cameras without a restart. |
| `app/services/storage.py` | Uploaded videos, streamed to disk in 1 MB chunks with type and size limits; keys are generated server-side (no path traversal). |
| `app/api/v1/cameras.py` | `GET/POST /cameras`, `GET/PATCH/DELETE /cameras/{id}`, `POST /cameras/upload`, `GET /cameras/{id}/snapshot`, `GET /cameras/{id}/stream` (MJPEG). |
| `app/api/v1/zones.py` | `GET/POST /cameras/{id}/zones`, `PATCH/DELETE /zones/{id}`. |
| `app/ml/detector.py` | Loads the PPE weights (falls back to COCO YOLO26n "people only" if missing, and says so in the status). |
| `app/ml/runner.py` | One thread per camera: read, detect, track, zone-tag, draw, publish. Reconnects with backoff 1, 2, 4 ... 30 s. FPS smoothed with a moving average. |
| `app/ml/annotate.py` | Drawing: missing gear in red with a text label, people in blue with their track number, gear present in green, zones outlined. |
| `app/ml/worker.py` | Reconciles running cameras with MongoDB every 5 s or on a pub/sub ping; flushes detections in batches. |
| `app/scripts/seed.py` | Now also creates a **Demo camera** (looping sample video) with a "Work area" zone. |

### Frontend

| Path | What it does |
| --- | --- |
| `pages/CamerasPage.tsx` | Camera cards with status, source, zone count; add, edit, turn on/off, delete (with confirmation). |
| `pages/CameraFormDialog.tsx` | Source-specific fields and help text; video upload; the stored RTSP address is never sent back to the browser. |
| `pages/ZoneEditorPage.tsx` | Click on the camera picture to outline a zone; Backspace or "Undo point"; rule, required gear and criticality; pause, edit, redraw, delete. |
| `pages/LivePage.tsx` | Grid of live feeds with status (icon + text), FPS and people count. Click to expand. |
| `pages/LiveCameraPage.tsx` | One camera large, with status details, a legend for the box colours and its zones. |
| `components/cameras/StreamView.tsx` | MJPEG in an `<img>`; shows "Connecting", "Waiting for video" or the reason it is offline; reconnects by itself. |
| `lib/geometry.ts` | Same polygon checks as the backend, so problems show before saving. |

### Model

`ml/weights/ppe-yolo26n.pt` is a **baseline** YOLO26n fine-tuned on the
[Ultralytics Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe) dataset
(CC BY 4.0, 800 train / 200 val images, 12 classes) on a 4-core CPU. Its numbers are in
`research/metrics/phase2-baseline-y26n/metrics.json`: after 7 of 40 planned CPU epochs (best epoch 6) it reaches
**mAP50 0.677, mAP50-95 0.463, precision 0.866, recall 0.602** on the val split. It is weak on `no_goggle`
(mAP50 0.01) and middling on `no_helmet` / `no_gloves` (about 0.56 to 0.58), so treat it as a demo model,
not a result for the paper. The full training and comparison of model sizes on a
GPU is Phase 2b: `python ml/training/train.py --model yolo26s.pt --epochs 100 --device 0`.

The demo video (`backend/demo/demo-site.mp4`) is built from 24 validation images of the same dataset by
`ml/training/make_demo_video.py`. Because those images are part of the validation split, the demo shows
the pipeline working, not the model's accuracy on new sites.

## Decisions and assumptions

- **YOLO26 instead of YOLO11.** YOLO26 is the current Ultralytics release and the docs use it for this dataset.
- **Construction-PPE first.** It downloads automatically, has explicit `no_helmet` / `no_vest` classes and a clear
  licence. It has no mask class; SH17 (which has masks) is planned for Phase 2b.
- **Separate vision process.** Inference is CPU/GPU-heavy; keeping it out of the API keeps the UI fast and lets
  the worker run on a GPU machine on its own.
- **Redis for frames.** Each camera's latest JPEG lives in Redis with a 5-second expiry. Any number of
  browsers can watch without extra inference, and a stopped camera disappears by itself.
- **MJPEG over HTTP.** Every browser plays it in a plain `<img>`, with no video player or WebRTC server.
  The cost is bandwidth, which is fine on a site network at 5 FPS.
- **Latest-frame reading for live streams.** A background thread keeps only the newest frame, so slow
  inference never adds delay.
- **Local storage folder, not MinIO.** The MinIO project stopped publishing free Docker images in October
  2025. A shared volume is enough for one server; an S3 backend can sit behind `app/services/storage.py`
  for cloud deployment (Phase 7).
- **Zone membership by feet.** A person is "in" a zone when the bottom-centre of their box is inside it.
  Using the whole box would flag people standing next to a zone.
- **Webcams.** A USB webcam works when the vision worker runs on the same machine (Linux Docker: map
  `/dev/video0`; Windows/macOS: run the worker outside Docker). A phone with an IP-webcam app over
  Wi-Fi works everywhere and is the easiest live demo.
- **Status polling.** Camera status refreshes every 3 seconds. WebSocket push arrives with alerts in Phase 3.

## How to run

```bash
docker compose up --build -d
docker compose exec api python -m app.scripts.seed     # adds the Demo camera if missing
```

Open http://localhost:8080/live. The demo camera shows boxes within about 10 seconds (the first start
loads the model).

Running the worker outside Docker (for a USB webcam on Windows/macOS):

```bash
cd backend
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-vision.txt
python -m app.ml.worker     # uses MONGO_URI, REDIS_URL, STORAGE_DIR, MODEL_PATH from .env
```

## How to test

```bash
cd backend && pytest --cov      # 81 tests; the detector is faked, so no PyTorch needed
cd frontend && npm test         # 40 tests
```

Manual checks:

1. **Live view.** `/live` shows the demo camera with boxes and an FPS figure.
2. **Zone editing.** Open Cameras & zones, then Edit zones on the demo camera. Draw a zone and save. It
   appears on the live video within a few seconds, without restarting anything.
3. **Turning a camera off.** Turn the demo camera off. Its tile disappears from Live, and its status says
   "Turned off".
4. **Dropped stream.** Add an HTTP camera with a wrong address. It shows "Reconnecting", and the wait
   between retries grows.
5. **RBAC.** An officer can watch the live view but gets the "No access" page at `/cameras`.

## Demo script (about 4 minutes)

1. Sign in as admin. The dashboard now shows **Right now**: cameras live and people in view.
2. Open **Live monitoring**. Point out the boxes: people in blue with a tracking number, gear in green,
   missing gear in red with text, the zone outline, and FPS.
3. Click the tile to expand it. Explain the legend and the status panel, and hover "Model" for the tooltip.
4. Go to **Cameras & zones** and click **Add camera**. Show the help text for each source type. If a phone
   is available, add it as an HTTP stream and watch it go Live.
5. On the demo camera, click **Edit zones**. Draw a "No entry" zone around a forklift lane, set
   criticality 5 and save. Back on Live, the red outline is already there.
6. Turn the demo camera off and on from its menu, to show the status changing.
7. Sign in as officer. Live works, but Cameras & zones isn't in the menu.
8. Open http://localhost:8080/docs: the camera, zone and stream endpoints.
