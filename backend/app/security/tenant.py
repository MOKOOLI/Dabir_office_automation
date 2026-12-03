"""Resolve an organization context only from persisted active membership."""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Membership, Organization, User
from app.security.permissions import Permission, require_permission


@dataclass(frozen=True, slots=True)
class TenantContext:
    organization_id: UUID
    user_id: UUID
    membership_id: UUID
    role: str
    department_id: UUID | None


class TenantAccessDenied(Exception):
    """Raised when the user has no active membership in the requested tenant."""


def resolve_tenant_context(
    db: Session, *, user_id: UUID, organization_id: UUID
) -> TenantContext:
    """Resolve tenant scope from DB records; never trust a client-provided role."""
    row = db.execute(
        select(Membership, Organization, User)
        .join(Organization, Organization.id == Membership.organization_id)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
            Organization.is_active.is_(True),
            User.is_active.is_(True),
        )
    ).one_or_none()
    if row is None:
        raise TenantAccessDenied("عضویت فعال در این سازمان یافت نشد")
    membership, _organization, _user = row
    return TenantContext(
        organization_id=membership.organization_id,
        user_id=membership.user_id,
        membership_id=membership.id,
        role=membership.role,
        department_id=membership.department_id,
    )


def authorize_tenant_action(
    context: TenantContext, permission: Permission | str
) -> None:
    """Apply the server-side policy to an already-resolved tenant context."""
    require_permission(context.role, permission)
