"""Single-use password reset tokens. Raw tokens are never persisted."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AuthSession, PasswordResetToken, User
from app.security.passwords import hash_password

RESET_TOKEN_MINUTES = 30


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_password_reset_token(db: Session, user: User) -> str:
    now = datetime.now(timezone.utc)
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw_token = secrets.token_urlsafe(40)
    db.add(PasswordResetToken(
        user_id=user.id,
        token_hash=_digest(raw_token),
        expires_at=now + timedelta(minutes=RESET_TOKEN_MINUTES),
    ))
    db.flush()
    return raw_token


def consume_password_reset_token(db: Session, raw_token: str, new_password: str) -> bool:
    if not raw_token or len(raw_token) > 256:
        return False
    token = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == _digest(raw_token))
        .with_for_update()
    )
    if token is None or token.used_at is not None:
        return False
    now = datetime.now(timezone.utc)
    expiry = token.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= now:
        token.used_at = now
        db.flush()
        return False
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        token.used_at = now
        db.flush()
        return False

    user.password_hash = hash_password(new_password)
    token.used_at = now
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != token.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.flush()
    return True
