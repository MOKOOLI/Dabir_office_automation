from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import AuthSession, Base, User
from app.security.sessions import issue_refresh_session, revoke_all_user_sessions, revoke_refresh_session, rotate_refresh_session


def setup_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


def test_refresh_token_rotates_and_old_token_cannot_be_reused() -> None:
    engine = setup_db()
    with Session(engine) as db:
        user = User(email="rotate@example.com", full_name="کاربر")
        db.add(user)
        db.flush()
        old_token, old_session = issue_refresh_session(db, user)
        db.commit()

        rotated = rotate_refresh_session(db, old_token)
        assert rotated is not None
        returned_user, new_token = rotated
        assert returned_user.id == user.id
        db.commit()

        old_record = db.get(AuthSession, old_session.id)
        assert old_record.revoked_at is not None
        assert old_record.replaced_by_id is not None

        # A replay signals possible theft and revokes remaining sessions.
        assert rotate_refresh_session(db, old_token) is None
        db.commit()
        new_record = db.scalar(select(AuthSession).where(AuthSession.token_hash.is_not(None), AuthSession.id == old_record.replaced_by_id))
        assert new_record is not None
        assert new_record.revoked_at is not None
        assert rotate_refresh_session(db, new_token) is None
    engine.dispose()


def test_expired_refresh_session_is_rejected() -> None:
    engine = setup_db()
    with Session(engine) as db:
        user = User(email="expired@example.com", full_name="کاربر")
        db.add(user)
        db.flush()
        raw, session = issue_refresh_session(db, user)
        session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        assert rotate_refresh_session(db, raw) is None
    engine.dispose()


def test_logout_revokes_refresh_token_and_revoke_all() -> None:
    engine = setup_db()
    with Session(engine) as db:
        user = User(email="logout@example.com", full_name="کاربر")
        db.add(user)
        db.flush()
        token1, _ = issue_refresh_session(db, user)
        token2, _ = issue_refresh_session(db, user)
        db.commit()
        assert revoke_refresh_session(db, token1)
        assert revoke_all_user_sessions(db, user.id) == 1
        db.commit()
        assert rotate_refresh_session(db, token1) is None
        assert rotate_refresh_session(db, token2) is None
    engine.dispose()


def test_replaying_normal_logout_does_not_revoke_other_devices() -> None:
    engine = setup_db()
    with Session(engine) as db:
        user = User(email="multi-device@example.com", full_name="کاربر")
        db.add(user)
        db.flush()
        logged_out_token, _ = issue_refresh_session(db, user)
        other_device_token, other_session = issue_refresh_session(db, user)
        db.commit()

        assert revoke_refresh_session(db, logged_out_token)
        db.commit()
        # A replay of an ordinary logout token is not a rotation-reuse signal.
        assert rotate_refresh_session(db, logged_out_token) is None
        db.commit()
        db.refresh(other_session)
        assert other_session.revoked_at is None
        assert rotate_refresh_session(db, other_device_token) is not None
    engine.dispose()
