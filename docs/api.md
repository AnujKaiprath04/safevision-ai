# API reference

SafeVision AI API 0.1.0. Generated from the OpenAPI document by `python -m app.scripts.export_openapi`; the full schema is in [openapi.json](openapi.json), and a running API serves interactive docs at `/docs`.

Authentication: send `Authorization: Bearer <access token>` (from `POST /api/v1/auth/login`). Media URLs (snapshots, heatmaps, PDFs, videos) take `?token=` instead, so they work in `<img>` and `<video>` tags. Errors have one shape: `{"error": {"code", "message", "details", "request_id"}}`.

## Analytics

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/analytics/cameras` | Per-camera comparison |
| GET | `/api/v1/analytics/export.csv` | Incidents in range as CSV (streamed) |
| GET | `/api/v1/analytics/heatmap` | Incidents per zone and hour of day |
| GET | `/api/v1/analytics/kpis` | Headline numbers: compliance %, incidents, MTTA, MTTR |
| GET | `/api/v1/analytics/trends` | Incidents by severity and compliance per hour or day |
| GET | `/api/v1/analytics/violation-types` | Incidents per violation type |

## Auth

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/auth/change-password` | Change my password |
| POST | `/api/v1/auth/forgot-password` | Send a password reset link (always answers 202) |
| POST | `/api/v1/auth/login` | Sign in with email and password |
| POST | `/api/v1/auth/logout` | Sign out this device |
| GET | `/api/v1/auth/me` | The signed-in user |
| PATCH | `/api/v1/auth/me` | Update my profile and preferences |
| POST | `/api/v1/auth/refresh` | Get a new access token |
| POST | `/api/v1/auth/reset-password` | Set a new password from a reset link |

## Cameras

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/cameras` | List cameras with live status |
| POST | `/api/v1/cameras` | Add a camera |
| POST | `/api/v1/cameras/upload` | Upload a video file |
| GET | `/api/v1/cameras/{camera_id}` | Get a camera |
| PATCH | `/api/v1/cameras/{camera_id}` | Edit, enable or disable a camera |
| DELETE | `/api/v1/cameras/{camera_id}` | Delete a camera and its zones |
| GET | `/api/v1/cameras/{camera_id}/snapshot` | Latest frame without overlays (JPEG), used to draw zones |
| GET | `/api/v1/cameras/{camera_id}/stream` | Live annotated video (MJPEG). Pass ?token=<access token>. |

## Copilot

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/copilot/chat` | Ask the Copilot (answers cite their sources) |
| GET | `/api/v1/copilot/sessions` | Your recent chats |
| GET | `/api/v1/copilot/sessions/{session_id}` | One chat with all messages |
| DELETE | `/api/v1/copilot/sessions/{session_id}` | Delete a chat |
| GET | `/api/v1/copilot/status` | Is the LLM configured, and how much is indexed |
| GET | `/api/v1/documents` | Knowledge documents (SOPs, guidelines) |
| POST | `/api/v1/documents` | Upload a PDF, Markdown or text file |
| DELETE | `/api/v1/documents/{doc_id}` | Delete a document and its index entries |
| GET | `/api/v1/documents/{doc_id}/file` | Open the original file (token in query, for links) |
| POST | `/api/v1/documents/{doc_id}/reindex` | Index a document again |

## Handovers

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/handovers` | Recent handover summaries, newest shift first |
| POST | `/api/v1/handovers` | Prepare a handover summary in the background |
| GET | `/api/v1/handovers/{handover_id}` | One handover summary (poll while it is generating) |
| POST | `/api/v1/handovers/{handover_id}/receive` | Incoming lead confirms they have read it |

## Incidents

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/incidents` | List incidents |
| GET | `/api/v1/incidents/latency` | Alert latency (frame captured -> browser socket) |
| GET | `/api/v1/incidents/summary` | Open incident counts by severity |
| GET | `/api/v1/incidents/{incident_id}` | Incident detail |
| POST | `/api/v1/incidents/{incident_id}/actions` | Acknowledge, resolve, false positive, reopen |
| GET | `/api/v1/incidents/{incident_id}/image/{kind}` | Snapshot or heatmap (JPEG; token in query for <img>) |

## Reports

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/reports` | Recent reports, newest first |
| POST | `/api/v1/reports` | Generate a report in the background |
| GET | `/api/v1/reports/{report_id}` | One report (poll this while it is generating) |
| GET | `/api/v1/reports/{report_id}/pdf` | Download the PDF (token in query, for links) |

## Settings

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/audit-logs` | Who did what, and when (admins) |
| GET | `/api/v1/audit-logs/actions` | Distinct action names, for the filter |
| GET | `/api/v1/feedback` | False-positive feedback collected for retraining |
| GET | `/api/v1/feedback/export` | Download false positives as a YOLO hard-negative set (zip; token in query) |
| GET | `/api/v1/models` | Weights files available to the vision worker |
| GET | `/api/v1/settings` | Detection, alert and risk settings in use |
| PATCH | `/api/v1/settings` | Change settings (cameras restart with the new values) |

## System

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/health` | Liveness check |
| GET | `/api/v1/health/ready` | Readiness check (Mongo, Redis) |

## Users

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/users` | List users |
| POST | `/api/v1/users` | Create a user |
| GET | `/api/v1/users/{user_id}` | Get a user |
| PATCH | `/api/v1/users/{user_id}` | Edit a user |
| DELETE | `/api/v1/users/{user_id}` | Deactivate a user (soft delete) |

## Video analysis

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/video-findings/{finding_id}/snapshot` | Annotated frame for a finding (token in query) |
| GET | `/api/v1/video-jobs` | Recent video analyses |
| POST | `/api/v1/video-jobs` | Upload a clip to analyse |
| GET | `/api/v1/video-jobs/{job_id}` | One analysis (poll while running) |
| DELETE | `/api/v1/video-jobs/{job_id}` | Delete an analysis and its files |
| POST | `/api/v1/video-jobs/{job_id}/cancel` | Stop an analysis |
| GET | `/api/v1/video-jobs/{job_id}/findings` | Alerts found in the clip, in order |
| GET | `/api/v1/video-jobs/{job_id}/timeline` | People and violation boxes per second |
| GET | `/api/v1/video-jobs/{job_id}/video` | The uploaded clip (token in query, for <video>; supports seeking) |

## Zones

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/cameras/{camera_id}/zones` | List a camera's zones |
| POST | `/api/v1/cameras/{camera_id}/zones` | Draw a new zone |
| PATCH | `/api/v1/zones/{zone_id}` | Edit a zone |
| DELETE | `/api/v1/zones/{zone_id}` | Delete a zone |
