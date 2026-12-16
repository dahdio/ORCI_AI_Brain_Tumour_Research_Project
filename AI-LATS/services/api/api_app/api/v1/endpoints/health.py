"""Health check endpoint verifying live PostgreSQL 19 and Memurai 4.3.2 connectivity."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from ailats_core.schemas.contracts import HealthResponse
from api_app.dependencies import provide_db, provide_redis

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
def health_check(
    db: Session = Depends(provide_db),
    redis_client: Redis = Depends(provide_redis),
) -> HealthResponse:
    pg_status = "ok"
    memurai_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pg_status = f"error: {type(exc).__name__}"

    try:
        if not redis_client.ping():
            memurai_status = "error: ping_false"
    except Exception as exc:
        memurai_status = f"error: {type(exc).__name__}"

    overall = "ok" if pg_status == "ok" and memurai_status == "ok" else "degraded"
    return HealthResponse(status=overall, postgres=pg_status, memurai=memurai_status)
