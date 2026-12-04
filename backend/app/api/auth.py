from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import get_db
from app.models import User
from app.schemas.auth import LoginRequest, PasswordResetConfirm, PasswordResetRequest, TokenResponse
from app.security.current_user import get_current_user
from app.security.password_reset import consume_password_reset_token, create_password_reset_token
from app.security.passwords import verify_password
from app.security.rate_limit import increment_bucket
from app.security.sessions import issue_refresh_session, revoke_all_user_sessions, revoke_refresh_session, rotate_refresh_session
from app.security.tokens import create_access_token
from app.services.email import send_password_reset_email

router = APIRouter(prefix="/auth", tags=["احراز هویت"])
_REFRESH_COOKIE = "dabir_refresh"
_REFRESH_COOKIE_PATH = "/api/v1/auth"
_GENERIC_RESET_MESSAGE = "اگر حساب فعالی با این ایمیل وجود داشته باشد، راهنمای بازیابی برای آن ارسال خواهد شد."


def _client_ip(request: Request) -> str:
    # Do not trust X-Forwarded-For unless a trusted proxy layer is configured.
    return request.client.host if request.client else "unknown"


def _require_same_origin(request: Request) -> None:
    settings = get_settings()
    origin = request.headers.get("origin")
    production = settings.environment.lower() in {"production", "prod"}
    if not origin and production:
        raise HTTPException(status_code=403, detail="درخواست مرورگر معتبر نیست")
    if origin:
        expected = urlsplit(settings.frontend_base_url)
        supplied = urlsplit(origin)
        if not expected.scheme or not expected.netloc or (supplied.scheme, supplied.netloc) != (expected.scheme, expected.netloc):
            raise HTTPException(status_code=403, detail="مبدأ درخواست مجاز نیست")


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=_REFRESH_COOKIE,
        value=token,
        max_age=30 * 24 * 60 * 60,
        httponly=True,
        secure=get_settings().environment.lower() in {"production", "prod"},
        samesite="strict",
        path=_REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=_REFRESH_COOKIE,
        httponly=True,
        secure=get_settings().environment.lower() in {"production", "prod"},
        samesite="strict",
        path=_REFRESH_COOKIE_PATH,
    )


@router.post("/login", response_model=TokenResponse, summary="ورود به دبیر")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = str(payload.email).strip().lower()
    ip = _client_ip(request)
    email_attempts = increment_bucket(
        db, scope="login-email", identity=email, window_seconds=900
    )
    ip_attempts = increment_bucket(
        db, scope="login-ip", identity=ip, window_seconds=900
    )
    # Persist counters even when the request is rejected below.
    db.commit()
    if email_attempts > 10 or ip_attempts > 60:
        raise HTTPException(
            status_code=429,
            detail="تعداد تلاش‌ها بیش از حد مجاز است؛ کمی بعد دوباره تلاش کنید",
            headers={"Retry-After": "900"},
        )

    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ایمیل یا رمز عبور صحیح نیست",
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw_refresh, _session = issue_refresh_session(db, user)
    db.commit()
    _set_refresh_cookie(response, raw_refresh)
    return TokenResponse(
        access_token=create_access_token(subject=str(user.id), expires_minutes=15),
        expires_in=15 * 60,
    )


@router.post("/refresh", response_model=TokenResponse, summary="تمدید امن نشست")
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _require_same_origin(request)
    raw_refresh = request.cookies.get(_REFRESH_COOKIE)
    rotated = rotate_refresh_session(db, raw_refresh or "")
    if rotated is None:
        db.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="نشست منقضی یا باطل شده است؛ دوباره وارد شوید")
    user, new_refresh = rotated
    db.commit()
    _set_refresh_cookie(response, new_refresh)
    return TokenResponse(
        access_token=create_access_token(subject=str(user.id), expires_minutes=15),
        expires_in=15 * 60,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="خروج از حساب")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    _require_same_origin(request)
    revoke_refresh_session(db, request.cookies.get(_REFRESH_COOKIE))
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", summary="خروج از همه نشست‌ها")
def logout_all(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    revoked_count = revoke_all_user_sessions(db, user.id)
    db.commit()
    _clear_refresh_cookie(response)
    return {"revoked_sessions": revoked_count}


@router.post("/password-reset/request", status_code=202, summary="درخواست بازیابی رمز عبور")
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    email = str(payload.email).strip().lower()
    ip = _client_ip(request)
    email_attempts = increment_bucket(
        db, scope="reset-email", identity=email, window_seconds=3600
    )
    ip_attempts = increment_bucket(
        db, scope="reset-ip", identity=ip, window_seconds=3600
    )
    db.commit()
    if email_attempts > 3 or ip_attempts > 20:
        raise HTTPException(
            status_code=429,
            detail="تعداد درخواست‌های بازیابی بیش از حد مجاز است",
            headers={"Retry-After": "3600"},
        )

    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    settings = get_settings()
    if user is not None and settings.frontend_base_url:
        raw_token = create_password_reset_token(db, user)
        db.commit()
        reset_url = (
            f"{settings.frontend_base_url.rstrip('/')}/reset-password#"
            f"{urlencode({'token': raw_token})}"
        )
        send_password_reset_email(user.email, reset_url)
    return {"message": _GENERIC_RESET_MESSAGE}


@router.post("/password-reset/confirm", summary="ثبت رمز عبور جدید")
def confirm_password_reset(
    payload: PasswordResetConfirm,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not consume_password_reset_token(db, payload.token, payload.new_password):
        db.commit()
        raise HTTPException(status_code=400, detail="پیوند بازیابی نامعتبر یا منقضی شده است")
    db.commit()
    _clear_refresh_cookie(response)
    return {"message": "رمز عبور با موفقیت تغییر کرد؛ دوباره وارد شوید."}


@router.get("/me", summary="نمایش حساب کاربر واردشده")
def me(user: User = Depends(get_current_user)) -> dict[str, str | bool]:
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_verified": user.is_verified,
    }
