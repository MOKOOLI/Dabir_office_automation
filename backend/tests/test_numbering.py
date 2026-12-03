import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Base, Organization
from app.services.numbering import next_letter_sequence


def test_letter_numbers_increment_atomically_per_scope() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        organization = Organization(name="سازمان آزمایشی", slug=f"numbering-{uuid.uuid4().hex[:8]}")
        session.add(organization)
        session.flush()
        first = next_letter_sequence(session, organization_id=organization.id, letter_year=1405, letter_type="incoming")
        second = next_letter_sequence(session, organization_id=organization.id, letter_year=1405, letter_type="incoming")
        other_type = next_letter_sequence(session, organization_id=organization.id, letter_year=1405, letter_type="outgoing")
        next_year = next_letter_sequence(session, organization_id=organization.id, letter_year=1406, letter_type="incoming")
        session.commit()
        assert (first, second, other_type, next_year) == (1, 2, 1, 1)
    engine.dispose()


def test_numbering_rejects_unknown_letter_type() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        with pytest.raises(ValueError, match="نوع مکاتبه"):
            next_letter_sequence(session, organization_id=uuid.uuid4(), letter_year=1405, letter_type="other")
    engine.dispose()


def test_numbering_rejects_invalid_year() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        with pytest.raises(ValueError, match="سال مکاتبه"):
            next_letter_sequence(session, organization_id=uuid.uuid4(), letter_year=1200, letter_type="incoming")
    engine.dispose()
