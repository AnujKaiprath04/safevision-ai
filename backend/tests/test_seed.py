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
