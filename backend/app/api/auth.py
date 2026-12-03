from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import get_db
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.security.current_user import get_current_user
from app.security.passwords import verify_password
from app.security.sessions import issue_refresh_session, revoke_refresh_session, rotate_refresh_session
from app.security.tokens import create_access_token

router = APIRouter(prefix="/auth", tags=["احراز هویت"])
_REFRESH_COOKIE = "dabir_refresh"
_REFRESH_COOKIE_PATH = "/api/v1/auth"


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
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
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
    from app.security.sessions import revoke_all_user_sessions

    revoked_count = revoke_all_user_sessions(db, user.id)
    db.commit()
    _clear_refresh_cookie(response)
    return {"revoked_sessions": revoked_count}


@router.get("/me", summary="نمایش حساب کاربر واردشده")
def me(user: User = Depends(get_current_user)) -> dict[str, str | bool]:
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_verified": user.is_verified,
    }
