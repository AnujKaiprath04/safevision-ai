# Phase 7: Quality, research results and release

Phase 7 measures every claim the paper makes with a script anyone can re-run. It also adds an end-to-end browser test,
tests the full `docker compose` deployment in CI, and writes the release documents: API reference, EC2 guide, demo
video script and viva prep.

All results tables are gathered in [`research/RESULTS.md`](../research/RESULTS.md).

![EigenCAM on validation images: trained model vs randomised weights](../research/figures/xai_examples.png)

## Evaluation scripts

Each script imports the app's own pipeline code from `backend/`, so it measures exactly what runs in production. Each
one writes `results.json` (all detail) and `RESULTS.md` (the table) under `research/metrics/<name>/`.

| Script | Question it answers | Where it ran |
| --- | --- | --- |
| `ml/eval/benchmark.py` | How fast is the whole live loop per frame (read, YOLO + ByteTrack, zones and rules, draw, JPEG)? | Build sandbox CPU |
| `ml/eval/rule_ablation.py` | How many false alerts does the temporal rule remove, and what does it cost in recall and delay? | Build sandbox CPU, about 30 min |
| `ml/eval/xai_eval.py` | Do the EigenCAM heatmaps focus on the labelled objects, and do they pass the model-randomisation sanity check? | Build sandbox CPU, about 12 min |
| `backend/app/rag/eval.py` | Which retrieval mode finds the right SOP clause or incidents: BM25, dense, hybrid or hybrid + reranker? | GitHub Actions (`rag-smoke` job), because Hugging Face is blocked in the sandbox |
| `ml/eval/collect.py` | Gathers every table into `research/RESULTS.md` | Anywhere |

Detector accuracy comes from Phase 2b (`ml/training/evaluate.py`, `research/metrics/comparison.md`).

### Results in brief

- **Speed:** with the default 640 px input on a 4-thread Xeon CPU, the whole live loop runs at **26 FPS** (YOLOv8n,
  38 ms median per frame). That keeps up with 5 cameras sampled at 5 frames/s per process. At 480 px it reaches
  36 FPS (7 cameras), but we did not measure accuracy at 480 px. The detector takes 90 % of the time; zones and
  rules take 0.1 ms.
- **Temporal rule:** we compared the default (6 of the last 10 frames) with alerting on any single frame.
  - Wrong alerts fell from **29 to 2**, and precision rose from **0.861 to 0.987**.
  - The cost: recall fell from 0.644 to 0.495, and the median alert came 1.0 s later.
  - "3 of 5 frames" sits in between (0.970 precision, 0.521 recall).
- **Explainability:** across 200 validation images, the heat inside ground-truth boxes was 2.03× what the box's area
  alone would get for people, 2.89× for heads and 2.80× for torsos. The hottest pixel landed on a labelled object
  **85.5 %** of the time, against 38.7 % for a random point.
  - With randomised weights both measures collapse to chance (0.77×, 38.0 %), so the maps reflect what the model learned.
  - Without the Phase 3 border fix, the pointing game drops to 66.5 %.
- **Retrieval** (real models, CI run 47675375649; 34 questions over the SOP and 197 demo incident summaries):
  - Hybrid + reranker scored the best MRR@10, **0.848**, against 0.718 for BM25, 0.681 for dense and 0.783 for hybrid
    without the reranker.
  - Dense retrieval alone missed exact codes such as "EN ISO 20471" (exact-term MRR 0.083) but beat BM25 on incident
    lookups (P@5 0.850 vs 0.650).
  - The hybrid modes keep both strengths.
  - The reranker costs about 1.1 s per question on a CI runner, against 12 ms for hybrid without it.
  - Four questions found nothing relevant in the top 10 with the reranker. Two of them failed in every mode:
    "Someone has collapsed…" (the SOP says "person-down alert") and "The camera flagged a worker who was wearing a
    helmet…". Every question's rank is in `results.json`.

### How the rule ablation works (and its limit)

Real CCTV with labelled violations isn't available, so the ablation uses simulated clips.

- **The clips:** every validation image that shows a person becomes a 6-second clip at 5 frames/s.
- **The noise:** each frame gets new camera-style noise (shift, zoom, brightness, sensor noise, JPEG). This makes
  the detector flicker the way it does on real video, while the ground-truth boxes stay known.
- **The replay:** YOLO + ByteTrack run once per frame. Each rule setting then replays the same detections through the
  app's own `RuleEngine`.
- **The limit:** this measures how the rule responds to detector flicker. It does not measure real people moving.
  Validating on real site footage is listed as future work.

## Tests

| Layer | What runs | Result |
| --- | --- | --- |
| Backend unit and API tests | `pytest --cov` (fails under 70 %) | 189 passed, 93 % coverage |
| Frontend component tests | `npm run test:coverage` (fails under 70 % of lines) | 89 passed, 73 % of lines |
| End-to-end (Playwright) | `frontend/e2e/alert-flow.spec.ts`: an officer signs in, a live alert arrives, they open it, acknowledge it and resolve it with a note | Passes locally and in the CI `e2e` job |
| Deployment smoke test | CI `deploy-smoke`: `docker compose build` and `up` for every service, then the checks below | Passes in CI |
| Retrieval smoke test and evaluation | CI `rag-smoke`, with the real Hugging Face models | Passes in CI |

**What the deployment smoke test checks:**

- Seed the data, then sign in through Nginx.
- Call the settings, models and cameras endpoints.
- Confirm that the vision worker starts the demo camera.
- Confirm that no service has exited.

**How the end-to-end alert is raised:** `backend/tests/e2e/raise_alert.py`. It feeds fixed detections to the real rule
engine. The incident writer, Redis, the WebSocket and the browser are all real; only the camera and detector are stand-ins.

Run the end-to-end test locally while the API is on :8000 and Vite is on :5173:

```bash
cd frontend
E2E_PYTHON=../backend/.venv/bin/python npx playwright test
```

## Release documents

| File | What it is |
| --- | --- |
| [`docs/api.md`](api.md) + [`docs/openapi.json`](openapi.json) | All 67 operations, grouped by area. Generated by `python -m app.scripts.export_openapi`; a test fails if it goes stale. |
| [`docs/deploy-ec2.md`](deploy-ec2.md) | One-instance EC2 deployment: instance choice, security group, Docker, `.env`, HTTPS with Caddy, the GPU option, backups |
| [`docker-compose.gpu.yml`](../docker-compose.gpu.yml) | GPU override for the vision and video workers (CUDA PyTorch plus a GPU reservation). Untested: there is no GPU here. |
| [`docs/demo-video-script.md`](demo-video-script.md) | A 6-minute shot list with narration |
| [`docs/viva-prep.md`](viva-prep.md) | The pitch, the numbers to quote with their sources, likely questions with answers, and limitations |

## Re-run everything

```bash
# Detector data: the Construction-PPE dataset (see ml/datasets), e.g. ~/datasets/construction-ppe
python ml/eval/benchmark.py --imgsz 640 480
python ml/eval/rule_ablation.py --dataset ~/datasets/construction-ppe
python ml/eval/xai_eval.py --dataset ~/datasets/construction-ppe
(cd backend && python -m app.rag.eval)    # downloads the models once
python ml/eval/collect.py                 # research/RESULTS.md
```

## Known limits

- The detector was trained on one public dataset (Construction-PPE, 12 classes, no mask class), on CPU.
- The rule ablation uses simulated clips, as explained above.
- The retrieval set is 34 hand-written questions over one sample SOP and a generated demo week.
- RAGAS faithfulness was not run. It needs an LLM judge, and no Groq key is set. Report numbers are checked by the
  validator instead (0 mismatches).
- EC2 is documented and the same `docker compose` deployment is tested in CI, but it has not been run on AWS from here.
  The GPU path has not been tested.
