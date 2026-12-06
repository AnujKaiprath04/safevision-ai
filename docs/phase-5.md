# Phase 5: Safety Copilot (RAG) and validated PDF reports

Phase 5 lets people ask questions in plain English ("Which zone had the most helmet violations last week and what
does the SOP say?") and get an answer where every claim links to a source that opens. It also generates daily and
weekly PDF reports whose written summary is checked number by number against the database.

![Copilot answer](screenshots/p5-copilot-answer.png)

## What was built

### Knowledge documents

- Managers and admins upload **PDF, Markdown or text** files (max 20 MB) from the Copilot page ("Documents").
  The extension is not trusted on its own: a PDF must start with `%PDF-`, text files must be UTF-8.
- The Celery worker extracts text (pypdf), splits it into ~900-character passages with 150 characters of overlap,
  and keeps each passage's **page** and **section** (Markdown headings or numbered titles like "3. Head protection").
- Incidents are indexed too: the worker turns every new or changed incident into a short factual paragraph
  (what, where, when, status, why it fired, officer notes) once a minute.
- A **sample SOP** (`backend/demo/knowledge/site-safety-sop.pdf`, its HTML source next to it) is included so the
  demo has something to cite. It says "SAMPLE" on every page. Replace it with real SOPs.

### Retrieval (`app/rag/retriever.py`)

Hybrid retrieval in three switchable modes, so the paper can compare them:

| Mode | How |
| --- | --- |
| `dense` | Cosine search over `BAAI/bge-small-en-v1.5` embeddings (ChromaDB) |
| `hybrid` | BM25 keywords + dense, fused with Reciprocal Rank Fusion (k = 60) |
| `hybrid_rerank` (default) | Hybrid top 20, rescored by a cross-encoder (`Xenova/ms-marco-MiniLM-L-12-v2`) |

Models run on ONNX Runtime through fastembed (no PyTorch) and download from Hugging Face on first use (~200 MB,
cached in the storage volume). `RERANK_MODEL=BAAI/bge-reranker-base` swaps in a stronger 1 GB reranker.

Assumption: the blueprint named LlamaIndex. I wrote the pipeline directly instead (about 200 lines): it is the same
algorithm, has fewer dependencies, and every step is visible and testable, which matters for the paper.

### Copilot answers (`app/rag/copilot.py`)

1. Retrieve the top 6 passages and incident summaries for the question.
2. Send them to the LLM as numbered sources, with one tool: **`count_incidents`**. It runs a real MongoDB
   aggregation (group by zone, camera, violation, severity, status or day; filter by violation, zone, camera,
   severity; periods such as `last_week` = the previous Monday to Sunday in the user's time zone).
   Counts therefore come from the database, never from the model.
3. Each tool result becomes a numbered source too. Its link opens the **Alerts list with the same filters and
   period**, so "[3]" really shows the incidents that were counted.
4. Citations that point at no source are removed. Document sources open the original file at the cited page
   (`#page=N`); incident sources open the incident.

LLM: Groq `openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b`. (Llama 3.3 70B from the blueprint was
retired by Groq on 16 August 2026.) **Without `GROQ_API_KEY`** the Copilot still works in *sources only* mode:
it lists the most relevant passages with working links and says why.

Chats are saved per user (`copilot_sessions`); nobody else can read, continue or delete them. Asking is limited to
12 questions per minute per user.

### Reports (`app/reports/`)

- `POST /reports {kind: daily|weekly, day, tz}` queues a job; the page polls until it is ready.
- **Facts** come from the Phase 4 analytics service (the same numbers as the Analytics page): KPIs, incidents per
  day by severity, zones, busiest hour, cameras, violation types.
- **Narrative**: the LLM writes a summary, highlights and recommendations from the facts JSON.
- **Number validator**: every number in the narrative must be one the facts allow (a fact, its usual roundings,
  ratios as percentages, durations in minutes or hours, numbers in dates and labels). On a mismatch the LLM gets
  one retry listing the bad numbers; if it fails again, a fixed template written from the facts is used. The
  template passes by construction (tested). The PDF footer states how many numbers were checked and the result.
- The PDF is HTML (Jinja2) rendered by WeasyPrint, with an inline SVG chart, and a notice when demo data is included.

![Weekly report PDF, page 1](screenshots/p5-weekly-pdf-1.png)

### API

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /documents` | everyone | Knowledge documents and their indexing status |
| `POST /documents` (multipart `file`, `title`) | manager, admin | Upload and queue indexing (audit-logged) |
| `POST /documents/{id}/reindex`, `DELETE /documents/{id}` | manager, admin | Re-index, or delete with its passages (audit-logged) |
| `GET /documents/{id}/file?token=` | everyone | The original file, inline (for citation links) |
| `GET /copilot/status` | everyone | Is an LLM configured, documents ready, passages indexed |
| `POST /copilot/chat` | everyone | `{message, session_id?, tz}` -> answer, sources, citations, tool calls |
| `GET/DELETE /copilot/sessions[/{id}]` | owner only | Chat history |
| `POST /reports`, `GET /reports`, `GET /reports/{id}` | manager, admin | Generate, list, poll |
| `GET /reports/{id}/pdf?token=` | manager, admin | The PDF |

`GET /incidents` also accepts `violation`, `zone` and `camera_name` now (used by count-source links).

### Infrastructure

- `docker-compose.yml` adds **`worker`** (Celery worker with an embedded beat schedule: incident indexing every 60 s)
  and **`chroma`** (`chromadb/chroma:1.5.9`, not exposed on the host).
- The API image installs Pango and DejaVu fonts for WeasyPrint.
- `CELERY_EAGER=true` runs jobs inside the API instead (tests and very small setups). Without `CHROMA_URL` the store
  is embedded under `STORAGE_DIR/chroma`.

## Run it

```bash
# .env: add your Groq key for written answers (optional, free at https://console.groq.com/keys)
GROQ_API_KEY=gsk_...

docker compose up --build -d
docker compose exec api python -m app.scripts.seed                       # users + demo camera (if not done)
docker compose exec api python -m app.scripts.seed_demo_week             # a week of DEMO incidents
docker compose exec worker python -m app.scripts.seed_demo_knowledge     # the SAMPLE SOP (downloads models once)
```

Sign in as the manager and open **Safety Copilot**.

## Demo script (3 minutes)

1. Copilot -> click "Which zone had the most helmet violations last week and what does the SOP say?".
2. The answer names the zone with its count [n] and quotes clause 3.5 of the SOP [m].
3. Click the count source: the Alerts list opens filtered to exactly those incidents ("Filtered by a Copilot answer").
4. Back, click the SOP source: the PDF opens at page 2, clause 3.5.
5. Reports -> Weekly -> pick a day last week -> Generate PDF. When it is ready the row shows
   "N numbers checked, 0 mismatches". Open the PDF.

Done-when checks: every cited source opens (test `test_demo_question_uses_count_tool_and_cites_sop` follows both links),
and the report validator shows 0 mismatches (`test_fallback_template_has_zero_mismatches`, `test_weekly_report_end_to_end`).

## Tests

- Backend: 168 tests pass (3 real-model smoke tests skip locally), 94% coverage. New: `test_rag.py` (chunking, RRF, all three modes, indexing), `test_copilot.py`
  (cited answers, count tool vs direct counts, tool errors and round limit, retrieval-only mode, 503s, sessions privacy,
  rate limit, upload validation, Groq fallback), `test_reports.py` (validator, retry, template fallback, PDF, RBAC).
  They use offline stand-ins (`tests/rag_fakes.py`): hashing embeddings, overlap reranker, in-memory Chroma, scripted LLM.
- `test_rag_smoke.py` runs the **real** models in CI (`rag-smoke` job) and checks that the demo question retrieves
  clause 3.5 in the top 3 in every mode.
- Frontend: 73 tests (11 new): citation parsing, source links, the Copilot flow, sources-only mode, upload checks,
  report list, generation and date validation.

## Screenshots

| | |
| --- | --- |
| ![Copilot](screenshots/p5-copilot-empty.png) | ![Documents](screenshots/p5-documents.png) |
| ![Reports](screenshots/p5-reports.png) | ![Copilot dark](screenshots/p5-copilot-answer-dark.png) |

The screenshots were taken in the build sandbox, where Hugging Face and Groq are blocked, so they show *sources only*
mode with offline test embeddings. With a Groq key the same page shows a written answer with citation chips.

## Known limits

- Scanned PDFs need OCR first (the upload says so when no text is found).
- The first question after start-up waits for the models to load (a few seconds; longer on the very first download).
- BM25 is rebuilt in memory when the store changes; fine for tens of thousands of passages, not millions.
