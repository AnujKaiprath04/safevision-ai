import pytest

from app.core.errors import AuthError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    h = hash_password("Secret123")
    assert h != "Secret123"
    assert verify_password("Secret123", h)
    assert not verify_password("wrong", h)


def test_verify_password_rejects_malformed_hash():
    assert not verify_password("x", "not-a-bcrypt-hash")


def test_access_token_roundtrip():
    token, _ = create_access_token("abc", "admin")
    payload = decode_token(token, "access")
    assert payload["sub"] == "abc"
    assert payload["role"] == "admin"


def test_refresh_token_cannot_be_used_as_access():
    token, _, _ = create_refresh_token("abc")
    with pytest.raises(AuthError):
        decode_token(token, "access")


def test_tampered_token_rejected():
    token, _ = create_access_token("abc", "admin")
    with pytest.raises(AuthError):
        decode_token(token[:-2] + "xx", "access")
