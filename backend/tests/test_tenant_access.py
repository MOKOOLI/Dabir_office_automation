import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Base, Membership, Organization, User
from app.security.tenant import TenantAccessDenied, authorize_tenant_action, resolve_tenant_context
from app.security.permissions import Permission


def test_tenant_context_requires_active_membership_and_uses_database_role() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org_a = Organization(name="سازمان الف", slug="org-a")
        org_b = Organization(name="سازمان ب", slug="org-b")
        user = User(email="person@example.test", full_name="کاربر")
        db.add_all([org_a, org_b, user])
        db.flush()
        db.add(Membership(organization_id=org_a.id, user_id=user.id, role="employee"))
        db.commit()

        context = resolve_tenant_context(db, user_id=user.id, organization_id=org_a.id)
        assert context.organization_id == org_a.id
        assert context.role == "employee"
        with pytest.raises(TenantAccessDenied):
            resolve_tenant_context(db, user_id=user.id, organization_id=org_b.id)
        with pytest.raises(PermissionError):
            authorize_tenant_action(context, Permission.MEMBERS_MANAGE)
    engine.dispose()


def test_inactive_membership_is_denied() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org = Organization(name="سازمان", slug="inactive-org")
        user = User(email="inactive@example.test", full_name="کاربر")
        db.add_all([org, user])
        db.flush()
        db.add(Membership(organization_id=org.id, user_id=user.id, role="owner", is_active=False))
        db.commit()
        with pytest.raises(TenantAccessDenied):
            resolve_tenant_context(db, user_id=user.id, organization_id=org.id)
    engine.dispose()
