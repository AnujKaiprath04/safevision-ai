"""Password hashing and JWT helpers.

* Passwords: bcrypt with a per-password salt (cost factor from settings).
* Access token: short-lived JWT (15 min) sent as `Authorization: Bearer`.
* Refresh token: longer-lived JWT (7 days) in an httpOnly cookie. Its `jti`
  is stored in Redis so it can be revoked (logout) and rotated (each refresh
  issues a new one and deletes the old one, so a stolen token works once).
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import AuthError

TokenType = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _encode(sub: str, token_type: TokenType, ttl: timedelta, extra: dict[str, Any]) -> tuple[str, str, datetime]:
    s = get_settings()
    now = datetime.now(UTC)
    jti = uuid.uuid4().hex
    exp = now + ttl
    payload = {"sub": sub, "type": token_type, "jti": jti, "iat": now, "exp": exp, **extra}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm), jti, exp


def create_access_token(user_id: str, role: str) -> tuple[str, datetime]:
    ttl = timedelta(minutes=get_settings().access_token_minutes)
    token, _, exp = _encode(user_id, "access", ttl, {"role": role})
    return token, exp


def create_refresh_token(user_id: str) -> tuple[str, str, datetime]:
    ttl = timedelta(days=get_settings().refresh_token_days)
    return _encode(user_id, "refresh", ttl, {})


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Your session has expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Invalid token", code="invalid_token") from exc
    if payload.get("type") != expected_type:
        raise AuthError("Invalid token type", code="invalid_token")
    return payload


def new_reset_token() -> tuple[str, str]:
    """Return (raw token for the email link, sha256 digest to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_reset_token(raw)


def hash_reset_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
