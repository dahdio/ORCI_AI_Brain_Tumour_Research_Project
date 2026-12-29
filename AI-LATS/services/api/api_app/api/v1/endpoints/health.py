"""Health check endpoint verifying PostgreSQL and optional Memurai/Redis connectivity."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.schemas.contracts import HealthResponse
from api_app.dependencies import provide_db, provide_redis, provide_settings

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
def health_check(
    db: Session = Depends(provide_db),
    redis_client: Redis | None = Depends(provide_redis),
    settings: Settings = Depends(provide_settings),
) -> HealthResponse:
    pg_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pg_status = f"error: {type(exc).__name__}"

    if settings.is_cloud_batch_only or redis_client is None:
        memurai_status = "disabled_cloud_batch_mode"
        overall = "ok" if pg_status == "ok" else "degraded"
    else:
        memurai_status = "ok"
        try:
            if not redis_client.ping():
                memurai_status = "error: ping_false"
        except Exception as exc:
            memurai_status = f"error: {type(exc).__name__}"
        overall = "ok" if pg_status == "ok" and memurai_status == "ok" else "degraded"

    return HealthResponse(
        status=overall,
        postgres=pg_status,
        memurai=memurai_status,
        execution_mode=settings.execution_mode,
    )
