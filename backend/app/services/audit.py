import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent

_FORBIDDEN_DETAIL_KEYS = {"body", "content", "document_text", "password", "password_hash", "secret", "token", "authorization", "attachment"}


def record_audit_event(
    db: Session,
    *,
    organization_id,
    action: str,
    resource_type: str,
    resource_id: str,
    actor_user_id=None,
    request_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append a metadata-only audit event to the caller's transaction.

    This function deliberately does not commit: business changes and their audit
    event should succeed or roll back together in one transaction.
    """
    if not action.strip() or not resource_type.strip() or not resource_id.strip():
        raise ValueError("مشخصات رویداد ممیزی ناقص است")
    safe_details = details or {}
    if any(str(key).lower() in _FORBIDDEN_DETAIL_KEYS for key in safe_details):
        raise ValueError("ثبت محتوای محرمانه یا اطلاعات احراز هویت در ممیزی مجاز نیست")
    serialized = json.dumps(safe_details, ensure_ascii=False, separators=(",", ":"))
    if len(serialized) > 2000:
        raise ValueError("جزئیات رویداد ممیزی بیش از حد مجاز است")

    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action.strip(),
        resource_type=resource_type.strip(),
        resource_id=resource_id.strip(),
        request_id=request_id,
        ip_address=ip_address,
        details=serialized,
    )
    db.add(event)
    return event
