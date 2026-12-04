import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import AuditEvent, Base, Organization
from app.services.audit import record_audit_event


def test_audit_event_is_added_to_callers_transaction() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        organization = Organization(name="سازمان ممیزی", slug=f"audit-{uuid.uuid4().hex[:8]}")
        session.add(organization)
        session.flush()
        event = record_audit_event(session, organization_id=organization.id, action="correspondence.created", resource_type="correspondence", resource_id="letter-001", details={"letter_type": "incoming"})
        assert event in session.new
        session.commit()
        stored = session.query(AuditEvent).one()
        assert stored.action == "correspondence.created"
        assert '"letter_type":"incoming"' in stored.details
    engine.dispose()


def test_audit_rejects_sensitive_payload_keys() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        with pytest.raises(ValueError, match="محرمانه"):
            record_audit_event(session, organization_id=uuid.uuid4(), action="document.viewed", resource_type="document", resource_id="doc-1", details={"document_text": "متن محرمانه"})
    engine.dispose()


def test_audit_rejects_oversized_details() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        with pytest.raises(ValueError, match="بیش از حد"):
            record_audit_event(session, organization_id=uuid.uuid4(), action="document.viewed", resource_type="document", resource_id="doc-1", details={"note": "x" * 2100})
    engine.dispose()
