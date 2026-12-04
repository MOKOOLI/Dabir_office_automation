"""One-time organization invitations with persisted hashed bearer tokens."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Department, Membership, Organization, OrganizationInvitation, User
from app.security.passwords import hash_password

INVITATION_DAYS = 7


class InvitationInvalid(Exception):
    pass


class InvitationEmailAlreadyRegistered(Exception):
    pass


class InvitationMembershipExists(Exception):
    pass


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_invitation(
    db: Session,
    *,
    organization_id,
    email: str,
    role: str,
    department_id,
    invited_by_user_id,
) -> tuple[str, OrganizationInvitation]:
    now = datetime.now(timezone.utc)
    db.execute(
        update(OrganizationInvitation)
        .where(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = secrets.token_urlsafe(40)
    invitation = OrganizationInvitation(
        organization_id=organization_id,
        email=email,
        role=role,
        department_id=department_id,
        invited_by_user_id=invited_by_user_id,
        token_hash=_digest(raw_token),
        expires_at=now + timedelta(days=INVITATION_DAYS),
    )
    db.add(invitation)
    db.flush()
    return raw_token, invitation


def _load_valid_invitation(db: Session, raw_token: str) -> OrganizationInvitation:
    if not raw_token or len(raw_token) > 256:
        raise InvitationInvalid()
    invitation = db.scalar(
        select(OrganizationInvitation)
        .where(OrganizationInvitation.token_hash == _digest(raw_token))
        .with_for_update()
    )
    if invitation is None or invitation.accepted_at is not None or invitation.revoked_at is not None:
        raise InvitationInvalid()
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise InvitationInvalid()
    organization = db.get(Organization, invitation.organization_id)
    if organization is None or not organization.is_active:
        raise InvitationInvalid()
    if invitation.department_id is not None:
        department = db.get(Department, invitation.department_id)
        if department is None or not department.is_active or department.organization_id != invitation.organization_id:
            raise InvitationInvalid()
    return invitation


def accept_invitation_new_user(
    db: Session, *, raw_token: str, full_name: str, password: str
) -> User:
    invitation = _load_valid_invitation(db, raw_token)
    existing = db.scalar(select(User).where(User.email == invitation.email))
    if existing is not None:
        raise InvitationEmailAlreadyRegistered()
    user = User(
        email=invitation.email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(Membership(
        organization_id=invitation.organization_id,
        user_id=user.id,
        department_id=invitation.department_id,
        role=invitation.role,
        is_active=True,
    ))
    invitation.accepted_at = datetime.now(timezone.utc)
    db.flush()
    return user


def accept_invitation_existing_user(db: Session, *, raw_token: str, user: User) -> Membership:
    invitation = _load_valid_invitation(db, raw_token)
    if user.email.lower() != invitation.email.lower() or not user.is_active:
        raise InvitationInvalid()
    existing = db.scalar(
        select(Membership).where(
            Membership.organization_id == invitation.organization_id,
            Membership.user_id == user.id,
        )
    )
    if existing is not None:
        raise InvitationMembershipExists()
    membership = Membership(
        organization_id=invitation.organization_id,
        user_id=user.id,
        department_id=invitation.department_id,
        role=invitation.role,
        is_active=True,
    )
    db.add(membership)
    invitation.accepted_at = datetime.now(timezone.utc)
    db.flush()
    return membership
