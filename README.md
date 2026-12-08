# SafeVision AI

Real-time, explainable workplace safety monitoring for construction sites, factories and warehouses.
SafeVision AI watches camera feeds, detects PPE and restricted-zone violations, explains every alert
with a heatmap and a readable rule trace, ranks alerts by risk, and lets managers question the
incident history in plain English.

> Final-year B.Tech project (CSE, Data Science, AI & ML). Built in seven phases; all are now in review.

## Status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Repo, Docker, auth + RBAC, layout shell, design system | **Done** |
| 2 | Cameras, zones, YOLO inference, live feed | **Done** |
| 2b | Dataset merge + EDA, training on GitHub (CPU) and Colab (GPU), model comparison | **In review** |
| 3 | WebSocket alerts, incident detail, XAI heatmaps, risk scoring | **In review** |
| 4 | Analytics dashboard, CSV export | **In review** |
| 5 | RAG Safety Copilot, LLM incident reports | **In review** |
| 6 | Video analysis, settings + model selector, audit log, landing page, onboarding tour | **In review** |
| 7 | Evaluation scripts and results, end-to-end test, deploy smoke test, release docs | **In review** |
| 8 | Confidence intervals, same-machine benchmark, held-out RAG questions, real-footage and GPU experiment kits | **In review** |
| 9 | Forklift near-miss alerts, shift handover summary, learning from false positives | **In review** |

The full blueprint (problem statement, architecture, schema, API list) is in the project's blueprint doc.
Per-phase notes are in [`docs/`](docs/).

## Results

Measured by scripts in this repository; every table, with the command to re-run it, is in
[`research/RESULTS.md`](research/RESULTS.md).

| Claim | Result |
| --- | --- |
| Detector (YOLOv8n, Construction-PPE validation, 12 classes) | mAP50 0.771, mAP50-95 0.544 |
| Live pipeline on a 4-thread CPU (640 px) | 26 FPS end to end: 5 cameras at 5 fps per process |
| Detector speed, all models on one runner (640 px, full pipeline) | YOLO26n 42.4 ms, YOLO11n 44.3 ms, YOLOv8n 48.0 ms per frame |
| Alert latency, frame to browser | median 87 ms, p95 177 ms |
| Temporal rule (6 of 10 frames) vs single-frame alerts, simulated clips | wrong alerts 29 → 2, precision 0.861 → 0.987 [95% CI 0.96–1.00], recall 0.644 → 0.495; same on 3 noise seeds |
| EigenCAM focus on ground-truth objects | pointing game 85.5 % (chance 38.7 %); randomised weights fall to chance |
| Copilot retrieval, 82 questions, 48 held out (hybrid + reranker vs BM25 / dense) | MRR@10 0.839 [0.76–0.91] vs 0.678 / 0.657; held-out 0.833; reranker gain p = 0.001 |
| Report narrative vs database | 0 mismatched numbers (validator) |
| Forklift near-miss rule, simulated clips (1 body height, 6 of 10 frames) | precision 0.690 [0.48–0.86], recall 0.571; persistence cuts wrong alerts 39 → 24 per hour (p = 0.036) |
| Retraining on 106 simulated officer false positives vs a control arm (held-out clips) | wrong alerts 66 → 48 (control) → 42 per hour (feedback); feedback vs control not significant (p = 0.80) |
| Handover note validator, 1,796 corrupted numbers | catches 100 % of invented numbers, 64 % of digit slips, 48 % of miscounts, 0 % of real numbers in the wrong place |

More: [API reference](docs/api.md) · [EC2 deployment](docs/deploy-ec2.md) · [demo video script](docs/demo-video-script.md) ·
[viva prep](docs/viva-prep.md) · phase notes in [`docs/`](docs/).

## Screenshots

| Live monitoring | One camera |
| --- | --- |
| ![Live grid](docs/screenshots/p2-live-grid.png) | ![Live camera](docs/screenshots/p2-live-camera.png) |
| **Drawing a zone** | **Cameras** |
| ![Zone editor](docs/screenshots/p2-zone-editor.png) | ![Cameras](docs/screenshots/p2-cameras.png) |
| **User management** | **Dark mode** |
| ![Users](docs/screenshots/users.png) | ![Users, dark](docs/screenshots/users-dark.png) |

## Quick start (Docker)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env
# Edit .env: set JWT_SECRET and SEED_ADMIN_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste as JWT_SECRET

docker compose up --build -d
docker compose exec api python -m app.scripts.seed               # 3 demo users + a demo camera
docker compose exec api python -m app.scripts.seed --demo-cameras 4   # optional: 4 demo cameras to fill the camera grid (more CPU)
docker compose exec api python -m app.scripts.seed_demo_week     # optional: a week of DEMO incidents for analytics
docker compose exec worker python -m app.scripts.seed_demo_knowledge  # optional: the SAMPLE SOP for the Copilot
```

For written Copilot answers and AI report summaries, put a free Groq key in `.env` as `GROQ_API_KEY`
(https://console.groq.com/keys). Without it the Copilot shows the matching sources and reports use a template summary.

Open http://localhost:8080 and sign in with one of the demo accounts (password = `SEED_ADMIN_PASSWORD`):

| Email | Role |
| --- | --- |
| admin@safevision.example.com | Admin |
| manager@safevision.example.com | Site Manager |
| officer@safevision.example.com | Safety Officer |

API docs (OpenAPI): http://localhost:8080/docs

## Local development (without Docker for the app)

```bash
# Databases only
docker run -d --name sv-mongo -p 27017:27017 mongo:7
docker run -d --name sv-redis -p 6379:6379 redis:7-alpine

# Backend (Python 3.11+)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env        # set JWT_SECRET, SEED_ADMIN_PASSWORD, FRONTEND_URL=http://localhost:5173
python -m app.scripts.seed
uvicorn app.main:app --reload  # http://localhost:8000/docs

# Frontend (Node 22)
cd frontend
npm install
npm run dev                    # http://localhost:5173 (proxies /api to :8000)
```

## Tests and checks

```bash
# Backend: needs MongoDB on localhost:27017 (Redis is faked in tests)
cd backend && ruff check . && ruff format --check . && pytest --cov

# Frontend
cd frontend && npm run lint && npm run typecheck && npm run test:coverage && npm run build

# End-to-end (API on :8000 and Vite on :5173 running, users seeded)
cd frontend && E2E_PYTHON=../backend/.venv/bin/python npx playwright test
```

GitHub Actions runs all of the above on every pull request, plus the real-model retrieval smoke test and evaluation,
and a deployment smoke test that builds every image and runs the whole stack with `docker compose`.

## Architecture

```mermaid
flowchart LR
  B["Browser: React 18 + Vite"] -->|"/api, /docs"| N["Nginx (frontend container)"]
  N --> A["FastAPI /api/v1"]
  A --> M[("MongoDB: users, cameras, zones, incidents, compliance, documents, chats, reports, settings, video jobs, audit_logs")]
  A --> R[("Redis: tokens, rate limits, live frames, camera status, job queue")]
  R --> W["Celery worker: indexing, reports (WeasyPrint)"]
  R --> VW["Video worker: offline clip analysis (YOLO)"]
  VW --> M
  W --> CH[("ChromaDB: SOP passages + incident summaries")]
  A --> CH
  A -->|"Copilot answers"| G["Groq LLM (optional)"]
  C["Cameras: RTSP / HTTP / file / webcam"] --> V["Vision worker: YOLO26 + ByteTrack"]
  V --> R
  V --> M
  A --- S[("Storage volume: uploaded videos")]
  V --- S
```

The complete target architecture is in the blueprint.

## Project structure

```
safevision-ai/
  backend/            FastAPI service
    app/api/          HTTP routes (v1) and dependencies (auth, roles)
    app/core/         config, logging, errors, security, Mongo/Redis clients, rate limiter
    app/models/       Pydantic schemas
    app/services/     business logic (auth, users, audit)
    app/ml/           vision pipeline: geometry, detector, runner, worker
    app/rag/          Copilot: chunking, embeddings, hybrid retrieval, LLM, cited answers
    app/reports/      report facts, validated narrative, HTML -> PDF
    app/workers/      Celery app and tasks (indexing, reports, video analysis)
    tests/            pytest suite
  frontend/           React 18 + TypeScript + Vite + Tailwind + shadcn/ui
    src/components/   ui (design system), layout (shell), states (empty/error/loading), auth guards
    src/pages/        one file per page
    src/lib/          API client, types, validation
    src/stores/       Zustand stores (auth, UI preferences)
  ml/                 training, evaluation scripts (ml/eval), demo-video builder, PPE weights
  research/           metrics and figures for the paper
  docs/               phase notes, screenshots
  docker-compose.yml
```

## Security notes

- Secrets only come from `.env` (git-ignored). The API refuses to start without a 32+ character `JWT_SECRET`.
- Passwords are hashed with bcrypt. Access tokens live 15 minutes in memory only; refresh tokens are httpOnly
  cookies scoped to `/api/v1/auth`, rotated on every use, and revoked on logout, password reset or deactivation.
  Reusing an old refresh token revokes every session for that user.
- Login and password-reset endpoints are rate-limited per IP and per email (Redis).
- CORS is locked to the origins in `CORS_ORIGINS`.
- Demo accounts are for local use only: change or deactivate them before deploying anywhere public.

## Credits

- Detection model and training: [Ultralytics](https://docs.ultralytics.com) YOLO26.
- Dataset and demo video images: Ultralytics Construction-PPE Dataset, Ultralytics team, November 2026,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: images letterboxed and joined into a
  video (`ml/training/make_demo_video.py`).
