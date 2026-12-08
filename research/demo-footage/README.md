# Real demo footage

The default demo camera plays a slideshow of dataset photos. For a demo with real moving site video:

```bash
python ml/footage/demo_footage.py fetch                 # downloads 4 clips (60 s each, 720p max) into backend/demo/footage/
docker compose exec api python -m app.scripts.seed --site-footage   # one looping camera per clip, "Site clip 1..4"
```

(With Docker, run the fetch on the host first; `backend/demo/footage/` is inside the API image's build context,
or copy the clips into the `storage` volume under `videos/footage/`.)

The clips are real construction-site video from Wikimedia Commons by **Acabashi** (Moira Close, Broadwater Farm,
Haringey, 2025), licensed **CC BY-SA 4.0**. `fetch` writes `CREDITS.md` next to them; keep that credit wherever the
clips or a recording of them appear (demo video, slides, paper). The segments were chosen automatically by
detector score (`manifest.json`), not checked by eye, so watch them once before a live demo.

These clips are for the demo only. They are not labelled, so they are not evaluation data; real-footage results
still need your own labelled recordings (`docs/real-footage-test.md`).

How they were found: `.github/workflows/demo-footage.yml` searched Commons for openly licensed construction and
forklift videos (118 found), downloaded 25, and scored each second with the PPE detector. These four had people
in 88–98 % of sampled seconds and detected PPE in nearly all of them.
