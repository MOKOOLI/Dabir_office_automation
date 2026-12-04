from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Correspondence, CorrespondenceRoute, User
from app.schemas.correspondence import CorrespondenceCreate, CorrespondenceRead, CorrespondenceRouteCreate, CorrespondenceTransition
from app.security.current_user import get_current_user
from app.security.permissions import Permission
from app.security.tenant import TenantAccessDenied, authorize_tenant_action, resolve_tenant_context
from app.services.audit import record_audit_event
from app.services.correspondence import (
    CorrespondenceNotFound, InvalidRouteTarget, create_correspondence,
    get_correspondence, route_correspondence, transition_correspondence,
)

router = APIRouter(prefix="/correspondence", tags=["دبیرخانه و مکاتبات"])


def _visibility_clause(context):
    # Confidential files are limited to records staff, organization administrators,
    # their creator, and their current assignee. Secret files are strictly assigned.
    privileged = context.role in {"owner", "org_admin", "records_manager"}
    normal = Correspondence.confidentiality == "normal"
    if privileged:
        return or_(normal, Correspondence.confidentiality.in_({"confidential", "secret"}))
    confidential_access = or_(
        Correspondence.created_by_id == context.user_id,
        Correspondence.assigned_to_user_id == context.user_id,
        and_(Correspondence.assigned_to_department_id == context.department_id,
             context.department_id is not None),
    )
    secret_access = or_(
        Correspondence.created_by_id == context.user_id,
        Correspondence.assigned_to_user_id == context.user_id,
    )
    return or_(
        normal,
        and_(Correspondence.confidentiality == "confidential", confidential_access),
        and_(Correspondence.confidentiality == "secret", secret_access),
    )


def _ensure_visible(db: Session, context, item: Correspondence) -> None:
    visible_id = db.scalar(
        select(Correspondence.id).where(
            Correspondence.id == item.id,
            Correspondence.organization_id == context.organization_id,
            _visibility_clause(context),
        )
    )
    if visible_id is None:
        raise CorrespondenceNotFound


def _tenant(db: Session, user: User, organization_id: UUID, permission: Permission):
    try:
        context = resolve_tenant_context(db, user_id=user.id, organization_id=organization_id)
        authorize_tenant_action(context, permission)
        return context
    except TenantAccessDenied as exc:
        raise HTTPException(status_code=404, detail="سازمان یافت نشد") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("", response_model=CorrespondenceRead, status_code=201, summary="ثبت نامه و تخصیص شماره دبیرخانه")
def create_letter(
    payload: CorrespondenceCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, payload.organization_id, Permission.CORRESPONDENCE_CREATE)
    try:
        item = create_correspondence(
            db,
            organization_id=context.organization_id,
            created_by_id=user.id,
            letter_type=payload.letter_type,
            subject=payload.subject,
            sender=payload.sender,
            recipient=payload.recipient,
            confidentiality=payload.confidentiality,
            body_summary=payload.body_summary,
        )
        record_audit_event(
            db, organization_id=context.organization_id, actor_user_id=user.id,
            action="correspondence.created", resource_type="correspondence",
            resource_id=str(item.id),
            details={"letter_type": item.letter_type, "letter_year": item.letter_year,
                     "sequence_number": item.sequence_number},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(item)
        return CorrespondenceRead.from_model(item)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[CorrespondenceRead], summary="جست‌وجو و فهرست مکاتبات سازمان")
def list_letters(
    organization_id: UUID,
    status: str | None = None,
    letter_type: str | None = None,
    q: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, organization_id, Permission.CORRESPONDENCE_READ)
    query = select(Correspondence).where(Correspondence.organization_id == context.organization_id, _visibility_clause(context))
    if status:
        if status not in {"registered", "in_progress", "completed", "archived"}:
            raise HTTPException(status_code=422, detail="وضعیت معتبر نیست")
        query = query.where(Correspondence.status == status)
    if letter_type:
        if letter_type not in {"incoming", "outgoing", "internal"}:
            raise HTTPException(status_code=422, detail="نوع مکاتبه معتبر نیست")
        query = query.where(Correspondence.letter_type == letter_type)
    if q:
        query = query.where(or_(Correspondence.subject.ilike(f"%{q}%"),
                                Correspondence.sender.ilike(f"%{q}%"),
                                Correspondence.recipient.ilike(f"%{q}%")))
    items = db.scalars(query.order_by(Correspondence.created_at.desc()).limit(limit).offset(offset)).all()
    return [CorrespondenceRead.from_model(item) for item in items]


@router.get("/inbox", response_model=list[CorrespondenceRead], summary="کارتابل شخصی و واحد سازمانی")
def inbox(
    organization_id: UUID,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, organization_id, Permission.CORRESPONDENCE_READ)
    query = select(Correspondence).where(
        Correspondence.organization_id == context.organization_id,
        _visibility_clause(context),
        or_(Correspondence.assigned_to_user_id == user.id,
            Correspondence.assigned_to_department_id == context.department_id),
        Correspondence.status.in_({"registered", "in_progress"}),
    ).order_by(Correspondence.due_at.asc().nulls_last(), Correspondence.created_at.desc())
    items = db.scalars(query.limit(limit).offset(offset)).all()
    return [CorrespondenceRead.from_model(item) for item in items]


@router.get("/{correspondence_id}", response_model=CorrespondenceRead, summary="نمایش جزئیات نامه")
def get_letter(
    correspondence_id: UUID,
    organization_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, organization_id, Permission.CORRESPONDENCE_READ)
    try:
        item = get_correspondence(db, organization_id=context.organization_id, correspondence_id=correspondence_id)
        _ensure_visible(db, context, item)
    except CorrespondenceNotFound as exc:
        raise HTTPException(status_code=404, detail="نامه یافت نشد") from exc
    return CorrespondenceRead.from_model(item)


@router.post("/{correspondence_id}/route", summary="ارجاع نامه به کاربر یا واحد")
def route_letter(
    correspondence_id: UUID,
    payload: CorrespondenceRouteCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, payload.organization_id, Permission.CORRESPONDENCE_ROUTE)
    try:
        item = get_correspondence(db, organization_id=context.organization_id, correspondence_id=correspondence_id)
        _ensure_visible(db, context, item)
        route = route_correspondence(
            db, item=item, actor_user_id=user.id, actor_department_id=context.department_id,
            target_department_id=payload.target_department_id, target_user_id=payload.target_user_id,
            due_at=payload.due_at, note=payload.note,
        )
        record_audit_event(
            db, organization_id=context.organization_id, actor_user_id=user.id,
            action="correspondence.routed", resource_type="correspondence",
            resource_id=str(item.id),
            details={"route_id": str(route.id), "target_department_id": str(route.to_department_id) if route.to_department_id else None,
                     "target_user_id": str(route.to_user_id) if route.to_user_id else None},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        return {"message": "نامه با موفقیت ارجاع شد", "route_id": str(route.id), "status": item.status}
    except CorrespondenceNotFound as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail="نامه یافت نشد") from exc
    except InvalidRouteTarget as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail="مقصد انتخاب‌شده عضو فعال این سازمان نیست") from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/{correspondence_id}/history", summary="تاریخچه ارجاع نامه")
def correspondence_history(
    correspondence_id: UUID,
    organization_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = _tenant(db, user, organization_id, Permission.CORRESPONDENCE_READ)
    try:
        item = get_correspondence(db, organization_id=context.organization_id, correspondence_id=correspondence_id)
        _ensure_visible(db, context, item)
    except CorrespondenceNotFound as exc:
        raise HTTPException(status_code=404, detail="نامه یافت نشد") from exc
    routes = db.scalars(select(CorrespondenceRoute).where(
        CorrespondenceRoute.organization_id == context.organization_id,
        CorrespondenceRoute.correspondence_id == item.id,
    ).order_by(CorrespondenceRoute.created_at.asc())).all()
    return [{"id": str(r.id), "from_department_id": str(r.from_department_id) if r.from_department_id else None,
             "to_department_id": str(r.to_department_id) if r.to_department_id else None,
             "to_user_id": str(r.to_user_id) if r.to_user_id else None,
             "assigned_by_user_id": str(r.assigned_by_user_id), "due_at": r.due_at,
             "note": r.note, "created_at": r.created_at} for r in routes]


@router.post("/{correspondence_id}/transition", summary="تغییر کنترل‌شده وضعیت نامه")
def transition_letter(
    correspondence_id: UUID,
    payload: CorrespondenceTransition,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    permission = Permission.CORRESPONDENCE_ARCHIVE if payload.target_status == "archived" else Permission.CORRESPONDENCE_READ
    context = _tenant(db, user, payload.organization_id, permission)
    try:
        item = get_correspondence(db, organization_id=context.organization_id, correspondence_id=correspondence_id)
        _ensure_visible(db, context, item)
        if payload.target_status == "completed":
            privileged = context.role in {"owner", "org_admin", "records_manager", "department_head"}
            assigned = item.assigned_to_user_id == user.id or (
                context.department_id is not None
                and item.assigned_to_department_id == context.department_id
            )
            if not (privileged or assigned):
                raise HTTPException(status_code=403, detail="فقط مسئول ارجاع‌شده می‌تواند نامه را مختومه کند")
        elif payload.target_status == "archived":
            if context.role not in {"owner", "org_admin", "records_manager"}:
                raise HTTPException(status_code=403, detail="اجازه بایگانی نامه را ندارید")
        else:
            raise HTTPException(status_code=422, detail="وضعیت مقصد معتبر نیست")
        previous_status = item.status
        transition_correspondence(item=item, target_status=payload.target_status)
        record_audit_event(
            db, organization_id=context.organization_id, actor_user_id=user.id,
            action="correspondence.status_changed", resource_type="correspondence",
            resource_id=str(item.id),
            details={"from": previous_status, "to": item.status},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        return {"message": "وضعیت نامه به‌روزرسانی شد", "status": item.status}
    except CorrespondenceNotFound as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail="نامه یافت نشد") from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception:
        db.rollback()
        raise
