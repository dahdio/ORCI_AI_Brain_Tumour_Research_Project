"""Phase 9 FastAPI Endpoints: Frozen E01-E04 Experiment Manifests, Failure Audit & CLAIM 2024 Summary."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import Experiment
from api_app.dependencies import provide_db

router = APIRouter(tags=["audit"])

AILATS_ROOT = Path(__file__).resolve().parents[6]


class Phase9AuditSummaryResponse(BaseModel):
    frozen_experiments: list[dict[str, Any]]
    official_claim_2024_44items: dict[str, Any] | None
    claim_2024: dict[str, Any] | None
    failure_case_audit: dict[str, Any] | None


@router.get("/audit/phase9-summary", response_model=Phase9AuditSummaryResponse)
def get_phase9_audit_summary(db: Session = Depends(provide_db)) -> Phase9AuditSummaryResponse:
    """Return live PostgreSQL 19 frozen E01-E04 metadata, Official 44-item CLAIM 2024, Internal 19-item readiness & failure audit."""
    exps = list(db.scalars(select(Experiment).order_by(Experiment.code.asc())).all())
    exp_items = [
        {
            "id": str(e.id),
            "code": e.code,
            "name": e.name,
            "status": e.status,
            "git_commit": e.git_commit,
            "split_manifest_sha256": e.split_manifest_sha256,
            "config_jsonb": e.config_jsonb,
        }
        for e in exps
    ]

    official_p = AILATS_ROOT / "experiments" / "audit" / "official_claim_2024_44items.json"
    claim_p = AILATS_ROOT / "experiments" / "audit" / "claim_2024_checklist.json"
    fail_p = AILATS_ROOT / "experiments" / "audit" / "phase9_failure_case_audit.json"

    official_data = json.loads(official_p.read_text(encoding="utf-8")) if official_p.is_file() else None
    claim_data = json.loads(claim_p.read_text(encoding="utf-8")) if claim_p.is_file() else None
    fail_data = json.loads(fail_p.read_text(encoding="utf-8")) if fail_p.is_file() else None

    return Phase9AuditSummaryResponse(
        frozen_experiments=exp_items,
        official_claim_2024_44items=official_data,
        claim_2024=claim_data,
        failure_case_audit=fail_data,
    )
