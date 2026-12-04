from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import get_db
from app.models import Department, Membership, Organization, User
from app.schemas.invitations import InvitationAcceptExisting, InvitationAcceptNew, InvitationCreate
from app.security.current_user import get_current_user
from app.security.permissions import Permission, Role
from app.security.tenant import TenantAccessDenied, authorize_tenant_action, resolve_tenant_context
from app.services.audit import record_audit_event
from app.services.email import send_invitation_email
from app.services.invitations import (
    InvitationEmailAlreadyRegistered,
    InvitationInvalid,
    InvitationMembershipExists,
    accept_invitation_existing_user,
    accept_invitation_new_user,
    create_invitation,
)

router = APIRouter(tags=["دعوت و عضویت سازمانی"])

_BASIC_INVITABLE_ROLES = {
    Role.EMPLOYEE,
    Role.DEPARTMENT_HEAD,
    Role.RECORDS_MANAGER,
    Role.AUDITOR,
}


@router.post(
    "/organizations/{organization_id}/invitations",
    status_code=status.HTTP_202_ACCEPTED,
    summary="دعوت کارمند به سازمان",
)
def invite_member(
    organization_id: str,
    payload: InvitationCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    from uuid import UUID

    try:
        org_uuid = UUID(organization_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="سازمان یافت نشد") from exc

    try:
        context = resolve_tenant_context(db, user_id=user.id, organization_id=org_uuid)
        authorize_tenant_action(context, Permission.MEMBERS_MANAGE)
    except TenantAccessDenied as exc:
        raise HTTPException(status_code=404, detail="سازمان یافت نشد") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    try:
        requested_role = Role(payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="نقش انتخاب‌شده معتبر نیست") from exc

    if requested_role == Role.OWNER or (
        context.role != Role.OWNER and requested_role not in _BASIC_INVITABLE_ROLES
    ):
        raise HTTPException(status_code=403, detail="اجازه واگذاری این نقش را ندارید")

    organization = db.get(Organization, org_uuid)
    if organization is None:
        raise HTTPException(status_code=404, detail="سازمان یافت نشد")

    email = str(payload.email).strip().lower()
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        existing_membership = db.scalar(
            select(Membership).where(
                Membership.organization_id == org_uuid,
                Membership.user_id == existing_user.id,
            )
        )
        if existing_membership is not None and existing_membership.is_active:
            raise HTTPException(status_code=409, detail="این کاربر هم‌اکنون عضو فعال سازمان است")

    if payload.department_id is not None:
        department = db.scalar(
            select(Department).where(
                Department.id == payload.department_id,
                Department.organization_id == org_uuid,
                Department.is_active.is_(True),
            )
        )
        if department is None:
            raise HTTPException(status_code=422, detail="واحد سازمانی انتخاب‌شده معتبر نیست")

    raw_token, invitation = create_invitation(
        db,
        organization_id=org_uuid,
        email=email,
        role=requested_role.value,
        department_id=payload.department_id,
        invited_by_user_id=user.id,
    )
    record_audit_event(
        db,
        organization_id=org_uuid,
        actor_user_id=user.id,
        action="invitation.created",
        resource_type="organization_invitation",
        resource_id=str(invitation.id),
        details={"role": requested_role.value},
    )
    db.commit()

    settings = get_settings()
    if settings.frontend_base_url:
        invitation_url = (
            f"{settings.frontend_base_url.rstrip('/')}/accept-invitation#"
            f"{urlencode({'token': raw_token})}"
        )
        send_invitation_email(email, invitation_url, organization.name)

    return {"message": "دعوت ثبت شد؛ در صورت پیکربندی ایمیل، پیوند پذیرش ارسال می‌شود."}


@router.post("/invitations/accept", status_code=201, summary="پذیرش دعوت و ایجاد حساب")
def accept_new_invitation(
    payload: InvitationAcceptNew,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    try:
        user = accept_invitation_new_user(
            db,
            raw_token=payload.token,
            full_name=payload.full_name,
            password=payload.password,
        )
    except InvitationEmailAlreadyRegistered as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="برای این ایمیل حساب وجود دارد؛ ابتدا وارد حساب خود شوید و دعوت را با مسیر پذیرش کاربر موجود تأیید کنید.",
        ) from exc
    except InvitationInvalid as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="دعوت نامعتبر، منقضی یا قبلاً استفاده شده است") from exc

    membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
    record_audit_event(
        db,
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="invitation.accepted",
        resource_type="membership",
        resource_id=str(membership.id),
        details={"role": membership.role},
    )
    db.commit()
    return {"user_id": str(user.id), "email": user.email, "message": "دعوت پذیرفته شد؛ اکنون وارد شوید."}


@router.post("/invitations/accept-existing", summary="پذیرش دعوت با حساب موجود")
def accept_existing_invitation(
    payload: InvitationAcceptExisting,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    try:
        membership = accept_invitation_existing_user(db, raw_token=payload.token, user=user)
    except InvitationMembershipExists as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="عضویت این کاربر از قبل ثبت شده است") from exc
    except InvitationInvalid as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="دعوت نامعتبر، منقضی یا متعلق به این حساب نیست") from exc

    record_audit_event(
        db,
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="invitation.accepted",
        resource_type="membership",
        resource_id=str(membership.id),
        details={"role": membership.role},
    )
    db.commit()
    return {"message": "دعوت با موفقیت پذیرفته شد", "organization_id": str(membership.organization_id)}
