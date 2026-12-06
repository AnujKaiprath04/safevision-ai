# Phase 6: Video analysis, settings, audit log, landing page and onboarding

Phase 6 adds the remaining product pages. You can upload a recorded clip and get a timeline of every PPE problem in it.
Admins can tune detection and pick the model from the browser, and they can see an audit trail of every change.
Visitors get a public landing page, and new users get a short guided tour.

![Video analysis results](screenshots/p6-video-results.png)

## What was built

### Offline video analysis

- **Upload:** `POST /api/v1/video-jobs` takes the file, an optional title, the required PPE (helmet, vest, mask,
  goggles, gloves or boots) and the frames to check per second (1 to 15; the UI offers 2, 5 or 10).
  - The container is sniffed. An `.mp4` that isn't really a video is refused.
  - Size is capped by `MAX_UPLOAD_MB`.
- **Processing:** a Celery task on its own `video` queue (4 h time limit) is served by the new `video-worker`
  container. That container is built from the vision image because it needs PyTorch.
  - It runs the same pipeline as live cameras: YOLO, ByteTrack, the 6-of-10 frames rule, the fall rule, risk scoring
    and the rule trace.
  - **Assumption:** the whole frame is treated as one synthetic zone that needs the PPE the uploader ticked, since a
    clip has no drawn zones.
  - Times are video time, not wall-clock time.
- **Progress:** written to Mongo about once a second (`progress`, `frames_done`, findings so far). The page polls it.
  - **Stop** sets `cancel_requested`. The worker checks it on every progress write.
- **Results:**
  - **Findings** are stored in their own `video_findings` collection, with a snapshot of the confirming frame.
    - **Assumption:** they are kept out of `incidents`, so a clip analysed for a demo doesn't change live alerts,
      analytics or the Copilot's counts.
  - **Timeline:** a per-second count of violation boxes and people, merged to at most 600 buckets.
- **Results page:**
  - Video player (served with range requests). Browsers can't play every codec, so there is a fallback message.
  - Summary.
  - Timeline chart: bars for the violation boxes seen, plus a findings strip coloured by severity. Hover for details,
    click to seek, and a table view is available.
  - A findings list that jumps the video to each finding.
  - "Why it was flagged": the snapshot, the rule trace and the risk breakdown.
- **Deleting:** the uploader, a manager or an admin can delete a job and its files. A running job must be stopped first.

### Runtime settings and model selector

- One Mongo document (`settings`, `_id: "runtime"`) is merged over the `.env` defaults. It holds:
  - detection confidence and alert confidence
  - the rule window and the sightings needed
  - the cooldown
  - the heatmaps on/off switch
  - the five risk-score weights, which must add up to 1
  - the active model file
- **Who can do what:**
  - `GET /settings`: everyone, so officers can see what is in use.
  - `PATCH /settings`: admins only. It sends only the changed fields, writes a `settings.update` audit entry with
    from and to values, and publishes a control message.
- **How changes reach the cameras:** the vision worker reloads the settings on every reconcile.
  - The settings version is part of each camera runner's version string, so cameras restart with the new values
    within a few seconds.
  - Risk weights, heatmaps and the explainer are updated in place.
- **Validation (on both the server and the page):**
  - each value stays within its range
  - sightings needed can't exceed the window
  - the weights must add up to 1
  - the model must be a `.pt` file that exists in the weights folder
- **Model list:** `GET /models` (admins only) lists the `*.pt` files next to `MODEL_PATH`. Their metrics come from
  `ml/weights/models.json`, which holds measured numbers from Phase 2 and 2b.
- **Settings page:**
  - Everyone gets **My notifications**: minimum severity, sound and email, saved to their account.
  - Admins get the editable detection form, with every default shown, "Use defaults" and "Discard changes".
  - The model table lists mAP50, mAP50-95, precision, recall and CPU latency.
  - Other roles see the same values, read-only.

### Audit log

- `GET /audit-logs` (admin) supports these filters:
  - `action`: an exact action, or a prefix such as `incident`, which matches `incident.*`
  - `entity_type` and `actor_id`
  - `q`: actor email or item id
  - `since` and `until`
- `GET /audit-logs/actions` lists the actions seen so far, for the filter menu.
- **The page shows:**
  - each action in plain English with its code (for example "Changed settings" and `settings.update`)
  - search, an action filter and a time range (default: the last 7 days)
  - expandable details (from → to values, IP address) and pagination
- Entries can only be added. No API edits or deletes them.

### Landing page and onboarding tour

- **Landing page:** `/` is now a public page. Its CTA reads **Sign in**, or **Open dashboard** when you're signed in.
  - Every number on it is a measured result from this project: mAP50 0.77 (Phase 2b), median alert latency 87 ms and
    EigenCAM focus 1.76× (Phase 3).
  - It also notes that these were measured on our own validation split.
- **Onboarding tour:**
  - Runs the first time a user signs in (`tour_completed = false`).
  - Walks through the sidebar one page at a time with Next, Back and Skip. Escape skips. Steps for pages the user's
    role can't open are left out.
  - Finishing or skipping saves `tour_completed` to the account.
  - "Restart tour" is in the account menu.

### States audit

Every page now has loading, empty and error states. Two gaps were fixed:

- The dashboard camera card showed "No cameras connected yet" when the request failed. It now shows an error with a retry.
- The recent alerts list's error message now has a retry link.

## API

| Method and path | Who | What |
| --- | --- | --- |
| `GET /settings` | everyone | Current values, defaults, version and who last changed them |
| `PATCH /settings` | admin | Change some values (audited) |
| `GET /models` | admin | Model files with metrics |
| `GET /audit-logs`, `GET /audit-logs/actions` | admin | Filtered, paged audit trail |
| `POST /video-jobs` | everyone | Upload a clip and queue it |
| `GET /video-jobs`, `GET /video-jobs/{id}` | everyone | List jobs and see progress |
| `GET /video-jobs/{id}/timeline`, `/findings` | everyone | Results (the timeline returns 409 until the job is done) |
| `POST /video-jobs/{id}/cancel`, `DELETE /video-jobs/{id}` | uploader, manager, admin | Stop or delete |
| `GET /video-jobs/{id}/video`, `GET /video-findings/{id}/snapshot` | everyone (token in the query) | Media |

## Run it

```bash
docker compose up --build -d          # now also starts video-worker
```

Open http://localhost:8080. The landing page appears first; sign in and the tour starts.

## Demo script (3 minutes)

1. **Landing page:** open `/`, then Sign in. The tour starts, so click Next a few times, then Skip.
2. **Video analysis:**
   - Pick a clip; the demo video from Phase 3 works (`ml/training/make_demo_video.py`).
   - Keep "helmet" and "vest" ticked and click **Upload and analyse**.
   - The progress bar fills. A 60 s clip took 24.5 s on CPU here, 2.45× real time.
3. **Results:**
   - Hover the timeline bars, click the strip to jump, and pick a finding.
   - The evidence panel shows the frame, the rule trace (for example "Seen in 6 of the last 10 frames") and the risk breakdown.
4. **Settings (as admin):**
   - Change the cooldown to 90 and save.
   - Try weights that add up to 1.15: Save is blocked and the message says why.
   - The model table shows YOLOv8n (mAP50 0.771) in use.
5. **Audit log:** the top entries are "Changed settings" (Details shows `60 → 90`) and "Uploaded a video".

Done-when: all pages have loading, empty and error states (see the states audit above). Phase 6 tests cover them for
the new pages.

## Measured in the build sandbox

The live check used the real YOLOv8n weights on CPU with the 60 s demo clip at 5 frames per second:

| Measure | Result |
| --- | --- |
| Frames checked | 300 |
| Processing time | 24.5 s (2.45× real time) |
| Findings | 23 (14 no helmet, 9 no vest) |

The demo clip is a slideshow of dataset photos, each with several workers, so most findings are short and some
overlap. Real footage with continuous tracking gives fewer, longer findings.

## Tests

- **Backend:** 187 tests pass (3 skip locally), 94% coverage.
  - `test_settings.py`: defaults, merge, RBAC, validation (ranges, weights sum, hits vs window, unknown model), audit
    entry, the control message, and the worker picking the new values up.
  - `test_video.py`: analysis on a generated clip with a scripted detector, timing, findings and timeline, cancel,
    failure on an unreadable file, upload sniffing, the permissions for each endpoint, and range requests.
- **Frontend:** 89 tests (15 new in `phase6.test.tsx`) covering:
  - settings: save only what changed, the weights-sum check, read-only for officers, the error state
  - audit log: details, filters, the empty state
  - landing page CTAs
  - tour: it runs, skip saves completion, it restarts, and it leaves out steps the role can't open
  - video: the upload checks, progress, findings and the failed state

## Screenshots

| | |
| --- | --- |
| ![Landing](screenshots/p6-landing.png) | ![Tour](screenshots/p6-tour.png) |
| ![Video list](screenshots/p6-video-list.png) | ![Video results dark](screenshots/p6-video-results-dark.png) |
| ![Settings](screenshots/p6-settings.png) | ![Audit log](screenshots/p6-audit.png) |
| ![Landing dark](screenshots/p6-landing-dark.png) | ![Audit dark](screenshots/p6-audit-dark.png) |

The sandbox's Chromium can't decode the demo clip's codec, so the player shows its fallback message. Chrome or Edge
play H.264 MP4 files normally.

## Known limits

- Only one video is processed at a time per `video-worker`. Add more replicas for more.
- Changed settings apply to new video jobs; a job that is already running keeps the values it started with.
- The tour points at the sidebar. On phones, where the sidebar is a drawer, it shows as centred cards.
