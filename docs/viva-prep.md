# Viva preparation

Short answers to the questions examiners usually ask, with the numbers to quote and where each number comes from.
Every number below is in `research/` and can be regenerated with the command shown next to it.

## The one-minute pitch

CCTV is everywhere on industrial sites, but nobody can watch every screen for a whole shift. SafeVision AI detects
missing PPE and restricted-zone entry, and confirms a violation over several frames before it raises an alert. Each
alert comes with three explanations:

- a heatmap of where the model looked
- a rule trace of the checks it passed
- a risk score with its weighted factors

Officers can ask questions in plain English and get answers that cite the alert or the SOP clause they came from.
Reports are generated from database numbers and checked against them before the PDF is made.

**What is new:** most PPE papers stop at detector mAP. We evaluate the whole loop of detect, explain, prioritise and
query, with one script per claim.

## Numbers to know

| Claim | Number | Source (re-run with) |
| --- | --- | --- |
| Detector accuracy (YOLOv8n, CPU-trained 95 epochs, 12 classes) | mAP50 **0.771**, mAP50-95 **0.544**, P 0.876, R 0.716 | `research/metrics/cpu-yolov8n/metrics.json` (`ml/training/evaluate.py`) |
| Weakest classes | no_goggle mAP50-95 0.118, no_gloves 0.399, no_helmet 0.407 | same file, per class |
| Baseline (Phase 2, 7 epochs) | mAP50-95 0.463, so training to convergence gave **+0.081** | `research/metrics/comparison.md` |
| Alert latency (frame captured to WebSocket) | median **87 ms**, p95 177 ms, 100 % under 1 s (84 alerts) | `docs/phase-3.md`, `GET /api/v1/incidents/latency` |
| Pipeline speed on CPU (4-thread Xeon, whole loop: read, YOLO + ByteTrack, rules, draw, JPEG) | **26 FPS** at 640 px (38 ms median), 36 FPS at 480 px: 5 cameras at 5 fps per process | `research/metrics/benchmark/` (`ml/eval/benchmark.py`) |
| Temporal rule (6 of 10 frames vs alert on any single frame, simulated clips) | wrong alerts **29 → 2**, precision **0.861 → 0.987**; recall 0.644 → 0.495; median delay 1.0 s | `research/metrics/rule-ablation/` (`ml/eval/rule_ablation.py`) |
| Heatmap focus (EigenCAM, 200 val images, ground-truth boxes) | median lift person **2.03×**, head 2.89×, torso 2.80×; pointing game **85.5 %** vs 38.7 % chance; randomised weights: 0.77× and 38.0 % (fails, as it should) | `research/metrics/xai/` (`ml/eval/xai_eval.py`) |
| Retrieval, 82 questions (48 held out) over the SOP + a demo week of incidents (real models, CI run 47679987227) | hybrid + reranker MRR@10 **0.839** [95% CI 0.76–0.91], Hit@1 0.805 vs BM25 0.678 / dense 0.657 / hybrid 0.730; held-out questions 0.833; exact-term questions: dense 0.233, hybrid + reranker 1.000; reranker vs hybrid +0.109 (p = 0.001); reranking costs ~1 s per question on a CI runner | `research/metrics/rag/` (`python -m app.rag.eval`) |
| Report numbers | 0 mismatches between the PDF text and the database (validator) | `tests/test_reports.py` |
| Tests | backend 189 tests, 93 % coverage; frontend 89 tests, 73 % of lines; Playwright end-to-end (sign in, live alert, resolve); full-stack `docker compose` smoke test | CI |

## Likely questions

**Why YOLO and not a transformer detector (RT-DETR, DINO)?**
The target was real-time inference on a CPU or a single mid-range GPU, with tracking. Nano YOLO models are around
3 M parameters and run at about 27 FPS on a server CPU (37 ms per image in the comparison runs). We compared three
YOLO families with the same 3.5-hour training budget. v8n, 11n and 26n landed within 0.012 mAP50-95 of each other,
so the family matters less than the training budget and the data.

**Why are no_helmet and no_vest weaker than helmet and vest?**
They are rarer in the data, and "absence" is visually varied: a bare head, a cap or a hood all count. The
Construction-PPE EDA (`research/eda/construction-ppe/`) shows the class imbalance. This is also why the temporal
rule exists: a single uncertain frame should not raise an alert.

**How do you know the heatmaps are not just edge detectors?**
The model-randomisation test (Adebayo et al., 2018). With re-initialised weights the same EigenCAM drops from a median
2.03× lift on people to 0.77×, and the pointing game falls from 85.5 % to 38.0 %, which is chance (38.7 %). So the
maps depend on what the model learned. The one-cell border fix matters too: without it the pointing game is 66.5 %.

**Why EigenCAM and not Grad-CAM?**
A detector has no single class score to differentiate, and EigenCAM needs no gradients, so it runs in the background
thread without slowing detection. It is class-agnostic. That is a limitation, and it is why we score it against the
ground-truth boxes instead of trusting how it looks.

**How is the risk score built? Isn't it arbitrary?**
It is a weighted sum of five normalised factors: hazard of the missing item, zone criticality, repeats in 24 h,
detector confidence and persistence. The weights are visible on every alert and can be changed on the Settings page
(they must add up to 1). The ordering is a design choice made with the SOP; we did not claim that it is learned.
Future work: fit the weights to officers' acknowledge times or false-positive labels, which the system already stores.

**What does the temporal rule cost?**
Delay and some recall. On 200 simulated clips the default rule cut wrong alerts from 29 to 2 (precision 0.861 to
0.987) compared with alerting on any single frame, but found 49.5 % of the ground-truth violations instead of 64.4 %,
and the median alert came 1.0 s later. The lost recall is mostly violations the detector only sees in a few frames;
on a real site the same person stays in view for longer than a 6-second clip, so we expect less loss there, but we
have not measured that. "3 of 5 frames" is the setting to choose if recall matters more (0.970 / 0.521).

**Why hybrid retrieval? Why a reranker?**
SOPs contain exact codes (IS 2925, EN ISO 20471) that dense embeddings blur, and people also ask in paraphrase
("someone collapsed" for "person-down alert"), which BM25 misses. Reciprocal Rank Fusion combines the two without
tuning, and a cross-encoder reranker then rescores the top 20. Measured on 82 questions, 48 of them written after the
retriever was frozen: dense retrieval scored MRR 0.233 on exact-term questions while BM25 scored 0.917; dense beat BM25
on incident lookups (P@5 0.767 vs 0.589). Hybrid + reranker had the best overall MRR (0.839 vs 0.678 for BM25 and 0.657
for dense), 0.833 on the held-out questions, and 1.000 on exact terms. Be precise about what is significant: the
reranker's gain over hybrid is (+0.109, p = 0.001), but hybrid fusion alone over BM25 is not (+0.053, p = 0.14).
The price is latency: about 1 s per question for the reranker on a GitHub-hosted CI runner, against 10 ms for hybrid
without it. That is acceptable next to an LLM call of several
seconds; on a slow server, plain hybrid (`mode="hybrid"` in `retrieve`) is the fallback.

**Can the LLM make up numbers?**
Counts come from a tool (`count_incidents`) that runs a MongoDB aggregation, and the answer cites that tool result
as a source. Reports are validated: every number in the generated text must match a number from the facts, or the
narrative is regenerated and, if it is still wrong, replaced by a template. Without an API key, the Copilot returns
sources only.

**Privacy?**
- Only cropped evidence frames and heatmaps of alerts are stored, not continuous video (except uploaded clips).
- Access is role-based and every change is audited.
- Faces are not identified. Tracking IDs are per camera and reset when the tracker restarts.

**What would you do with more time?**
1. Train on a merged dataset with masks (SH17) on a GPU.
2. Validate on real site footage with labelled violations (the rule ablation uses simulated clips).
3. Run a user study with safety officers on whether explanations speed up review.
4. Learn the risk weights from feedback.
5. Run RAGAS faithfulness with an LLM judge.

## Limitations to state before you're asked

- The detector was trained on one public dataset (Construction-PPE, 12 classes, no mask class). It was trained on CPU
  because of the free-tier budget.
- The rule ablation uses simulated camera noise on still images, not real video.
- The demo week of incidents is generated (and labelled as demo data). Analytics on it show that the features
  work; they say nothing about a real site.
- The retrieval set has 82 questions (48 held out) over one sample SOP that we wrote, and the questions were written
  by the same team. That is enough to compare the methods on this corpus, not enough to claim general results.
- EC2 deployment is documented and the full stack is tested with `docker compose` in CI, but it has not been run on
  AWS from this repository.
