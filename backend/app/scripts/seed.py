"""Seed DEMO data so the app is never empty.

    python -m app.scripts.seed
    python -m app.scripts.seed --demo-cameras 4   # up to 4 demo cameras, to see the camera grid full

* One user per role (if missing). The password comes from SEED_ADMIN_PASSWORD.
  Change or deactivate these accounts before any real deployment.
* A "Demo camera" that loops a sample video (Construction-PPE dataset images,
  CC BY 4.0, see demo/DATASET-LICENSE.md) with one PPE-required zone.
  It is flagged is_demo=True and labelled "Demo" in the UI.
* --demo-cameras N (1-4, default 1) adds "Demo camera 2..N" on the same clip. Each file
  camera starts at its own point in the clip, so the tiles differ. Every extra camera costs
  CPU in the vision worker, so the extras run at 3 frames per second.
"""

import argparse
import asyncio
import shutil
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.database import close_client, ensure_indexes, get_db
from app.models.camera import CameraCreate, SourceType
from app.models.user import Role, UserCreate
from app.models.zone import PPEItem, ZoneCreate, ZoneType
from app.services import camera_service, storage, user_service, zone_service

DEMO_VIDEO = Path(__file__).resolve().parents[2] / "demo" / "demo-site.mp4"
DEMO_KEY = "videos/demo-site.mp4"
# Real site clips fetched by `python ml/footage/demo_footage.py fetch` (openly licensed, not in git).
FOOTAGE_DIR = Path(__file__).resolve().parents[2] / "demo" / "footage"

DEMO_USERS = [
    ("Asha Admin", "admin@safevision.example.com", Role.ADMIN),
    ("Manoj Manager", "manager@safevision.example.com", Role.MANAGER),
    ("Owen Officer", "officer@safevision.example.com", Role.OFFICER),
]


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Seed demo users and demo cameras.")
    ap.add_argument("--demo-cameras", type=int, default=1, choices=range(1, 5), metavar="N", help="demo cameras, 1-4")
    ap.add_argument(
        "--site-footage",
        action="store_true",
        help="also add one camera per real site clip in backend/demo/footage (fetch them first)",
    )
    args = ap.parse_args([] if argv is None else argv)
    s = get_settings()
    if not s.seed_admin_password:
        print("Set SEED_ADMIN_PASSWORD in .env first (8+ chars, a letter and a number).")
        return 1
    db = get_db()
    await ensure_indexes(db)
    for name, email, role in DEMO_USERS:
        if role == Role.ADMIN:
            email = s.seed_admin_email
        if await user_service.get_by_email(db, email):
            print(f"exists   {email} ({role})")
            continue
        await user_service.create_user(db, UserCreate(name=name, email=email, role=role, password=s.seed_admin_password))
        print(f"created  {email} ({role})")
    await seed_demo_camera(db)
    await seed_extra_demo_cameras(db, args.demo_cameras)
    if args.site_footage:
        await seed_footage_cameras(db, FOOTAGE_DIR)
    await close_client()
    return 0


async def seed_demo_camera(db) -> None:  # type: ignore[no-untyped-def]
    if await db.cameras.find_one({"is_demo": True, "demo_data": {"$ne": True}}):
        print("exists   demo camera")
        return
    if not DEMO_VIDEO.is_file():
        print(f"skipped  demo camera (missing {DEMO_VIDEO})")
        return
    dest = storage.path_for(DEMO_KEY)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEMO_VIDEO, dest)
    cam = await camera_service.create_camera(
        db,
        CameraCreate(
            name="Demo camera",
            location="Sample construction site (demo video)",
            source_type=SourceType.FILE,
            source_uri=DEMO_KEY,
            fps_target=5,
        ),
        created_by=None,
        is_demo=True,
    )
    await _add_work_area(db, cam["_id"])
    print("created  demo camera with zone 'Work area'")


async def _add_work_area(db, camera_id) -> None:  # type: ignore[no-untyped-def]
    await zone_service.create_zone(
        db,
        camera_id,
        ZoneCreate(
            name="Work area",
            polygon=[(0.05, 0.1), (0.95, 0.1), (0.95, 0.95), (0.05, 0.95)],
            zone_type=ZoneType.PPE_REQUIRED,
            criticality=3,
            required_ppe=[PPEItem.HELMET, PPEItem.VEST],
        ),
    )


async def seed_extra_demo_cameras(db, total: int) -> None:  # type: ignore[no-untyped-def]
    """Make sure there are `total` demo video cameras (the first is the one above)."""
    if total <= 1 or not storage.path_for(DEMO_KEY).is_file():
        return
    existing = {c["name"] async for c in db.cameras.find({"is_demo": True, "demo_data": {"$ne": True}}, {"name": 1})}
    for n in range(2, total + 1):
        name = f"Demo camera {n}"
        if name in existing:
            print(f"exists   {name}")
            continue
        cam = await camera_service.create_camera(
            db,
            CameraCreate(
                name=name,
                location="Sample construction site (demo video, another view)",
                source_type=SourceType.FILE,
                source_uri=DEMO_KEY,
                fps_target=3,
            ),
            created_by=None,
            is_demo=True,
        )
        await _add_work_area(db, cam["_id"])
        print(f"created  {name} with zone 'Work area'")


def _site_clips(folder: Path) -> list[Path]:
    return sorted(folder.glob("site-*.mp4")) if folder.is_dir() else []


async def seed_footage_cameras(db, folder: Path) -> int:  # type: ignore[no-untyped-def]
    """One looping camera per site-*.mp4 clip in `folder`. Returns how many were created."""
    clips = _site_clips(folder)
    if not clips:
        print(f"skipped  site footage (no site-*.mp4 in {folder}; run ml/footage/demo_footage.py fetch)")
        return 0
    created = 0
    for clip in clips:
        name = f"Site clip {clip.stem.removeprefix('site-')}"
        if await db.cameras.find_one({"name": name, "is_demo": True}):
            print(f"exists   {name}")
            continue
        key = f"videos/footage/{clip.name}"
        dest = storage.path_for(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(clip, dest)
        cam = await camera_service.create_camera(
            db,
            CameraCreate(
                name=name,
                location="Real construction site (Wikimedia Commons, CC BY-SA; see footage/CREDITS.md)",
                source_type=SourceType.FILE,
                source_uri=key,
                fps_target=3,
            ),
            created_by=None,
            is_demo=True,
        )
        await _add_work_area(db, cam["_id"])
        created += 1
        print(f"created  {name} with zone 'Work area'")
    return created


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
