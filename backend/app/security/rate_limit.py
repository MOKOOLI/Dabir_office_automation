"""Database-backed fixed-window rate limiting shared across API workers."""
import hashlib
import hmac
import time

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import RateLimitBucket


def _key_digest(scope: str, identity: str) -> str:
    secret = get_settings().secret_key.encode("utf-8")
    return hmac.new(secret, f"{scope}:{identity}".encode("utf-8"), hashlib.sha256).hexdigest()


def increment_bucket(db: Session, *, scope: str, identity: str, window_seconds: int) -> int:
    if window_seconds < 1:
        raise ValueError("بازه محدودسازی باید مثبت باشد")
    now = int(time.time())
    window_start = now - (now % window_seconds)
    values = {
        "key_hash": _key_digest(scope, identity),
        "window_start": window_start,
        "attempts": 1,
    }
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        statement = pg_insert(RateLimitBucket).values(**values)
    elif dialect == "sqlite":
        statement = sqlite_insert(RateLimitBucket).values(**values)
    else:
        raise RuntimeError("پایگاه داده این محیط از شمارنده اتمیک پشتیبانی نمی‌کند")

    statement = statement.on_conflict_do_update(
        index_elements=[RateLimitBucket.key_hash],
        set_={
            "window_start": statement.excluded.window_start,
            "attempts": (
                RateLimitBucket.attempts + 1
            ),
        },
        where=(RateLimitBucket.window_start == statement.excluded.window_start),
    ).returning(RateLimitBucket.attempts)
    result = db.execute(statement).scalar_one_or_none()
    if result is None:
        # The previous window existed; replace it with a fresh bucket.
        reset = (
            db.query(RateLimitBucket)
            .filter(RateLimitBucket.key_hash == values["key_hash"])
            .update({"window_start": window_start, "attempts": 1}, synchronize_session=False)
        )
        if not reset:
            raise RuntimeError("شمارنده محدودسازی قابل به‌روزرسانی نیست")
        result = 1
    db.flush()
    return int(result)


def enforce_limit(
    db: Session,
    *,
    scope: str,
    identity: str,
    limit: int,
    window_seconds: int,
) -> bool:
    return increment_bucket(
        db, scope=scope, identity=identity, window_seconds=window_seconds
    ) <= limit
