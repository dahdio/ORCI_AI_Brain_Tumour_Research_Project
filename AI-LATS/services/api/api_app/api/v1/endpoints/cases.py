"""Research cases endpoints (subject + examination/timepoint + 5 readiness flags)."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ailats_core.database.models import Case
from ailats_core.schemas.contracts import CaseCreate, CaseRead
from api_app.dependencies import provide_db

router = APIRouter(prefix="/cases", tags=["cases"])


@router.post("", response_model=CaseRead, status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseCreate, db: Session = Depends(provide_db)) -> Case:
    case = Case(**payload.model_dump())
    db.add(case)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc.orig)) from exc
    db.refresh(case)
    return case


@router.get("", response_model=list[CaseRead])
def list_cases(
    subject_id: uuid.UUID | None = None,
    db: Session = Depends(provide_db),
) -> list[Case]:
    stmt = select(Case).order_by(Case.created_at.desc())
    if subject_id is not None:
        stmt = stmt.where(Case.subject_id == subject_id)
    return list(db.scalars(stmt).all())


@router.get("/{case_id}", response_model=CaseRead)
def get_case(case_id: uuid.UUID, db: Session = Depends(provide_db)) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case
