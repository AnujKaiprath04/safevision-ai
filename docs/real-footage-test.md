# Real-footage test of the alert rule

The rule ablation in `research/metrics/rule-ablation/` runs on **simulated** clips (still photos with camera noise). Reviewers will ask whether the rule behaves the same on real video. This test answers that with footage you record yourself and label by watching it.

It measures, for every rule setting from single-frame to 8-of-10: alert precision, event recall, false alerts per hour and time to alert, with 95% intervals.

## 1. Get consent

You are filming people. Before you record:

- Ask everyone who will appear, and tell them what the clips are for (a college project, analysed on your own machine).
- Film only where you are allowed to, such as a college workshop, a lab or a site where your guide has permission.
- Don't publish the clips. Only the numbers go in the paper and the repo.

## 2. Record

| What | Why |
| --- | --- |
| A phone on a tripod or shelf, 2 to 4 m up if you can, looking down at an angle | CCTV-like view; the model was trained on that kind of view |
| 1080p or 720p, landscape, any frame rate | The script samples 5 frames/s like the live worker |
| 10 to 20 clips of 1 to 3 minutes, 20 to 40 minutes in all | Enough events for intervals that mean something |
| About a third of the clips with **no** violation (everyone in helmet and vest) | Measures false alarms on compliant workers, the number managers care about most |
| The rest with **staged** violations: helmet off, helmet carried in the hand, vest off, vest under a jacket | Each one is an event to catch |
| Variety: 1 to 4 people, walking and standing, near and far, some partial views, one clip in poor light | Shows where the rule breaks, not only where it works |

Staged violations are fine. Say in the paper that they were staged.

Hold each violation for at least 5 seconds. The default rule needs 6 sightings in 10 frames, which is 1.2 s at 5 frames/s, plus tracking time.

## 3. Label

Copy every clip into one folder, for example `data/site-footage/`, which git ignores. Create `labels.csv` in the same folder, with one row per violation event. An event is a stretch of time in which one person visibly breaks one rule.

```csv
video,start_s,end_s,violation,note
gate-01.mp4,12.0,31.5,no_helmet,grey hoodie carries helmet in hand
gate-01.mp4,40.0,58.0,no_vest,
gate-02.mp4,,,,
```

- Play the clip in VLC and read the start and end times off the timeline (seconds, decimals allowed).
- `violation` is `no_helmet` or `no_vest`. These are the two the current model detects reliably.
- **Start** is when the violation is first clearly visible on screen. **End** is when it stops or the person leaves the frame.
- If two people break the rule at the same time, use two rows.
- Every clip needs at least one row. A clip with no violation gets `name,,,,` (like `gate-02.mp4` above), so it is never skipped by accident.
- Ideally a second person labels three or four clips separately. Then compare the two sets of event counts and times, and report how well they agree.

## 4. Run

```bash
cd ml/eval
python real_footage.py --videos ../../data/site-footage --labels ../../data/site-footage/labels.csv
# after changing labels only (skips detection):
python real_footage.py --videos ... --labels ... --reuse-cache
python collect.py   # adds the table to research/RESULTS.md
```

It runs on CPU in about a third of real time: 30 minutes of footage takes about 10 minutes. It writes `research/metrics/real-footage/{RESULTS.md,results.json}`, with per-video detail in the JSON.

## 5. How it is scored

- An alert is **correct** if it fires inside a labelled event of the same violation that has not been caught yet. The window runs from start to end plus a 2 s grace period (`--grace`).
- A later alert inside an event that was already caught is a **duplicate**.
- Every other alert is a **false alert**, including every alert in a clip with no violation.
- **Event recall** is the share of events with a correct alert. **Time to alert** is the alert time minus the event start.
- The 95% intervals resample whole videos, because alerts in one clip are not independent.

## What to write in the paper

Report the default-rule row alongside the single-frame rows, the total minutes, the number of events, and how many clips had no violation. If precision on real footage is much lower than on the simulated clips, say so and explain why. The usual reasons are viewpoints and lighting the training data did not cover.
