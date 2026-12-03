import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, Membership, Organization, User


def test_organization_membership_is_unique_per_user() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        organization = Organization(name="سازمان آزمایشی", slug="sample-org")
        user = User(email="employee@example.test", full_name="کاربر آزمایشی")
        session.add_all([organization, user])
        session.flush()
        session.add(Membership(organization_id=organization.id, user_id=user.id, role="employee"))
        session.commit()

        session.add(Membership(organization_id=organization.id, user_id=user.id, role="manager"))
        with pytest.raises(IntegrityError):
            session.commit()

    engine.dispose()
