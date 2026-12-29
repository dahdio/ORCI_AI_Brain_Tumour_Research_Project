"""FastAPI dependency providers including Option A JWT cookie/Bearer authentication."""

from __future__ import annotations

import uuid
from collections.abc import Generator

from fastapi import Depends, HTTPException, Request, status
from redis import Redis
from sqlalchemy.orm import Session

from ailats_core.auth.security import AuthTokenError, decode_access_token
from ailats_core.config import Settings, get_settings
from ailats_core.database.models import User
from ailats_core.database.session import get_db_session
from ailats_core.storage.artifact_store import LocalArtifactStore
from ailats_core.storage.gdrive_client import GoogleDriveArtifactClient


def provide_settings() -> Settings:
    return get_settings()


def provide_db() -> Generator[Session, None, None]:
    yield from get_db_session()


def provide_redis() -> Generator[Redis | None, None, None]:
    settings = get_settings()
    if settings.is_cloud_batch_only:
        yield None
        return
    client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        yield client
    finally:
        client.close()


def provide_local_store() -> LocalArtifactStore:
    """Provide durable artifact storage without applying view-cache eviction."""
    settings = get_settings()
    return LocalArtifactStore(settings.local_working_dir)


def provide_view_cache_store() -> LocalArtifactStore:
    """Provide the isolated, size-bounded store used only for disposable view cache."""
    settings = get_settings()
    max_bytes = int(settings.view_cache_max_gb * (1024**3))
    return LocalArtifactStore(settings.view_cache_dir, cache_max_bytes=max_bytes)


def provide_gdrive_client() -> GoogleDriveArtifactClient:
    return GoogleDriveArtifactClient(get_settings())


def _extract_token(request: Request, cookie_name: str) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    return None


def require_authenticated_user(
    request: Request,
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
) -> User | None:
    """Enforce invite-only Option A session auth via HTTP-only JWT cookie or Bearer token."""
    if not settings.auth_enabled:
        return None

    token = _extract_token(request, settings.auth_cookie_name)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = decode_access_token(token, secret=settings.auth_secret)
        user_id = uuid.UUID(str(claims["sub"]))
    except (AuthTokenError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired session: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    request.state.user = user
    return user
