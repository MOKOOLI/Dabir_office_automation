import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, Correspondence, Organization, User


def test_letter_number_is_unique_within_organization_year_and_type() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        organization = Organization(name="سازمان یک", slug="org-one")
        user = User(email="one@example.test", full_name="کاربر یک")
        session.add_all([organization, user])
        session.flush()
        values = dict(organization_id=organization.id, created_by_id=user.id, letter_year=1405, letter_type="incoming", sequence_number=1, subject="موضوع آزمایشی")
        session.add(Correspondence(**values))
        session.commit()
        session.add(Correspondence(**values))
        with pytest.raises(IntegrityError):
            session.commit()
    engine.dispose()


def test_letter_number_scope_is_per_organization() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        org_a = Organization(name="سازمان الف", slug=f"org-a-{uuid.uuid4().hex[:6]}")
        org_b = Organization(name="سازمان ب", slug=f"org-b-{uuid.uuid4().hex[:6]}")
        user_a = User(email="a@example.test", full_name="کاربر الف")
        user_b = User(email="b@example.test", full_name="کاربر ب")
        session.add_all([org_a, org_b, user_a, user_b])
        session.flush()
        session.add_all([
            Correspondence(organization_id=org_a.id, created_by_id=user_a.id, letter_year=1405, letter_type="incoming", sequence_number=1, subject="نامه الف"),
            Correspondence(organization_id=org_b.id, created_by_id=user_b.id, letter_year=1405, letter_type="incoming", sequence_number=1, subject="نامه ب"),
        ])
        session.commit()
        assert session.query(Correspondence).count() == 2
    engine.dispose()


def test_letter_sequence_must_be_positive() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        organization = Organization(name="سازمان", slug="org-negative")
        user = User(email="negative@example.test", full_name="کاربر")
        session.add_all([organization, user])
        session.flush()
        session.add(Correspondence(organization_id=organization.id, created_by_id=user.id, letter_year=1405, letter_type="incoming", sequence_number=0, subject="نامه نامعتبر"))
        with pytest.raises(IntegrityError):
            session.commit()
    engine.dispose()
