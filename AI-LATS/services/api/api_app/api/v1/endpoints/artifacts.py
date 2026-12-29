"""Artifact metadata & authenticated SHA-256-verified HTTP Range streaming endpoints."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ailats_core.database.models import Artifact
from ailats_core.schemas.contracts import ArtifactCreate, ArtifactRead
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore
from ailats_core.storage.gdrive_client import (
    GoogleDriveArtifactClient,
    GoogleDriveNotConfiguredError,
)
from api_app.dependencies import (
    provide_db,
    provide_gdrive_client,
    provide_local_store,
    provide_view_cache_store,
)

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.post("", response_model=ArtifactRead, status_code=status.HTTP_201_CREATED)
def register_artifact(payload: ArtifactCreate, db: Session = Depends(provide_db)) -> Artifact:
    if payload.scope == "case" and payload.case_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="case-scoped artifacts require case_id",
        )
    if payload.scope == "global" and payload.case_id is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="global artifacts must not specify case_id",
        )
    art = Artifact(**payload.model_dump(), is_immutable=True)
    db.add(art)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc.orig)) from exc
    db.refresh(art)
    return art


@router.get("", response_model=list[ArtifactRead])
def list_artifacts(
    case_id: uuid.UUID | None = None,
    scope: str | None = None,
    db: Session = Depends(provide_db),
) -> list[Artifact]:
    stmt = select(Artifact).order_by(Artifact.created_at.desc())
    if case_id is not None:
        stmt = stmt.where(Artifact.case_id == case_id)
    if scope is not None:
        stmt = stmt.where(Artifact.scope == scope)
    return list(db.scalars(stmt).all())


@router.get("/{artifact_id}", response_model=ArtifactRead)
def get_artifact(artifact_id: uuid.UUID, db: Session = Depends(provide_db)) -> Artifact:
    art = db.get(Artifact, artifact_id)
    if art is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")
    return art


@router.get("/{artifact_id}/download")
def download_artifact(
    artifact_id: uuid.UUID,
    request: Request,
    db: Session = Depends(provide_db),
    local_store: LocalArtifactStore = Depends(provide_local_store),
    view_cache_store: LocalArtifactStore = Depends(provide_view_cache_store),
    gdrive_client: GoogleDriveArtifactClient = Depends(provide_gdrive_client),
) -> FileResponse:
    """Serve verified binary artifact with HTTP Range support (Starlette FileResponse).

    Resolution order (Render 512 MB RAM & ephemeral-disk safe):
    1. Bounded LRU `view_cache_store` (fast cache hit on Render & local)
    2. Durable `local_store` (fast hit on local Windows workstation)
    3. On cache miss, stream directly from Google Drive by verified `external_file_id`
       into the bounded LRU `view_cache_store` with SHA-256 verification.
    """
    art = db.get(Artifact, artifact_id)
    if art is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")

    local_path = None
    try:
        try:
            local_path = view_cache_store.verify_file(art.storage_key, art.sha256)
        except FileNotFoundError:
            try:
                local_path = local_store.verify_file(art.storage_key, art.sha256)
            except FileNotFoundError:
                if art.storage_provider == "google_drive" and art.external_file_id:
                    try:
                        local_path = gdrive_client.download_by_file_id(
                            external_file_id=art.external_file_id,
                            dest_store=view_cache_store,
                            storage_key=art.storage_key,
                            expected_sha256=art.sha256,
                        )
                    except GoogleDriveNotConfiguredError as exc:
                        raise HTTPException(
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
                        ) from exc
                else:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Artifact binary not available locally or on Drive: {art.storage_key}",
                    )
    except ArtifactIntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    return FileResponse(
        path=local_path,
        media_type=art.mime_type,
        filename=local_path.name,
        headers={
            "X-Artifact-ID": str(art.id),
            "X-Artifact-SHA256": art.sha256,
            "Accept-Ranges": "bytes",
        },
    )
