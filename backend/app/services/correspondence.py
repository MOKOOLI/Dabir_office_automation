from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Correspondence, CorrespondenceRoute, Department, Membership, User
from app.services.numbering import next_letter_sequence


class CorrespondenceNotFound(Exception):
    pass


class InvalidRouteTarget(Exception):
    pass


def create_correspondence(
    db: Session,
    *,
    organization_id: UUID,
    created_by_id: UUID,
    letter_type: str,
    subject: str,
    sender: str | None,
    recipient: str | None,
    confidentiality: str,
    body_summary: str | None,
) -> Correspondence:
    if letter_type not in {"incoming", "outgoing", "internal"}:
        raise ValueError("نوع مکاتبه معتبر نیست")
    if confidentiality not in {"normal", "confidential", "secret"}:
        raise ValueError("سطح محرمانگی معتبر نیست")

    # The year is derived on the server, never accepted from the client.
    try:
        import jdatetime
    except ImportError as exc:
        raise RuntimeError("کتابخانه تقویم شمسی نصب نشده است") from exc
    letter_year = jdatetime.datetime.fromgregorian(datetime=datetime.now(ZoneInfo("Asia/Tehran"))).year
    sequence = next_letter_sequence(
        db, organization_id=organization_id, letter_year=letter_year, letter_type=letter_type
    )
    item = Correspondence(
        organization_id=organization_id,
        created_by_id=created_by_id,
        letter_year=letter_year,
        letter_type=letter_type,
        sequence_number=sequence,
        subject=subject,
        sender=sender,
        recipient=recipient,
        status="registered",
        confidentiality=confidentiality,
        body_summary=body_summary,
    )
    db.add(item)
    db.flush()
    return item


def get_correspondence(db: Session, *, organization_id: UUID, correspondence_id: UUID) -> Correspondence:
    item = db.scalar(
        select(Correspondence).where(
            Correspondence.id == correspondence_id,
            Correspondence.organization_id == organization_id,
        )
    )
    if item is None:
        raise CorrespondenceNotFound
    return item


def route_correspondence(
    db: Session,
    *,
    item: Correspondence,
    actor_user_id: UUID,
    actor_department_id: UUID | None,
    target_department_id: UUID | None,
    target_user_id: UUID | None,
    due_at: datetime | None,
    note: str | None,
) -> CorrespondenceRoute:
    if item.status not in {"registered", "in_progress"}:
        raise ValueError("نامه مختومه یا بایگانی‌شده قابل ارجاع مجدد نیست")
    if target_department_id is not None:
        target = db.scalar(select(Department).where(
            Department.id == target_department_id,
            Department.organization_id == item.organization_id,
            Department.is_active.is_(True),
        ))
        if target is None:
            raise InvalidRouteTarget
    if target_user_id is not None:
        target = db.scalar(
            select(Membership).join(User, User.id == Membership.user_id).where(
                Membership.organization_id == item.organization_id,
                Membership.user_id == target_user_id,
                Membership.is_active.is_(True),
                User.is_active.is_(True),
            )
        )
        if target is None:
            raise InvalidRouteTarget
    if due_at is not None and due_at <= datetime.now(timezone.utc):
        raise ValueError("مهلت اقدام باید در آینده باشد")

    route = CorrespondenceRoute(
        organization_id=item.organization_id,
        correspondence_id=item.id,
        from_department_id=actor_department_id,
        to_department_id=target_department_id,
        to_user_id=target_user_id,
        assigned_by_user_id=actor_user_id,
        due_at=due_at,
        note=note,
    )
    item.assigned_to_department_id = target_department_id
    item.assigned_to_user_id = target_user_id
    item.due_at = due_at
    if item.status == "registered":
        item.status = "in_progress"
    db.add(route)
    db.flush()
    return route


def transition_correspondence(*, item: Correspondence, target_status: str) -> None:
    allowed = {
        "registered": {"in_progress"},
        "in_progress": {"completed"},
        "completed": {"archived"},
        "archived": set(),
    }
    if target_status not in allowed.get(item.status, set()):
        raise ValueError("تغییر وضعیت انتخاب‌شده مجاز نیست")
    item.status = target_status
