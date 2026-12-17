"""Phase 10 FastAPI Endpoints: Reproducible Paired PDF + JSON Case & Experiment Report Exports."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ailats_core.database.models import Case
from ailats_core.reporting.report_generator import (
    build_case_report_payload,
    build_experiment_report_payload,
    render_report_pdf_bytes,
)
from api_app.dependencies import provide_db

router = APIRouter(tags=["reports"])


@router.get("/reports/cases/{case_id}/json")
def export_case_report_json(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> dict[str, Any]:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return build_case_report_payload(db, case)


@router.get("/reports/cases/{case_id}/pdf")
def export_case_report_pdf(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> Response:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    payload = build_case_report_payload(db, case)
    pdf_bytes = render_report_pdf_bytes(payload)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="AI_LATS_Report_{case.case_code}.pdf"',
            "X-Report-SHA256": str(payload["report_sha256"]),
        },
    )


@router.get("/reports/experiments/{exp_code}/json")
def export_experiment_report_json(
    exp_code: str, db: Session = Depends(provide_db)
) -> dict[str, Any]:
    return build_experiment_report_payload(db, exp_code)


@router.get("/reports/experiments/{exp_code}/pdf")
def export_experiment_report_pdf(
    exp_code: str, db: Session = Depends(provide_db)
) -> Response:
    payload = build_experiment_report_payload(db, exp_code)
    pdf_bytes = render_report_pdf_bytes(payload)
    safe_code = exp_code.upper().replace("/", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="AI_LATS_Experiment_{safe_code}_Report.pdf"',
            "X-Report-SHA256": str(payload["report_sha256"]),
        },
    )
