from app.core.config import get_settings
from app.core.database import get_db
from app.scripts import seed


async def test_seed_creates_one_user_per_role_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(get_settings(), "seed_admin_password", "Demo12345")
    assert await seed.main() == 0
    assert await seed.main() == 0  # second run only reports "exists"
    roles = sorted(u["role"] for u in await get_db().users.find().to_list())
    assert roles == ["admin", "manager", "officer"]


async def test_seed_requires_password(monkeypatch):
    monkeypatch.setattr(get_settings(), "seed_admin_password", None)
    assert await seed.main() == 1


async def test_seed_extra_demo_cameras(monkeypatch):
    monkeypatch.setattr(get_settings(), "seed_admin_password", "Demo12345")
    assert await seed.main(["--demo-cameras", "3"]) == 0
    assert await seed.main(["--demo-cameras", "3"]) == 0  # idempotent
    cams = await get_db().cameras.find({"is_demo": True}).to_list()
    assert sorted(c["name"] for c in cams) == ["Demo camera", "Demo camera 2", "Demo camera 3"]
    for c in cams:
        assert await get_db().zones.count_documents({"camera_id": c["_id"]}) == 1
