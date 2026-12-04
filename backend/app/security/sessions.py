"""Opaque, rotating refresh sessions with one-way token storage."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AuthSession, User

REFRESH_TOKEN_DAYS = 30


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_refresh_session(db: Session, user: User) -> tuple[str, AuthSession]:
    raw_token = secrets.token_urlsafe(48)
    session = AuthSession(
        user_id=user.id,
        token_hash=_digest(raw_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_DAYS),
    )
    db.add(session)
    db.flush()
    return raw_token, session


def rotate_refresh_session(db: Session, raw_token: str) -> tuple[User, str] | None:
    if not raw_token or len(raw_token) > 256:
        return None
    current = db.scalar(
        select(AuthSession)
        .where(AuthSession.token_hash == _digest(raw_token))
        .with_for_update()
    )
    if current is None:
        return None

    now = datetime.now(timezone.utc)
    if current.revoked_at is not None:
        # Only a token that was explicitly replaced is a replay signal.
        # A normal logout also revokes a token, but must not kill other devices.
        if current.replaced_by_id is not None:
            db.execute(
                update(AuthSession)
                .where(AuthSession.user_id == current.user_id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            db.flush()
        return None
    expires_at = current.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        current.revoked_at = now
        db.flush()
        return None

    user = db.get(User, current.user_id)
    if user is None or not user.is_active:
        current.revoked_at = now
        db.flush()
        return None

    new_raw = secrets.token_urlsafe(48)
    replacement = AuthSession(
        user_id=user.id,
        token_hash=_digest(new_raw),
        expires_at=now + timedelta(days=REFRESH_TOKEN_DAYS),
    )
    db.add(replacement)
    db.flush()
    current.revoked_at = now
    current.replaced_by_id = replacement.id
    db.flush()
    return user, new_raw


def revoke_refresh_session(db: Session, raw_token: str | None) -> bool:
    if not raw_token or len(raw_token) > 256:
        return False
    current = db.scalar(
        select(AuthSession)
        .where(AuthSession.token_hash == _digest(raw_token))
        .with_for_update()
    )
    if current is None or current.revoked_at is not None:
        return False
    current.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return True


def revoke_all_user_sessions(db: Session, user_id: UUID) -> int:
    result = db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.flush()
    return int(result.rowcount or 0)
