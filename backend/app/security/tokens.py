"""Short-lived signed access tokens for authenticated API requests."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"


def create_access_token(*, subject: str, expires_minutes: int = 15) -> str:
    if expires_minutes < 1 or expires_minutes > 60:
        raise ValueError("مدت اعتبار توکن باید بین ۱ تا ۶۰ دقیقه باشد")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
        "jti": str(uuid4()),
        "type": "access",
    }
    return jwt.encode(payload, get_settings().secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(
        token,
        get_settings().secret_key,
        algorithms=[ALGORITHM],
        options={"require": ["sub", "iat", "exp", "jti", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("نوع توکن معتبر نیست")
    return payload
