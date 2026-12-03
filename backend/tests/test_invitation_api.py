from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import Base, Membership, Organization, OrganizationInvitation, User
from app.security.tokens import create_access_token


def test_only_tenant_admin_can_invite_and_role_is_persisted_server_side() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        org = Organization(name="سازمان نمونه", slug="invite-api-org")
        owner = User(email="owner-api@example.com", full_name="مالک")
        employee = User(email="employee-api@example.com", full_name="کارمند")
        db.add_all([org, owner, employee])
        db.flush()
        db.add_all([
            Membership(organization_id=org.id, user_id=owner.id, role="owner"),
            Membership(organization_id=org.id, user_id=employee.id, role="employee"),
        ])
        db.commit()
        org_id, owner_id, employee_id = org.id, owner.id, employee.id

    app = create_app(engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    owner_token = create_access_token(subject=str(owner_id))
    response = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": "new-hire@example.com", "role": "records_manager"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert response.status_code == 202

    with TestingSession() as db:
        invite = db.scalar(select(OrganizationInvitation).where(
            OrganizationInvitation.email == "new-hire@example.com"
        ))
        assert invite is not None
        assert invite.organization_id == org_id
        assert invite.role == "records_manager"

    employee_token = create_access_token(subject=str(employee_id))
    denied = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": "other-hire@example.com", "role": "employee"},
        headers={"Authorization": f"Bearer {employee_token}"},
    )
    assert denied.status_code == 403

    app.dependency_overrides.clear()
    engine.dispose()
