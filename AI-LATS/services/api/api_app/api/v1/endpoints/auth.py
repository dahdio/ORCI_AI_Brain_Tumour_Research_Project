"""Option A Invite-Only Authentication Endpoints (PostgreSQL users + HTTP-only JWT cookie)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ailats_core.auth.security import create_access_token, verify_password
from ailats_core.config import Settings
from ailats_core.database.models import User
from ailats_core.schemas.contracts import LoginRequest, LoginResponse, UserRead
from api_app.dependencies import provide_db, provide_settings, require_authenticated_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
) -> LoginResponse:
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email_norm))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    ttl_seconds = max(1, int(settings.auth_token_ttl_hours * 3600))
    token = create_access_token(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        secret=settings.auth_secret,
        ttl_hours=settings.auth_token_ttl_hours,
    )

    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        max_age=ttl_seconds,
        path="/",
    )

    return LoginResponse(
        user=UserRead.model_validate(user),
        access_token=token,
        expires_in_seconds=ttl_seconds,
    )


@router.post("/logout")
def logout(
    response: Response,
    settings: Settings = Depends(provide_settings),
) -> dict[str, str]:
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserRead)
def get_current_user(
    user: User | None = Depends(require_authenticated_user),
) -> UserRead:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return UserRead.model_validate(user)
