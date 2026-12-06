# Phase 3: Real-time alerts, incidents, explanations and risk

Phase 3 turns raw detections into **incidents** that a safety officer can act on. A rule engine decides when a
violation is real. A risk score ranks it and says why. An EigenCAM heatmap shows where the model looked. The alert
reaches every open browser over a WebSocket in well under a second.

![Alert toast on the dashboard](screenshots/p3-toast.png)

## What was built

### Vision worker (`backend/app/ml/`)

| File | What it does |
| --- | --- |
| `rules.py` | Pure, testable `RuleEngine`. Three rules: **missing PPE**, **restricted zone**, **fall**. Each needs persistence (6 of the last 10 frames by default), has a 60 s cooldown per person and rule, and sends a "still happening" update every 5 s. Every alert carries a **rule trace**: the checks it passed, in order. |
| `risk.py` | Risk score 0-100 as a weighted sum of five factors, with the breakdown stored on the incident. |
| `xai.py` | EigenCAM for YOLO, plus two numbers: **evidence share** (heat inside the flagged box) and **attention lift** (share ÷ box area; 1.0 means no focus). |
| `fall.py` | Torso angle from pose keypoints; `PoseFallConfirmer` runs `yolo26n-pose.pt` on the person crop to confirm a fall. |
| `incidents.py` | Builds the incident document, saves the snapshot, publishes `incident.created` / `incident.updated` to Redis. EigenCAM runs on a background thread so it never delays the alert. |
| `runner.py`, `worker.py` | Each camera runner feeds the rule engine; the worker wires in the incident writer and pose model. |

### API (`backend/app/`)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/incidents` | Filter by status (`active` = open + acknowledged), severity, camera, rule, time; sort; paginate. |
| `GET /api/v1/incidents/summary` | Open counts by severity, plus today's total. |
| `GET /api/v1/incidents/latency` | Alert delivery latency: median, 95th percentile, max, share under 1 s. |
| `GET /api/v1/incidents/{id}` | Full incident: risk breakdown, rule trace, XAI numbers, history. |
| `GET /api/v1/incidents/{id}/image/{snapshot\|heatmap}` | Images (token in query, like the live stream). |
| `POST /api/v1/incidents/{id}/actions` | `acknowledge`, `resolve`, `false_positive`, `reopen` (reopen: managers and admins). Wrong transitions return 409. Every action is audit-logged. A false positive also stores a **feedback** record for retraining. |
| `WS /api/v1/ws?token=` | Pushes incident events. One Redis subscription fans out to all sockets. |

### Frontend (`frontend/src/`)

- **Alerts page** (`/incidents`): tabs for Needs attention, Resolved, False positives and All; filters for severity,
  type and camera. Filters live in the URL.
- **Incident detail** (`/incidents/:id`): snapshot and heatmap tabs, risk breakdown, "Why this alert fired" trace,
  details, history and the action buttons.
- **Live alerts**: toast with a **View** button, optional alert tone (WebAudio, off by default), and a notification
  bell. The bell shows alerts that arrived in this tab, or the newest open alerts after a reload. The socket
  reconnects with backoff and shows its state.
- **Dashboard**: an "Open alerts" card with counts by severity, the latest alerts and the measured delivery latency.
  The live camera page shows that camera's open alerts.

Severity always shows as icon + word + colour, never colour alone.

## Results (local end-to-end run, demo video, CPU)

| Check | Target | Result |
| --- | --- | --- |
| Alert latency (frame captured → WebSocket send) | < 1 s | median **87 ms**, p95 **177 ms**, max 304 ms, **100 %** under 1 s (84 alerts) |
| Detection → incident stored | | 33-120 ms |
| Feedback stored | yes | false positive writes a `feedback` document (tested) |
| 3-click path | toast → incident → resolve | **View → Resolve → Resolve** (or View → Acknowledge, 2 clicks) |
| EigenCAM focus (median attention lift on the person box, 40 incidents) | > 1 | **1.76×** after the border fix (0.96× before) |

Backend: 112 tests, 92 % coverage. Frontend: 52 tests.

## Decisions and assumptions

- **Risk formula.** `score = 100 × Σ weight × factor`. Weights: hazard 0.35 (fall 1.0, restricted zone 0.85, no
  helmet 0.8, no vest 0.6 …), zone criticality 0.25 (the zone's 1-5 setting), repeat violations in 24 h on the camera
  0.15 (caps at 5), detector confidence 0.15, persistence 0.10 (caps at 10 s). Severity: critical ≥ 75, high ≥ 55,
  medium ≥ 35, else low. The weights are a stated design choice, shown on every incident, and easy to change in
  `risk.py`. Phase 7 checks the ranking against officers' labels.
- **Persistence 6 of 10 frames, confidence ≥ 0.45.** The first live run (3 of 5 frames, no confidence floor) produced
  many short-lived alerts. These defaults wait about 1.2 s and ignore weak boxes. All are `.env` settings.
- **Tracker id switches don't open new incidents.** When a person is re-tracked under a new id, a new key that
  overlaps a recently alerted box for the same rule, violation and zone joins that incident.
- **Fall = box shape change + pose check.** The box going from upright (w/h ≤ 0.8) to lying (≥ 1.2) within 2 s makes
  a candidate. The pose model then checks the torso angle. Set `FALL_POSE_MODEL=` (empty) to use the shape check
  only. Without a fall clip in the demo video, the fall rule is covered by unit tests only.
- **EigenCAM border fix.** Zero padding lights up the outer cells of every feature map, and the first principal
  component often follows that frame instead of the content. We neutralise a one-cell border before normalising. In
  the sweep, raw activation energy focused even more (3.5× lift). That is a good ablation for the paper, but it is
  not EigenCAM, so the app keeps EigenCAM. The sweep used annotated snapshots, so treat the numbers as indicative.
- **The demo video is a 60 s slideshow of dataset photos.** Every photo is a new scene with new people, so it makes
  about 25 incidents per loop. A real camera makes far fewer. For a quieter demo, raise `ALERT_COOLDOWN_SECONDS`.
- **Latency is measured, not assumed.** The frame timestamp travels with the incident. The API records the time
  until the socket send in Redis (last 1,000) and on the incident (`delivery`).

## How to run

```bash
docker compose up --build            # API, worker, frontend, Mongo, Redis
docker compose exec api python -m app.scripts.seed
```

Open http://localhost:8080, sign in as `officer@safevision.example.com` (password from `.env`), and wait a few
seconds on the dashboard. Alerts from the demo camera start arriving.

Without Docker:

```bash
cd backend && uvicorn app.main:app --reload            # API
cd backend && python -m app.ml.worker                  # vision worker
cd frontend && npm run dev                             # http://localhost:5173 (proxies /api and the WebSocket)
```

## How to test

```bash
cd backend && ruff check . && pytest -q --cov=app      # needs Mongo on localhost:27017
cd frontend && npm run lint && npm run typecheck && npm test
```

New tests:

- `tests/test_rules.py`: persistence, flicker, zones, cooldown and "seen" updates, tracker id switches, the
  confidence floor, restricted zones, falls with and without pose, risk maths and severity bands.
- `tests/test_incidents.py`: incident building, the writer and Redis events, list filters and counts, the actions
  state machine and feedback, image auth, the broadcaster (relay and latency), WebSocket auth, and a real EigenCAM
  pass when PyTorch is installed.
- `src/__tests__/incidents.test.tsx`: list and filters, detail page, actions dialog, the live stream toast and bell,
  the bell after a reload, and the reconnect backoff.

## Demo script (about 4 minutes)

1. Sign in and stay on the dashboard. A toast arrives ("High: No helmet"), and the bell count goes up. Point at
   "Alert delivery … 100 % under 1 s".
2. Click **View** on the toast. On the incident page, walk through the risk breakdown, then **Why this alert fired**:
   detection, person match, zone check, persistence, cooldown.
3. Switch to **Heatmap**. Show where the model looked and read the evidence-share line. Explain that low focus is a
   hint of a false positive.
4. Click **Resolve**, type a note, and confirm. The history shows who resolved it and when.
5. Open another alert and mark it as a **False positive**. Explain that the frame is stored as feedback for the next
   training round (Phase 7).
6. Open **Alerts**, filter by severity, then switch to the **Resolved** tab.

![Incident detail](screenshots/p3-detail.png)
![EigenCAM heatmap](screenshots/p3-heatmap.png)
![Alerts list](screenshots/p3-incidents.png)
