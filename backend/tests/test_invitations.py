from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import Base, Department, Membership, Organization, OrganizationInvitation, User
from app.security.passwords import verify_password
from app.services.invitations import (
    InvitationEmailAlreadyRegistered,
    InvitationInvalid,
    InvitationMembershipExists,
    accept_invitation_existing_user,
    accept_invitation_new_user,
    create_invitation,
)


def _engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


def test_new_user_acceptance_creates_verified_account_and_membership() -> None:
    engine = _engine()
    with Session(engine) as db:
        org = Organization(name="سازمان آزمایشی", slug="invite-org")
        owner = User(email="owner@example.com", full_name="مالک")
        db.add_all([org, owner])
        db.flush()
        department = Department(organization_id=org.id, name="پژوهش", code="RND")
        db.add(department)
        db.flush()

        raw, invitation = create_invitation(
            db,
            organization_id=org.id,
            email="new.member@example.com",
            role="employee",
            department_id=department.id,
            invited_by_user_id=owner.id,
        )
        db.commit()

        user = accept_invitation_new_user(
            db,
            raw_token=raw,
            full_name="عضو جدید",
            password="A-Very-Strong-Password-2026!",
        )
        db.commit()
        membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
        db.refresh(invitation)
        assert user.is_verified is True
        assert verify_password("A-Very-Strong-Password-2026!", user.password_hash)
        assert membership.organization_id == org.id
        assert membership.department_id == department.id
        assert membership.role == "employee"
        assert invitation.accepted_at is not None
        with pytest.raises(InvitationInvalid):
            accept_invitation_new_user(
                db, raw_token=raw, full_name="تکرار", password="Another-Strong-Password-2026!"
            )
    engine.dispose()


def test_existing_user_can_accept_only_matching_email_invitation() -> None:
    engine = _engine()
    with Session(engine) as db:
        org = Organization(name="سازمان", slug="existing-invite")
        inviter = User(email="inviter@example.com", full_name="دعوت‌کننده")
        member = User(email="member@example.com", full_name="عضو")
        db.add_all([org, inviter, member])
        db.flush()
        raw, _ = create_invitation(
            db,
            organization_id=org.id,
            email=member.email,
            role="auditor",
            department_id=None,
            invited_by_user_id=inviter.id,
        )
        db.commit()

        membership = accept_invitation_existing_user(db, raw_token=raw, user=member)
        db.commit()
        assert membership.role == "auditor"
        with pytest.raises(InvitationMembershipExists):
            accept_invitation_existing_user(db, raw_token=raw, user=member)
    engine.dispose()


def test_invitation_cannot_be_accepted_by_wrong_account_or_after_expiry() -> None:
    engine = _engine()
    with Session(engine) as db:
        org = Organization(name="سازمان", slug="expired-invite")
        inviter = User(email="inviter2@example.com", full_name="دعوت‌کننده")
        wrong_user = User(email="wrong@example.com", full_name="کاربر دیگر")
        db.add_all([org, inviter, wrong_user])
        db.flush()
        raw, invitation = create_invitation(
            db,
            organization_id=org.id,
            email="target@example.com",
            role="employee",
            department_id=None,
            invited_by_user_id=inviter.id,
        )
        db.commit()
        with pytest.raises(InvitationInvalid):
            accept_invitation_existing_user(db, raw_token=raw, user=wrong_user)

        invitation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(InvitationInvalid):
            accept_invitation_new_user(
                db, raw_token=raw, full_name="هدف", password="A-Very-Strong-Password-2026!"
            )
    engine.dispose()


def test_invitation_does_not_overwrite_existing_account_password() -> None:
    engine = _engine()
    with Session(engine) as db:
        org = Organization(name="سازمان", slug="existing-account-invite")
        inviter = User(email="inviter3@example.com", full_name="دعوت‌کننده")
        existing = User(
            email="already@example.com",
            full_name="کاربر قبلی",
            password_hash="existing-hash",
        )
        db.add_all([org, inviter, existing])
        db.flush()
        raw, _ = create_invitation(
            db,
            organization_id=org.id,
            email=existing.email,
            role="employee",
            department_id=None,
            invited_by_user_id=inviter.id,
        )
        db.commit()
        with pytest.raises(InvitationEmailAlreadyRegistered):
            accept_invitation_new_user(
                db, raw_token=raw, full_name="تغییر نام", password="A-Very-Strong-Password-2026!"
            )
        db.refresh(existing)
        assert existing.password_hash == "existing-hash"
    engine.dispose()
