from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import AuthSession, Base, PasswordResetToken, User
from app.security.password_reset import consume_password_reset_token, create_password_reset_token
from app.security.rate_limit import enforce_limit, increment_bucket
from app.security.sessions import issue_refresh_session
from app.security.passwords import verify_password


def _engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


def test_rate_limit_is_shared_and_enforces_threshold() -> None:
    engine = _engine()
    with Session(engine) as db:
        assert enforce_limit(db, scope="login", identity="one@example.com", limit=2, window_seconds=900)
        assert enforce_limit(db, scope="login", identity="one@example.com", limit=2, window_seconds=900)
        assert not enforce_limit(db, scope="login", identity="one@example.com", limit=2, window_seconds=900)
        db.commit()
        assert increment_bucket(db, scope="login", identity="one@example.com", window_seconds=900) == 4
    engine.dispose()


def test_password_reset_is_single_use_and_revokes_existing_sessions() -> None:
    engine = _engine()
    with Session(engine) as db:
        user = User(
            email="reset@example.com",
            full_name="کاربر",
            password_hash=None,
            is_active=True,
        )
        db.add(user)
        db.flush()
        refresh_token, session = issue_refresh_session(db, user)
        raw = create_password_reset_token(db, user)
        db.commit()

        assert consume_password_reset_token(db, raw, "A-New-Strong-Passphrase-2026!")
        db.commit()
        db.refresh(user)
        db.refresh(session)
        assert verify_password("A-New-Strong-Passphrase-2026!", user.password_hash)
        assert session.revoked_at is not None
        assert not consume_password_reset_token(db, raw, "Another-Strong-Passphrase-2026!")
        db.commit()
    engine.dispose()


def test_expired_password_reset_token_is_rejected() -> None:
    engine = _engine()
    with Session(engine) as db:
        user = User(email="oldreset@example.com", full_name="کاربر", is_active=True)
        db.add(user)
        db.flush()
        raw = create_password_reset_token(db, user)
        token = db.scalar(select(PasswordResetToken))
        token.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        assert not consume_password_reset_token(db, raw, "A-New-Strong-Passphrase-2026!")
    engine.dispose()
