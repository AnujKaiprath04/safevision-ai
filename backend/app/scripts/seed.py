"""Seed demo users so the app is never empty.

    python -m app.scripts.seed

Creates one user per role if they do not exist yet. These are DEMO accounts:
change or deactivate them before any real deployment. The admin password comes
from SEED_ADMIN_PASSWORD; the other two use the same password for convenience.
"""

import asyncio
import sys

from app.core.config import get_settings
from app.core.database import close_client, ensure_indexes, get_db
from app.models.user import Role, UserCreate
from app.services import user_service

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
    await close_client()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
