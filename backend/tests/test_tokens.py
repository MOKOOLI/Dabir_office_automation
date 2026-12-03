from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.security.tokens import create_access_token, decode_access_token


def test_access_token_contains_subject_and_expiration() -> None:
    token = create_access_token(subject="user-123")
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"
    assert payload["exp"] > datetime.now(timezone.utc).timestamp()


def test_expired_token_is_rejected() -> None:
    token = jwt.encode(
        {"sub": "user-123", "iat": datetime.now(timezone.utc) - timedelta(minutes=5),
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1), "jti": "x", "type": "access"},
        "dabir-development-only-change-this-secret",
        algorithm="HS256",
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_invalid_access_lifetime_is_rejected() -> None:
    with pytest.raises(ValueError):
        create_access_token(subject="user-123", expires_minutes=120)
