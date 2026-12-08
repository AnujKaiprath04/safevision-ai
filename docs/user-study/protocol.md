# Session protocol (about 30 minutes per participant)

## Before the session
- Run the stack with demo data: `docker compose up -d`, then
  `docker compose exec api python -m app.scripts.seed --demo-cameras 4` and
  `docker compose exec api python -m app.scripts.seed_demo_week`.
- Sign in once as each demo role to check it works. Participants use the **supervisor** account for tasks 1–3
  and the **manager** account for tasks 4–5.
- Same laptop, browser and screen size for everyone. Close other tabs. Turn notifications off.
- Have a stopwatch (or phone), the task sheet, the SUS form and a pen.

## 1. Welcome and consent (3 min)
Read aloud: "We are testing the software, not you. There are no wrong answers. Please think aloud: say what you
are looking for and what you expect to happen. You can stop at any time." Get the consent form signed.

## 2. Two-minute orientation
Show the landing page and the Live page once. Do not demonstrate any of the tasks.

## 3. Tasks (about 15 min)
Read each task aloud, hand over the mouse, start the timer. Stop the timer when the participant says "done" or
after the time limit. Do not help unless they are stuck for more than 60 s; if you help, record it as
"assisted". Record for every task: success (1 = done unassisted, 0.5 = assisted, 0 = failed/timed out), time in
seconds, and any notable comment.

| # | Task (read aloud) | Success means | Limit |
| --- | --- | --- | --- |
| T1 | "An alert just came in for a worker without a helmet. Find it and tell me which camera and zone it was in." | Opens the incident and names camera + zone | 2 min |
| T2 | "Look at why the system flagged it. Do you agree with it? Mark it as a false alarm if you don't, or acknowledge it if you do." | Opens the evidence/heatmap and changes the status | 2 min |
| T3 | "Show all four cameras at once, as large as possible." | Camera grid in full screen | 1 min |
| T4 | "Which zone had the worst PPE compliance this week, and on which day was it lowest?" | Correct zone and day from Analytics | 3 min |
| T5 | "Ask the assistant what the site procedure says about working near a forklift, and open the source it used." | Gets an answer and opens the cited passage | 3 min |

## 4. Questionnaire (5 min)
Hand over the SUS form **immediately** after the last task, before any discussion. The participant fills it in
alone.

## 5. Debrief (3 min)
Ask the three open questions on the form aloud if they left them blank. Thank them.

## After each session
Enter the paper form into `results.csv` (one row; columns as in `results-template.csv`). SUS answers are 1–5,
task success 0 / 0.5 / 1, times in seconds (blank if not attempted). File the consent form separately.

## Things that bias results (say in the paper which applied)
- Participants who know you or the project rate it higher; recruit outside your friend group where possible.
- Students are not safety officers. Report the two groups separately if you have both.
- Same task order for everyone makes later tasks easier. With 10 or more people, alternate T4/T5 order.
