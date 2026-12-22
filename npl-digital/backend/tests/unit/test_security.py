"""Unit tests for Argon2 password hashing and JWT token lifecycle."""

from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_argon2_hash_and_verify() -> None:
    raw = "NPLStrongPass#2026"
    hashed = hash_password(raw)

    assert hashed != raw
    assert hashed.startswith("$argon2")
    assert verify_password(raw, hashed) is True
    assert verify_password("WrongPass#2026", hashed) is False


def test_jwt_create_and_decode_roundtrip() -> None:
    token = create_access_token(subject="42", role="scorer")
    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    assert payload["role"] == "scorer"
    assert "exp" in payload
    assert "iat" in payload


def test_expired_jwt_is_rejected() -> None:
    expired_token = create_access_token(
        subject="7",
        role="admin",
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_tampered_jwt_is_rejected() -> None:
    token = create_access_token(subject="1", role="admin")
    tampered = token[:-4] + "XXXX"
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(tampered)
