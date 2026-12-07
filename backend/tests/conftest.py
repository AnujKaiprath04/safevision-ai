"""Test fixtures.

Tests run against a real MongoDB (a throwaway database per test session; in CI
it is a service container) and an in-memory fakeredis, so auth flows are
exercised end to end without mocks of our own code.
"""

import os
import uuid

os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 40)
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("BCRYPT_ROUNDS", "4")  # fast hashing in tests
os.environ["CELERY_EAGER"] = "true"  # background jobs run inline (in a thread)
os.environ["GROQ_API_KEY"] = ""  # never call the real LLM from tests
os.environ["MONGO_DB"] = f"safevision_test_{uuid.uuid4().hex[:8]}"
os.environ["STORAGE_DIR"] = f"/tmp/safevision-test-storage-{uuid.uuid4().hex[:8]}"

import fakeredis  # noqa: E402
import pytest  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core import redis as redis_module  # noqa: E402
from app.core.database import get_client, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.user import Role, UserCreate  # noqa: E402
from app.services import user_service  # noqa: E402

PASSWORD = "Passw0rd!"


def fresh_redis() -> None:
    """Text and bytes clients that share one fake server (like one real Redis)."""
    server = fakeredis.FakeServer()
    redis_module.set_redis(
        fakeredis.FakeAsyncRedis(server=server, decode_responses=True),
        fakeredis.FakeAsyncRedis(server=server, decode_responses=False),
    )


@pytest.fixture(scope="session")
async def app():
    fresh_redis()
    application = create_app()
    async with LifespanManager(application):
        yield application
    # The lifespan closed the client; open a fresh one to drop the test database.
    await get_client().drop_database(os.environ["MONGO_DB"])


@pytest.fixture(autouse=True)
async def clean_state(app):
    """Each test starts with empty collections and an empty Redis."""
    db = get_db()
    await db.users.delete_many({})
    for name in (
        "audit_logs",
        "cameras",
        "zones",
        "detections",
        "incidents",
        "feedback",
        "compliance",
        "documents",
        "copilot_sessions",
        "reports",
        "settings",
        "video_jobs",
        "video_findings",
        "handovers",
    ):
        await db[name].delete_many({})
    fresh_redis()
    yield


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def make_user(role: Role = Role.OFFICER, email: str | None = None, password: str = PASSWORD) -> dict:
    email = email or f"{role.value}-{uuid.uuid4().hex[:6]}@example.com"
    return await user_service.create_user(
        get_db(), UserCreate(name=f"Test {role.value}", email=email, role=role, password=password)
    )


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> str:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


async def auth_headers(client: AsyncClient, role: Role) -> tuple[dict, dict]:
    user = await make_user(role)
    token = await login(client, user["email"])
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def admin(client):
    user = await make_user(Role.ADMIN)
    token = await login(client, user["email"])
    return user, {"Authorization": f"Bearer {token}"}
