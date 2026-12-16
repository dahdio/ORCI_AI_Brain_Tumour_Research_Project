"""Datasets and Subjects endpoints with governance policy enforcement."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ailats_core.database.models import Dataset, Subject
from ailats_core.schemas.contracts import (
    DatasetCreate,
    DatasetRead,
    SubjectCreate,
    SubjectRead,
)
from api_app.dependencies import provide_db

router = APIRouter(tags=["datasets"])


@router.post("/datasets", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
def create_dataset(payload: DatasetCreate, db: Session = Depends(provide_db)) -> Dataset:
    if payload.access_tier == "institutional_restricted" and payload.cloud_export_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="institutional_restricted datasets cannot set cloud_export_allowed=true",
        )
    ds = Dataset(**payload.model_dump())
    db.add(ds)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc.orig)) from exc
    db.refresh(ds)
    return ds


@router.get("/datasets", response_model=list[DatasetRead])
def list_datasets(db: Session = Depends(provide_db)) -> list[Dataset]:
    return list(db.scalars(select(Dataset).order_by(Dataset.created_at.desc())).all())


@router.post("/subjects", response_model=SubjectRead, status_code=status.HTTP_201_CREATED)
def create_subject(payload: SubjectCreate, db: Session = Depends(provide_db)) -> Subject:
    subj = Subject(**payload.model_dump())
    db.add(subj)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc.orig)) from exc
    db.refresh(subj)
    return subj


@router.get("/subjects", response_model=list[SubjectRead])
def list_subjects(
    dataset_id: uuid.UUID | None = None,
    db: Session = Depends(provide_db),
) -> list[Subject]:
    stmt = select(Subject).order_by(Subject.created_at.desc())
    if dataset_id is not None:
        stmt = stmt.where(Subject.dataset_id == dataset_id)
    return list(db.scalars(stmt).all())
