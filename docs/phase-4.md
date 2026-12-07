# Phase 4: Analytics dashboard and CSV export

Phase 4 answers "how safe are we, where and when, and how fast do we respond?". It adds a measured compliance rate,
incident trends, a zone × hour heatmap, a per-camera comparison and a CSV export. All of it can be filtered by date
range and camera.

![Analytics page](screenshots/p4-analytics.png)

## What was built

### Measuring compliance (vision worker)

Incidents alone can't give a compliance rate, because they have no denominator. The worker now counts, for every
frame and every PPE-required zone:

- the **people in the zone**, and
- how many of them have **no violation for an item that zone requires**.

A sighting only counts when it clears the 0.45 confidence floor that alerts use. Counts are added up in 15-minute
buckets and written with `$inc` upserts to a new `compliance` collection: about 100 small documents per zone per day,
kept indefinitely. The 15-minute size means half-hour time zones such as IST still bucket correctly.

### API (`/api/v1/analytics/*`, managers and admins)

All endpoints take `from`, `to` (ISO; default the last 7 days), `tz` (an IANA time zone for day and hour buckets) and an
optional `camera_id`. Ranges are capped at 366 days.

| Endpoint | Returns |
| --- | --- |
| `GET /kpis` | Compliance % (and the previous period's), incidents (and the previous period's), by severity, open now, today, MTTA, MTTR, false-positive rate, and how many demo incidents are in range |
| `GET /trends` | Per day, or per hour for ranges of 2 days or less: incidents by severity plus compliance %. Buckets are local days/hours and DST-safe |
| `GET /heatmap` | Incidents per zone × local hour of day |
| `GET /cameras` | Per camera: incidents, high/critical, open, compliance, MTTA, MTTR, false-positive rate |
| `GET /violation-types` | Per violation: incidents, average risk, false-positive rate |
| `GET /export.csv` | Streamed CSV of incidents in range (audit-logged). Cells starting with `= + - @` are escaped against spreadsheet formula injection |

Incidents now record `acknowledged_at` and `closed_at`. Resolving without acknowledging first counts as acknowledging.

### Definitions (shown in the UI as well)

- **PPE compliance**: compliant person-frames ÷ all person-frames in PPE-required zones.
- **MTTA**: mean time from detection to acknowledgement.
- **MTTR**: mean time from detection to resolution, over resolved incidents (false positives excluded).
- **False-positive rate**: false positives ÷ (resolved + false positives), i.e. among incidents a person reviewed.
- **Comparison period**: the same length of time, ending where the selected range starts.

### Frontend (`/analytics`)

- One filter row: date range (Today, 7, 30 or 90 days) and camera. Both live in the URL. Times are shown in the viewer's
  time zone.
- Six KPI tiles. Changes are written out ("+4.2 pts vs the previous 7 days · better"), never shown as red/green,
  because those colours are reserved for severity.
- **Incidents per day**: stacked bars by severity. The legend pairs each colour with its icon and word, as everywhere
  else.
- **Compliance per day**: a line chart with a crosshair readout, and gaps where nobody was seen.
- **Zone × hour heatmap**: one blue ramp. Zero stays empty, and the ramp flips in dark mode so more incidents always
  means more contrast.
- **Violation types** (horizontal bars) and a **camera comparison** table.
- Every chart has a **Table** toggle. Each bar, cell and point can be reached with the keyboard and has a text label, so
  no value depends on colour or hover. Changing the filters keeps the old chart dimmed until the new data arrives.
  Empty and error states are covered.
- A **"This range includes demo data"** banner appears whenever seeded data is in range.
- The charts are hand-written SVG (no chart library), built to the project's chart rules: thin marks, 2 px gaps,
  rounded data ends, one axis per chart.

### Demo data (`python -m app.scripts.seed_demo_week`)

This script writes a week of plausible incidents and compliance buckets. It adds two disabled demo cameras (Loading bay
and Warehouse aisle) and uses the live Demo camera too.

- **Every document is tagged.** It has `demo: true`, the CSV `demo` column says yes, and each incident's rule trace
  starts with "Demo data".
- **The pattern looks like real work.** There are 06:00-22:00 shifts with mid-morning and mid-afternoon peaks,
  per-zone base compliance, a slight late-shift dip, rarer restricted-zone entries and falls, and realistic response
  times (faster for severe incidents).
- **Options:** `--days`, `--tz` (default Asia/Kolkata), `--seed`. `--clear` removes all of it.

## Results

| Done-when check | Result |
| --- | --- |
| Dashboard after seeding a week of demo incidents | Seeding produced 273 incidents and 1,344 compliance buckets; screenshots above and below |
| Numbers match direct Mongo queries in tests | `tests/test_analytics.py` seeds a fixed-seed week and checks every KPI, every trend bucket (IST days and hours), every heatmap cell, every camera row and violation count, and the CSV row count, against computations over the same documents |

Backend: 124 tests, 92% coverage (`analytics_service.py` 97%). Frontend: 62 tests. Lint, typecheck and build are clean.

## Decisions and assumptions

- **Analytics is for managers and admins.** This matches the navigation from Phase 1. Officers keep the dashboard and
  alerts. The API returns 403 for officers.
- **Compliance is per person-frame, not per person.** One person seen in 50 frames counts 50 times. That is a standard
  exposure-weighted measure, and it needs no re-identification. The paper should state this.
- **Means, not medians, for MTTA/MTTR.** Means match the usual industry definition. Medians are an easy follow-up if the
  long tail matters.
- **No chart library.** A chart library would add a sizeable dependency and make it harder to meet the accessibility rules
  (table views, keyboard focus on marks, severity icons in legends). Four small SVG components cover what's needed.
- **Demo cameras are disabled.** The worker never tries to run them, and they are clearly named "(demo data)".

## How to run

```bash
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.seed_demo_week          # or --clear to remove
```

Sign in as the admin or manager and open **Analytics**.

## How to test

```bash
cd backend && pytest -q tests/test_analytics.py      # needs Mongo on localhost:27017
cd frontend && npm test -- analytics
```

## Demo script (about 3 minutes)

1. Run `seed_demo_week` and open **Analytics**. Point out the demo-data banner. The numbers are generated, and the app
   says so.
2. Read the KPI row: compliance and its change, MTTA and MTTR, and the false-positive rate (the officers' feedback from
   Phase 3).
3. Hover a bar in **Incidents per day**, then switch it to **Table**.
4. In the heatmap, find the hot zone and hour (the Dock apron mid-morning) and explain how that targets supervision.
5. Pick a camera. Every chart and tile follows the filter, and the URL keeps it.
6. Click **Export CSV** and open it in a spreadsheet.

![Today, hourly](screenshots/p4-today.png)
![Dark mode](screenshots/p4-analytics-dark.png)
