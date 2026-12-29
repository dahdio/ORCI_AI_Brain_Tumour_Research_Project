"""API v1 router aggregation with Option A authentication guarding all protected routes."""

from fastapi import APIRouter, Depends

from api_app.api.v1.endpoints import (
    adc_btv,
    artifacts,
    audit,
    auth,
    cases,
    comparison,
    datasets,
    health,
    jobs,
    radiotherapy,
    reports,
    segmentation,
    workstation,
)
from api_app.dependencies import require_authenticated_user

api_v1_router = APIRouter(prefix="/api/v1")

# Public routes (minimal liveness check & login/logout; /auth/me validates session itself)
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)

# All research data, artifact streaming, and report endpoints require Option A auth
_protected_deps = [Depends(require_authenticated_user)]
api_v1_router.include_router(datasets.router, dependencies=_protected_deps)
api_v1_router.include_router(cases.router, dependencies=_protected_deps)
api_v1_router.include_router(artifacts.router, dependencies=_protected_deps)
api_v1_router.include_router(jobs.router, dependencies=_protected_deps)
api_v1_router.include_router(adc_btv.router, dependencies=_protected_deps)
api_v1_router.include_router(radiotherapy.router, dependencies=_protected_deps)
api_v1_router.include_router(comparison.router, dependencies=_protected_deps)
api_v1_router.include_router(audit.router, dependencies=_protected_deps)
api_v1_router.include_router(reports.router, dependencies=_protected_deps)
api_v1_router.include_router(segmentation.router, dependencies=_protected_deps)
api_v1_router.include_router(workstation.router, dependencies=_protected_deps)
