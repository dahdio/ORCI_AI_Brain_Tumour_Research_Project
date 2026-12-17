"""API v1 router aggregation."""

from fastapi import APIRouter

from api_app.api.v1.endpoints import (
    adc_btv,
    artifacts,
    audit,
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

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(datasets.router)
api_v1_router.include_router(cases.router)
api_v1_router.include_router(artifacts.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(adc_btv.router)
api_v1_router.include_router(radiotherapy.router)
api_v1_router.include_router(comparison.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(segmentation.router)
api_v1_router.include_router(workstation.router)
