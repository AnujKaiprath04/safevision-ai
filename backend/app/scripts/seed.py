"""Seed DEMO data so the app is never empty.

    python -m app.scripts.seed

* One user per role (if missing). The password comes from SEED_ADMIN_PASSWORD.
  Change or deactivate these accounts before any real deployment.
* A "Demo camera" that loops a sample video (Construction-PPE dataset images,
  CC BY 4.0, see demo/DATASET-LICENSE.md) with one PPE-required zone.
  It is flagged is_demo=True and labelled "Demo" in the UI.
"""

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

DEMO_USERS = [
    ("Asha Admin", "admin@safevision.example.com", Role.ADMIN),
    ("Manoj Manager", "manager@safevision.example.com", Role.MANAGER),
    ("Owen Officer", "officer@safevision.example.com", Role.OFFICER),
]


async def main() -> int:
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
    await zone_service.create_zone(
        db,
        cam["_id"],
        ZoneCreate(
            name="Work area",
            polygon=[(0.05, 0.1), (0.95, 0.1), (0.95, 0.95), (0.05, 0.95)],
            zone_type=ZoneType.PPE_REQUIRED,
            criticality=3,
            required_ppe=[PPEItem.HELMET, PPEItem.VEST],
        ),
    )
    print("created  demo camera with zone 'Work area'")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
