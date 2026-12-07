"""Authentication flows: login, refresh rotation, logout, password reset.

Redis keys used here:
  refresh:{jti}      -> user_id        (TTL = refresh lifetime; deleting it revokes the token)
  user_refresh:{uid} -> set of jtis     (lets us revoke every session after a password reset)
  pwreset:{sha256}   -> user_id        (TTL = 30 min; single use)
"""

import secrets
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.errors import AuthError
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_reset_token,
    new_reset_token,
    verify_password,
)
from app.services import user_service

log = get_logger(__name__)


@cache
def _dummy_hash() -> str:
    """A real bcrypt hash, checked when the email is unknown so that a login for an
    unknown email takes as long as one for a known email (no user enumeration by timing)."""
    return hash_password(secrets.token_urlsafe(16))


class IssuedTokens:
    def __init__(self, access: str, access_exp: datetime, refresh: str, refresh_exp: datetime) -> None:
        self.access_token = access
        self.access_expires_at = access_exp
        self.refresh_token = refresh
        self.refresh_expires_at = refresh_exp


async def _issue(user: dict[str, Any]) -> IssuedTokens:
    uid = str(user["_id"])
    access, access_exp = create_access_token(uid, user["role"])
    refresh, jti, refresh_exp = create_refresh_token(uid)
    ttl = int((refresh_exp - datetime.now(UTC)).total_seconds())
    redis = get_redis()
    await redis.set(f"refresh:{jti}", uid, ex=ttl)
    await redis.sadd(f"user_refresh:{uid}", jti)
    await redis.expire(f"user_refresh:{uid}", ttl)
    return IssuedTokens(access, access_exp, refresh, refresh_exp)


async def login(db: AsyncDatabase, email: str, password: str) -> tuple[dict[str, Any], IssuedTokens]:
    user = await user_service.get_by_email(db, email)
    if user is None:
        verify_password(password, _dummy_hash())
        raise AuthError("Incorrect email or password", code="invalid_credentials")
    if not verify_password(password, user["password_hash"]):
        raise AuthError("Incorrect email or password", code="invalid_credentials")
    if not user.get("is_active", True):
        raise AuthError("This account has been deactivated. Contact your admin.", code="account_disabled")
    await user_service.touch_login(db, user["_id"])
    user["last_login_at"] = datetime.now(UTC)
    return user, await _issue(user)


async def refresh(db: AsyncDatabase, refresh_token: str | None) -> tuple[dict[str, Any], IssuedTokens]:
    """Rotate: the presented refresh token is consumed and a new pair issued."""
    if not refresh_token:
        raise AuthError("Please sign in again", code="no_refresh_token")
    payload = decode_token(refresh_token, "refresh")
    redis = get_redis()
    jti, uid = payload["jti"], payload["sub"]
    # GETDEL is atomic, so two parallel refreshes with one token cannot both succeed.
    stored = await redis.getdel(f"refresh:{jti}")
    if stored != uid:
        # Unknown jti = already used or revoked. Treat as possible theft: revoke all.
        await revoke_all(uid)
        log.warning("refresh_token_reuse", user_id=uid)
        raise AuthError("Please sign in again", code="refresh_revoked")
    await redis.srem(f"user_refresh:{uid}", jti)
    user = await user_service.get_by_id(db, ObjectId(uid))
    if not user.get("is_active", True):
        raise AuthError("This account has been deactivated", code="account_disabled")
    return user, await _issue(user)


async def logout(refresh_token: str | None) -> None:
    if not refresh_token:
        return
    try:
        payload = decode_token(refresh_token, "refresh")
    except AuthError:
        return
    redis = get_redis()
    await redis.delete(f"refresh:{payload['jti']}")
    await redis.srem(f"user_refresh:{payload['sub']}", payload["jti"])


async def revoke_all(user_id: str) -> None:
    redis = get_redis()
    jtis = await redis.smembers(f"user_refresh:{user_id}")
    if jtis:
        await redis.delete(*[f"refresh:{j}" for j in jtis])
    await redis.delete(f"user_refresh:{user_id}")


async def start_password_reset(db: AsyncDatabase, email: str) -> str | None:
    """Create a reset token if the user exists. Returns the link (for dev logging).

    The API always answers 202 whatever happens here, so nobody can probe
    which emails have accounts.
    """
    user = await user_service.get_by_email(db, email)
    if not user or not user.get("is_active", True):
        return None
    s = get_settings()
    raw, digest = new_reset_token()
    await get_redis().set(
        f"pwreset:{digest}", str(user["_id"]), ex=int(timedelta(minutes=s.password_reset_minutes).total_seconds())
    )
    link = f"{s.frontend_url.rstrip('/')}/reset-password?token={raw}"
    # No SMTP in Phase 1: the link is written to the server log for the demo.
    log.info("password_reset_link", email=user["email"], link=link)
    return link


async def finish_password_reset(db: AsyncDatabase, token: str, new_password: str) -> dict[str, Any]:
    uid = await get_redis().getdel(f"pwreset:{hash_reset_token(token)}")
    if not uid:
        raise AuthError("This reset link is invalid or has expired", code="invalid_reset_token")
    user = await user_service.get_by_id(db, ObjectId(uid))
    await user_service.set_password(db, user["_id"], new_password)
    await revoke_all(uid)  # sign out every device after a reset
    return user


async def change_password(db: AsyncDatabase, user: dict[str, Any], current: str, new: str) -> None:
    if not verify_password(current, user["password_hash"]):
        raise AuthError("Current password is incorrect", code="invalid_credentials")
    await user_service.set_password(db, user["_id"], new)
