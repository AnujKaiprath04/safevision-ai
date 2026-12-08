# Phase 9: forklift near misses, shift handover, learning from false positives

Three features, each with a measured evaluation. The tables are in [`research/RESULTS.md`](../research/RESULTS.md).

## 1. Forklift near-miss alert

A new rule, `near_miss`. It fires when a **person on foot** has their feet within *N* body heights of a forklift box.

- **Distance.** The distance is measured from the person's foot point (the bottom centre of their box) to the forklift box. It is divided by the person's box height, so it means roughly the same thing near and far from the camera. Horizontal pixels are scaled by the frame's aspect ratio first.
- **Operators.** A person whose box lies at least 60% inside a forklift box is taken to be the driver and is skipped.
- **Persistence.** The rule uses the same persistence (6 of 10 frames), cooldown and same-subject merge as the other rules.
- **Hazard weight.** The risk score uses 0.9, between fall (1.0) and restricted zone (0.85).
- **Rule trace.** The trace gives the measured gap, for example "Feet at (0.40, 0.90) are 0.25 body heights from the forklift (limit 1.00)".
- **Setting.** Settings › *Forklift near-miss distance*. The default is 1.0, and 0 turns the rule off. `NEAR_MISS_DISTANCE` sets the default.
- **Depth check (added after Phase 9).** One camera cannot see depth, so a worker far *behind* a forklift can look close to it in the picture. The rule now also needs the person and forklift to look about the same distance from the camera: the person's box is 0.4–2.5× the forklift's height and their feet are within one forklift height of the forklift's ground line. Settings › *Near-miss depth check* (default on, `NEAR_MISS_DEPTH_CHECK`). Measured in `research/metrics/near-miss/RESULTS.md` against a by-eye depth audit: at 1.0 body heights wrong alerts fell 48 → 36 per hour with no recall lost, but the difference is not significant (p = 0.19); at 1.5 body heights 84 → 48 per hour for one missed person.
- **Limitation.** This is an image-plane approximation, not a calibrated ground distance. It underestimates how far apart two objects are when one is behind the other along the camera's line of sight. A homography from a calibrated camera would fix this; that is future work.

The rule needs a model with a `forklift` class. The shipped Construction-PPE weights have one. The planned 7-class SH17 model does not, so with that model the rule stays silent.

**Evaluation** (`python ml/eval/near_miss_eval.py --dataset <dir> --reuse-cache`):

- **Data.** 46 validation images show both a person and a forklift. They contain 43 labelled operators and 69 people on foot, of whom 35 are within 1 body height of a forklift.
- **Method.** The rule ablation's simulated clips are replayed through the rule. Ground truth is the same geometry applied to the labelled boxes, so this test measures detection, tracking and persistence, not whether a safety officer would agree with the definition.

| Distance | Persistence | Precision [95% CI] | Recall [95% CI] | Wrong alerts / hour |
| --- | --- | --- | --- | --- |
| 1.0 | Single frame | 0.520 [0.40, 0.64] | 0.743 [0.55, 0.89] | 39 |
| 1.0 | 6 of 10 (default) | 0.690 [0.48, 0.86] | 0.571 [0.37, 0.76] | 24 |

- **Effect of persistence.** It cuts wrong alerts by 15 per hour (p = 0.036) and costs 0.171 recall (p = 0.002).
- **Errors.** All 8 wrong alerts were either operators whose detected box sat less than 60% inside the forklift (5) or false forklift detections (3).
- **Improvements.** A forklift-specific detector and a ground-plane calibration are the obvious next steps.

## 2. Shift handover summary

The **Shift handover** page (all roles) shows one summary per shift. A summary has these parts:

- **Still open:** what was open when the shift ended, with severity, zone, how long each incident has waited, and whether it was acknowledged. Each incident links to its alert.
- **Counts:** incidents during the shift against the previous shift, hotspots, and how many were resolved or marked false positive.
- **For the next shift:** follow-up actions.
- **Received:** the incoming lead clicks **Mark as received** and can add a note. Their name and the time are recorded and audited.

How it works:

- **Shift times.** `SHIFT_STARTS=06:00,14:00,22:00` and `SITE_TIMEZONE=Asia/Kolkata` in `.env`. The code default for the time zone is UTC.
- **Automatic summaries.** Celery beat runs `handover_due` every 5 minutes. It writes the summary of the shift that just ended, once: a unique partial index on `(shift_start)` for scheduled summaries makes duplicate runs harmless.
- **Facts.** The facts describe the moment the shift ended. An incident counts as open at handover if it was detected before the end and not closed by then. So a summary written late, or regenerated, still describes that moment.
- **On demand.** *Summarise this shift so far* writes a summary up to now. *Last shift again* rewrites the previous shift.
- **Narrative.** The LLM writes the narrative under the same number validator as the reports: one retry, then a fixed template. Incident ids are removed from the facts before validation, so their digits never count as allowed numbers.

**Evaluation**: a mutation test of the validator (`cd backend && python -m app.scripts.eval_handover`).

- **Method.** 21 eight-hour shifts of demo incidents produce 449 numbers in the template notes. The validator raised no false alarms on the clean notes. Each number was then corrupted one at a time in four ways.

| Corruption | Caught |
| --- | --- |
| Invented number | 100% |
| Times ten (digit slip) | 64% |
| Off by one (miscount) | 48% |
| A real number from the facts, in the wrong place | 0% |

- **What this shows.** The validator checks that every number is allowed, not which fact a number belongs to. Small counts often equal some other fact, so miscounts slip through about half the time.
- **Why the page is still safe.** The handover page shows the structured counts and the open-incident table straight from the database, so a slipped number in the prose cannot hide an open incident.
- **Fix (after the test).** The LLM now writes every number as a placeholder that names its fact, for example `{open_at_end}`, `{pct:kpis.compliance}` or `{min:kpis.mtta_s}`, and the value is filled in from the database (`fill_placeholders` in `app/reports/narrative.py`). A placeholder that names no fact counts as a mismatch and triggers the retry. Digits typed outside placeholders still go through the membership check. In AI text, a number can therefore no longer be miscounted, slipped or swapped; the remaining risk is that the model names the wrong fact, and that choice is visible in the stored attempt record. This applies to reports and handovers. The template fallback writes its numbers straight from the facts. Measuring it with a real LLM needs `GROQ_API_KEY`.

## 3. Learning from false positives

**In the app**

- New incidents keep the clean frame (`frame_key`) and every detection in it (`frame_detections`).
- When an officer marks an incident a **false positive**, the `feedback` record gets both.
- Settings › **Learning from false positives** (admins) shows how many usable examples there are and downloads them as a YOLO zip (`/api/v1/feedback/export`).
- Each example is a *hard negative*. The labels are the model's own detections at confidence ≥ 0.35 (pseudo-labels), minus the false box and any same-class box overlapping it. Training then treats that region as background for that class (`app/ml/feedback.py`).
- Incidents created before Phase 9 have no saved frame and are counted separately.

**Retraining**

```bash
python ml/training/finetune_feedback.py --weights ml/weights/ppe-yolov8n.pt \
    --data datasets/construction-ppe/data.yaml --feedback safevision-false-positives.zip --name fp-round1
# copy runs/feedback/fp-round1/weights/best.pt to ml/weights/ and pick it on the Settings page
```

- **Recipe.** 10 epochs, SGD with lr0 0.002, no warm-up, fixed seed. Feedback images are repeated 3 times.
- **Control.** Leave out `--feedback` to train the control arm.
- **Safety.** The zip is checked for path traversal before it is unpacked.

**Evaluation** (simulated officer, with a control; `python ml/eval/feedback_loop.py --dataset <dir> --stage all`, about 2 hours on 4 CPU cores)

- **Split.** The 200 validation images are split into a feedback pool (even positions) and a held-out test set (odd positions).
- **Collecting feedback.** Pool clips under 3 noise seeds raise alerts in a zone that needs helmet, vest, gloves, boots and goggles. The most sensitive setting is used (alert on any sighting at confidence 0.25) so that enough examples are gathered. An oracle officer marks every alert with no matching labelled box as a false positive. Each one goes through the app's own export function.
- **Training.** Two arms are fine-tuned from the deployed weights with the same recipe and seed: *control* (training set only) and *feedback* (training set plus the hard negatives).
- **Testing.** All three models (deployed, control, feedback) are tested on the held-out half only. The test covers alert precision, recall and wrong alerts per hour with the default rule, plus per-class AP.

**Result (one training seed):**

| Model | Precision [95% CI] | Recall | Wrong alerts / hour [95% CI] | mAP50-95 |
| --- | --- | --- | --- | --- |
| Deployed (before) | 0.926 [0.88, 0.97] | 0.351 | 66 [30, 108] | 0.513 |
| Control: fine-tuned, no feedback | 0.946 [0.90, 0.98] | 0.362 | 48 [18, 84] | 0.516 |
| Fine-tuned with feedback | 0.951 [0.91, 0.99] | 0.351 | 42 [12, 78] | 0.517 |

- **Direction.** Wrong alerts fall from 66 to 42 per hour with no loss of recall, and the fine-tuned model has the fewest.
- **Significance.** No difference is significant. Feedback against control: −6 per hour, p = 0.80. Feedback against deployed: −24 per hour, p = 0.13.
- **Where the gain comes from.** Most of it comes from training for longer, which is what the control arm shows. What the feedback adds on top is too small to separate from noise with 93 hard-negative frames from 41 images and 100 held-out clips.
- **Per class.** AP for `no_boots` and `no_goggle`, two of the classes officers marked most, rises slightly. `no_vest` drops by 0.03.
- **What to claim.** The app makes the feedback loop possible and safe: frames are kept, export works, and a control arm is built into the evaluation. On this small, in-domain set, it does **not** show a significant effect. The test that matters is real site footage, where a new camera brings false positives the model has never seen.
- **Next round.** Gather more feedback, use 3 training seeds, and test on footage from the site that produced the feedback.

## Screenshots

| Shift handover | Received, with a note |
| --- | --- |
| ![Handover](screenshots/p9-handover.png) | ![Received](screenshots/p9-handover-received.png) |

| Near-miss setting | False-positive training set |
| --- | --- |
| ![Near-miss setting](screenshots/p9-settings-near-miss.png) | ![Feedback card](screenshots/p9-settings-feedback.png) |

Dark mode: [`p9-handover-dark.png`](screenshots/p9-handover-dark.png).

## Tests

| Area | Tests |
| --- | --- |
| Backend | `test_near_miss.py` (geometry, operators, off switch, cooldown, nearest forklift), `test_handover.py` (shift arithmetic across midnight, facts as of shift end, template has 0 mismatches on a seeded week, LLM retry, schedule writes once, API and permissions), `test_feedback.py` (labels, zip, API, admin only). `test_incidents` and `test_runner` cover the saved frame. |
| Frontend | `handover.test.tsx` (open items, link to the alert, mark as received, empty state). The Settings tests cover the feedback card. |
| ML | `test_finetune_feedback.py` (repeat, missing labels, path traversal, merged yaml) |

The backend, frontend (91) and ML (25) suites pass locally, and all 6 CI jobs pass.
