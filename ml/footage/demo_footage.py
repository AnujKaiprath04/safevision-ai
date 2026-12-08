"""Openly licensed, real moving site footage for the demo (instead of the photo slideshow).

Two jobs:

    # 1. Find candidates on Wikimedia Commons, download them, and score each 60 s window with the PPE detector.
    #    Runs in GitHub Actions (.github/workflows/demo-footage.yml); prints a ranked table.
    python ml/footage/demo_footage.py search --out footage-work

    # 2. Fetch the clips chosen in research/demo-footage/manifest.json, cut the chosen segment and
    #    save it as 720p mp4 under backend/demo/footage/ (or --dest). Anyone can run this.
    python ml/footage/demo_footage.py fetch

Only files whose Commons licence is CC0, public domain, CC BY or CC BY-SA are accepted, and every clip keeps its
author, licence and source page in the manifest so the attribution can be shown (README, demo credits, paper).
Commons asks automated clients to send a descriptive User-Agent; this one names the tool, not a person.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "research/demo-footage/manifest.json"
API = "https://commons.wikimedia.org/w/api.php"
UA = "SafeVisionDemoFootage/1.0 (open-source research prototype; python-urllib)"

QUERIES = [
    "construction workers hard hats",
    "construction site workers",
    "construction worker safety vest",
    "building site workers",
    "scaffolding workers",
    "forklift warehouse",
    "forklift operating",
    "road works workers",
    "construction site timelapse",
    "bricklayer",
    "concrete pouring workers",
    "steel workers construction",
]
OK_LICENCES = re.compile(r"^(cc0|public domain|pd|cc by(-sa)? ?\d?(\.\d)?)", re.I)
TARGET = {"helmet", "vest", "no_helmet", "no_vest", "forklift"}


def _get(url: str, dest: Path | None = None, timeout: int = 120, tries: int = 6) -> bytes | None:
    """GET with Commons' etiquette: one request at a time, and back off on 429/503 (Retry-After if given)."""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if dest is None:
                    return r.read()
                with open(dest, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                return None
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == tries - 1:
                raise
            wait = float(e.headers.get("Retry-After") or 0) or 5 * 2**attempt
            print(f"  {e.code}, waiting {wait:.0f} s", file=sys.stderr, flush=True)
            time.sleep(min(wait, 60))
    return None


def _strip(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def search(limit_per_query: int = 50) -> list[dict]:
    """Commons video files matching QUERIES with an accepted licence, deduplicated by title."""
    seen: dict[str, dict] = {}
    for q in QUERIES:
        params = {
            "action": "query",
            "format": "json",
            "maxlag": "5",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{q} filetype:video",
            "gsrlimit": str(limit_per_query),
            "prop": "imageinfo",
            "iiprop": "url|size|mediatype|extmetadata",
            "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl|ImageDescription",
        }
        data = json.loads(_get(f"{API}?{urllib.parse.urlencode(params)}") or b"{}")
        time.sleep(1)
        for page in data.get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            licence = meta.get("LicenseShortName", {}).get("value", "")
            if not OK_LICENCES.match(licence.strip()) or page["title"] in seen:
                continue
            seen[page["title"]] = {
                "title": page["title"],
                "query": q,
                "url": info.get("url"),
                "page": info.get("descriptionurl"),
                "bytes": info.get("size", 0),
                "licence": licence,
                "licence_url": meta.get("LicenseUrl", {}).get("value", ""),
                "author": _strip(meta.get("Artist", {}).get("value", "")),
                "description": _strip(meta.get("ImageDescription", {}).get("value", ""))[:200],
            }
    return list(seen.values())


def clean(url: str) -> str:
    """Commons adds utm_* tracking parameters to file URLs; drop them."""
    return url.split("?", 1)[0]


def transcode_url(url: str, height: int) -> str:
    """Commons' own downscaled WebM of a video file."""
    head, name = clean(url).rsplit("/", 1)
    head = head.replace("/wikipedia/commons/", "/wikipedia/commons/transcoded/", 1)
    return f"{head}/{name}/{name}.{height}p.vp9.webm"


def download(c: dict, work: Path) -> Path | None:
    safe = re.sub(r"[^\w.-]+", "_", c["title"].removeprefix("File:"))[:120]
    dest = work / safe
    # The 480p rendition is small, quick to score and enough for a 720p-max demo; the original is the fallback.
    urls = [transcode_url(c["url"], 480), transcode_url(c["url"], 720)]
    if c["bytes"] < 150e6:
        urls.append(clean(c["url"]))
    for u in urls:
        try:
            _get(u, dest, timeout=300)
            return dest
        except Exception as e:  # noqa: BLE001 - try the next rendition
            print(f"  {u}: {e}", file=sys.stderr)
        finally:
            time.sleep(3)  # upload.wikimedia.org rate-limits bursts from cloud runners
    return None


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def score(path: Path, model, max_s: float = 240, window_s: int = 60) -> dict:
    """Detections at 1 frame/s over the first 4 min; the best 60 s window by people wearing or missing PPE."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    per_s: list[dict] = []
    t = 0
    while t < max_s:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        res = model.predict(frame, imgsz=640, conf=0.35, verbose=False)[0]
        names = [model.names[int(c)] for c in res.boxes.cls.tolist()]
        boxes = res.boxes.xyxy.tolist()
        heights = [(b[3] - b[1]) / frame.shape[0] for b, n in zip(boxes, names, strict=True) if n == "Person"]
        per_s.append(
            {
                "people": names.count("Person"),
                "ppe": sum(n in TARGET for n in names),
                "violations": sum(n.startswith("no_") for n in names),
                "forklift": names.count("forklift"),
                "big_person": any(x >= 0.12 for x in heights),
            }
        )
        t += 1
    cap.release()
    best = {"start": 0, "score": 0.0}
    for s in range(0, max(1, len(per_s) - window_s + 1), 5):
        win = per_s[s : s + window_s]
        frames_with_people = sum(1 for x in win if x["people"] and x["big_person"])
        sc = frames_with_people + 0.5 * sum(min(x["ppe"], 4) for x in win) / 4 + 2 * sum(bool(x["violations"]) for x in win)
        sc += 2 * sum(bool(x["forklift"]) for x in win)
        if sc > best["score"]:
            best = {"start": s, "score": round(sc / max(1, len(win)), 3)}
    n = max(1, len(per_s))
    return {
        "seconds_scored": len(per_s),
        "size": f"{int(w)}x{int(h)}",
        "frames_with_people": round(sum(1 for x in per_s if x["people"]) / n, 2),
        "frames_with_ppe": round(sum(1 for x in per_s if x["ppe"]) / n, 2),
        "frames_with_violation": round(sum(1 for x in per_s if x["violations"]) / n, 2),
        "frames_with_forklift": round(sum(1 for x in per_s if x["forklift"]) / n, 2),
        "best_window": best,
    }


def cmd_search(args: argparse.Namespace) -> None:
    from ultralytics import YOLO

    work = Path(args.out)
    work.mkdir(parents=True, exist_ok=True)
    cands = search()
    print(f"{len(cands)} openly licensed video files found")

    # Construction / forklift words in the title first; drop obvious off-topic matches.
    def relevance(c: dict) -> int:
        t = c["title"].lower()
        return -sum(w in t for w in ("construction", "baustelle", "site", "forklift", "warehouse", "scaffold", "worker", "bouw"))

    cands = sorted((c for c in cands if c["bytes"] < 2e9 and relevance(c) < 0), key=relevance)[: args.max_files]
    model = YOLO(args.weights)
    rows = []
    for c in cands:
        print(f"- {c['title']} ({c['licence']}, {c['bytes'] / 1e6:.0f} MB)", flush=True)
        path = download(c, work)
        if path is None:
            continue
        d = duration(path)
        if d < 20:
            path.unlink(missing_ok=True)
            continue
        c.update({"duration_s": round(d, 1), "file": path.name, **score(path, model)})
        rows.append(c)
        if c["best_window"]["score"] < args.keep_score:
            path.unlink(missing_ok=True)  # keep the runner's disk small
    rows.sort(key=lambda r: r["best_window"]["score"], reverse=True)
    (work / "candidates.json").write_text(json.dumps(rows, indent=1))
    print("\nRANKED (score = per-second mix of visible people, PPE, violations and forklifts in the best 60 s window)")
    for r in rows:
        print(
            json.dumps(
                {
                    k: r[k]
                    for k in (
                        "title",
                        "licence",
                        "author",
                        "duration_s",
                        "size",
                        "best_window",
                        "frames_with_people",
                        "frames_with_ppe",
                        "frames_with_violation",
                        "frames_with_forklift",
                        "page",
                        "url",
                    )
                }
            )
        )


def cut(src: Path, dest: Path, start: float, length: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-ss",
            str(start),
            "-i",
            str(src),
            "-t",
            str(length),
            "-an",
            "-vf",
            "scale=-2:'min(720,ih)',fps=25",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
    )


def cmd_fetch(args: argparse.Namespace) -> None:
    manifest = json.loads(Path(args.manifest).read_text())
    dest = Path(args.dest)
    tmp = dest / ".download"
    tmp.mkdir(parents=True, exist_ok=True)
    for clip in manifest["clips"]:
        out = dest / clip["name"]
        if out.exists() and not args.force:
            print(f"have {out}")
            continue
        print(f"fetching {clip['title']} ({clip['licence']}, {clip['author']})", flush=True)
        src = download({"title": clip["title"], "url": clip["url"], "bytes": clip.get("bytes", 1e9)}, tmp)
        if src is None:
            sys.exit(f"could not download {clip['url']}")
        cut(src, out, clip["start_s"], clip["length_s"])
        src.unlink(missing_ok=True)
        print(f"wrote {out}")
    credits = ["# Demo footage credits", ""] + [
        f"- `{c['name']}`: [{c['title'].removeprefix('File:')}]({c['page']}) by {c['author']}, "
        f"{c['licence']} ({c['licence_url']}). Cut to {c['length_s']} s from {c['start_s']} s, scaled to 720p, sound removed."
        for c in manifest["clips"]
    ]
    (dest / "CREDITS.md").write_text("\n".join(credits) + "\n")
    print(f"credits in {dest / 'CREDITS.md'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="find and score candidates on Wikimedia Commons")
    s.add_argument("--out", default="footage-work")
    s.add_argument("--weights", default=str(ROOT / "ml/weights/ppe-yolov8n.pt"))
    s.add_argument("--max-files", type=int, default=60)
    s.add_argument("--keep-score", type=float, default=0.8, help="keep downloads scoring at least this")
    f = sub.add_parser("fetch", help="download and cut the clips in the manifest")
    f.add_argument("--manifest", default=str(MANIFEST))
    f.add_argument("--dest", default=str(ROOT / "backend/demo/footage"))
    f.add_argument("--force", action="store_true")
    args = ap.parse_args()
    {"search": cmd_search, "fetch": cmd_fetch}[args.cmd](args)


if __name__ == "__main__":
    main()
