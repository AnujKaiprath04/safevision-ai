# Demo video script (about 6 minutes)

**Before recording:**

- Run the stack and seed it (`seed`, `seed_demo_week`, `seed_demo_knowledge`).
- Enable the demo camera.
- Sign in once as each role so the onboarding tour doesn't appear mid-take.
- Record at 1920×1080, with the browser zoomed to 110 %.
- For section 9, keep `research/metrics/` open in a second window.

Each section shows the time, what to do on screen, and what to say.

## 1. 0:00–0:30 · The problem (landing page, `/`)

**On screen:** scroll through the hero and the "Measured results" strip.

**Say:** "Sites watch CCTV for safety, but people can't watch every screen all shift. SafeVision AI watches for missing PPE in the zones that need it. It explains every alert, ranks alerts by risk, and lets you ask questions about them in plain English. Every number on this page is measured: 0.77 mAP50, an 87-millisecond median alert time, and heatmaps that focus 1.76 times more on the flagged person than chance."

## 2. 0:30–1:15 · Cameras and zones (admin)

**On screen:**

1. Cameras & zones → the demo camera → Zones.
2. Draw a polygon and set it to "PPE required: helmet, vest".
3. Save.

**Say:** "An admin draws the zones where PPE is required. A person counts as inside a zone when their feet are inside it, which is how a safety officer thinks about it too."

## 3. 1:15–2:15 · A live alert (officer)

**On screen:**

1. Live monitoring: the grid with boxes and FPS.
2. Wait for a toast (the demo video has about 25 incidents per loop).
3. Click **View**.

**Say:** "Detections become an alert only if the violation persists. By default it must be seen in 6 of the last 10 frames, which removes most flicker. The ablation in section 9 measures exactly how much."

**On the incident page:**

1. Point at the snapshot, the heatmap tab, the rule trace and the risk breakdown.
2. Click **Acknowledge**, then **Resolve** with a note.

**Say:** "Each alert says why it fired. The heatmap shows where the model looked. The rule trace lists each check it passed. The risk score shows its five weighted factors, so the riskiest alert comes first."

## 4. 2:15–3:00 · Analytics (manager)

**On screen:**

1. Analytics → Last 7 days.
2. Hover the trend chart, then the zone × hour heatmap.
3. Open the table view.
4. Export CSV.

**Say:** "Compliance is measured as person-frames inside PPE zones. The demo week is generated and is labelled as demo data everywhere."

## 5. 3:00–3:50 · Safety Copilot

**On screen:**

1. Click "Which zone had the most helmet violations last week and what does the SOP say?".
2. Click a count citation, which opens the filtered alerts.
3. Go back and click the SOP citation, which opens the PDF at clause 3.5.

**Say:** "The answer is grounded. Counts come from a database tool, not from the language model, and every citation opens its source. Retrieval mixes keyword search and vector search, then reranks the results. The retrieval evaluation compares all four modes."

## 6. 3:50–4:20 · Reports

**On screen:** Reports → Weekly → Generate, then open the PDF.

**Say:** "The written summary is checked number by number against the database before the PDF is made. The row shows that zero mismatches were found."

## 7. 4:20–5:00 · Video analysis

**On screen:**

1. Video analysis → upload a clip → watch the progress bar.
2. Open the results: hover the timeline, then click a finding so the video jumps there.

**Say:** "The same pipeline works on recorded footage, for incident reviews or for checking a site before cameras go live."

## 8. 5:00–5:30 · Settings and audit (admin)

**On screen:**

1. Settings: change the cooldown, then show the model table with its metrics.
2. Audit log: open the "Changed settings" entry to show from → to.

**Say:** "Admins tune detection without a redeploy, and every change is audited."

## 9. 5:30–6:00 · Results

**On screen:** show `research/RESULTS.md`, scrolling through the detector, rule ablation, XAI and retrieval tables.

**Say:** "Each claim in the report has a script and a results file that anyone can re-run."
