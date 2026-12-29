"""Jobs endpoints: 202 Accepted creation, transactional outbox & Colab manifest bridge."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import Job
from ailats_core.jobs.outbox import (
    GovernanceViolationError,
    ManifestValidationError,
    create_job_with_outbox,
    export_colab_job_manifest,
    import_colab_result_manifest,
)
from ailats_core.provenance.manifest_signer import ManifestSignatureError
from ailats_core.schemas.contracts import (
    JobCreate,
    JobManifestPayload,
    JobRead,
    ResultImportResponse,
    ResultManifestImport,
)
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore
from api_app.dependencies import provide_db, provide_local_store, provide_settings

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
def submit_job(
    payload: JobCreate,
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
) -> Job:
    if settings.is_cloud_batch_only and payload.execution_mode == "local_redis":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Local worker dispatch is disabled in cloud_batch_only mode. "
                "Submit a 'colab_batch' job or run local processing on the Windows workstation."
            ),
        )
    job, _ = create_job_with_outbox(db, payload, stream_name=settings.redis_stream_jobs)
    return job


@router.get("", response_model=list[JobRead])
def list_jobs(
    case_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    db: Session = Depends(provide_db),
) -> list[Job]:
    stmt = select(Job).order_by(Job.created_at.desc())
    if case_id is not None:
        stmt = stmt.where(Job.case_id == case_id)
    if status_filter is not None:
        stmt = stmt.where(Job.status == status_filter)
    return list(db.scalars(stmt).all())


@router.get("/{job_id}", response_model=JobRead)
def get_job(job_id: uuid.UUID, db: Session = Depends(provide_db)) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


@router.post("/{job_id}/export-manifest", response_model=JobManifestPayload)
def export_manifest(
    job_id: uuid.UUID,
    input_artifact_ids: list[uuid.UUID] | None = None,
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
) -> JobManifestPayload:
    try:
        return export_colab_job_manifest(
            db,
            job_id,
            settings=settings,
            input_artifact_ids=input_artifact_ids,
        )
    except GovernanceViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ManifestValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{job_id}/import-result", response_model=ResultImportResponse)
def import_result(
    job_id: uuid.UUID,
    payload: ResultManifestImport,
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
    local_store: LocalArtifactStore = Depends(provide_local_store),
) -> ResultImportResponse:
    try:
        return import_colab_result_manifest(
            db,
            job_id,
            payload,
            settings=settings,
            local_store=local_store,
        )
    except ManifestSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except (ManifestValidationError, ArtifactIntegrityError, FileNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
