from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.security.current_user import get_current_user
from app.security.passwords import verify_password
from app.security.tokens import create_access_token

router = APIRouter(prefix="/auth", tags=["احراز هویت"])


@router.post("/login", response_model=TokenResponse, summary="ورود به دبیر")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    # Keep the same response for unknown users and incorrect passwords.
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ایمیل یا رمز عبور صحیح نیست",
            headers={"WWW-Authenticate": "Bearer"},
        )
    expires_in = 15 * 60
    return TokenResponse(
        access_token=create_access_token(subject=str(user.id), expires_minutes=15),
        expires_in=expires_in,
    )


@router.get("/me", summary="نمایش حساب کاربر واردشده")
def me(user: User = Depends(get_current_user)) -> dict[str, str | bool]:
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "is_verified": user.is_verified}
