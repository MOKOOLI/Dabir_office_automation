from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import Base, Correspondence, CorrespondenceRoute, Department, Membership, Organization, User
from app.services.correspondence import InvalidRouteTarget, create_correspondence, get_correspondence, route_correspondence, transition_correspondence


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def seed(db):
    org = Organization(name="سازمان آزمایشی", slug=f"org-{uuid4().hex[:8]}")
    user = User(email=f"{uuid4().hex}@example.com", full_name="کاربر آزمایشی")
    dept = Department(organization=org, name="دبیرخانه", code="REC")
    db.add_all([org, user, dept])
    db.flush()
    membership = Membership(organization_id=org.id, user_id=user.id, department_id=dept.id, role="records_manager")
    db.add(membership)
    db.flush()
    return org, user, dept


def test_create_letter_allocates_sequence_and_persists(db, monkeypatch):
    monkeypatch.setattr("app.services.correspondence.jdatetime", None, raising=False)
    import sys, types
    fake = types.SimpleNamespace(datetime=types.SimpleNamespace(fromgregorian=lambda **kwargs: types.SimpleNamespace(year=1405)))
    monkeypatch.setitem(sys.modules, "jdatetime", fake)
    org, user, _ = seed(db)
    item = create_correspondence(db, organization_id=org.id, created_by_id=user.id,
        letter_type="incoming", subject="درخواست همکاری", sender="الف", recipient="سازمان",
        confidentiality="normal", body_summary=None)
    db.commit()
    assert item.sequence_number == 1
    assert item.letter_year == 1405


def test_route_rejects_cross_tenant_department(db):
    org, user, _ = seed(db)
    other_org = Organization(name="سازمان دوم", slug=f"org-{uuid4().hex[:8]}")
    other_dept = Department(organization=other_org, name="واحد دوم", code="D2")
    db.add_all([other_org, other_dept])
    db.flush()
    item = Correspondence(organization_id=org.id, created_by_id=user.id, letter_year=1405,
        letter_type="internal", sequence_number=1, subject="نامه", status="registered", confidentiality="normal")
    db.add(item)
    db.flush()
    with pytest.raises(InvalidRouteTarget):
        route_correspondence(db, item=item, actor_user_id=user.id, actor_department_id=None,
            target_department_id=other_dept.id, target_user_id=None,
            due_at=datetime.now(timezone.utc)+timedelta(days=1), note=None)


def test_route_records_history_and_updates_inbox_fields(db):
    org, user, dept = seed(db)
    item = Correspondence(organization_id=org.id, created_by_id=user.id, letter_year=1405,
        letter_type="internal", sequence_number=1, subject="نامه", status="registered", confidentiality="normal")
    db.add(item)
    db.flush()
    route = route_correspondence(db, item=item, actor_user_id=user.id, actor_department_id=None,
        target_department_id=dept.id, target_user_id=None,
        due_at=datetime.now(timezone.utc)+timedelta(days=1), note="بررسی شود")
    db.commit()
    assert item.status == "in_progress"
    assert item.assigned_to_department_id == dept.id
    assert route.to_department_id == dept.id
    assert db.query(CorrespondenceRoute).count() == 1



def test_correspondence_transition_enforces_state_machine(db):
    org, user, _ = seed(db)
    item = Correspondence(organization_id=org.id, created_by_id=user.id, letter_year=1405,
        letter_type="internal", sequence_number=1, subject="نامه", status="registered", confidentiality="normal")
    db.add(item)
    db.flush()
    with pytest.raises(ValueError):
        transition_correspondence(item=item, target_status="completed")
    transition_correspondence(item=item, target_status="in_progress")
    transition_correspondence(item=item, target_status="completed")
    transition_correspondence(item=item, target_status="archived")
    assert item.status == "archived"
    with pytest.raises(ValueError):
        transition_correspondence(item=item, target_status="in_progress")
