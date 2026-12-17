"""Phase 5 API endpoints: Model Registry, Experiments (E01/E02) & Versioned Segmentation Review."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import (
    Artifact,
    Case,
    EvaluationResult,
    Experiment,
    ModelVersion,
    Segmentation,
    SegmentationRun,
    SegmentationRunInput,
)
from api_app.dependencies import provide_db

router = APIRouter(tags=["segmentation"])


class ModelVersionItem(BaseModel):
    id: uuid.UUID
    name: str
    version_tag: str
    architecture: str
    framework: str
    status: str
    checkpoint_artifact_id: uuid.UUID | None = None
    checkpoint_sha256: str | None = None
    checkpoint_size_bytes: int | None = None
    input_channels: list[str]
    label_dictionary: dict[str, Any]
    training_config: dict[str, Any]
    compute_environment: dict[str, Any]
    validation_metrics: dict[str, Any]
    created_at: datetime


class ExperimentEvalSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    status: str
    split_manifest_artifact_id: uuid.UUID | None = None
    config_jsonb: dict[str, Any]
    evaluation_count: int
    evaluations: list[dict[str, Any]]
    created_at: datetime


class CaseSegmentationItem(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    artifact_id: uuid.UUID
    source_type: str
    parent_segmentation_id: uuid.UUID | None = None
    label_dictionary: dict[str, Any]
    review_status: str
    reviewer_id: str | None = None
    version_number: int
    sha256: str
    size_bytes: int
    download_url: str
    created_at: datetime
    model_version: dict[str, Any] | None = None
    run_metrics: dict[str, Any] | None = None
    input_channels: list[dict[str, Any]] = Field(default_factory=list)


class SegmentationReviewRequest(BaseModel):
    review_status: Literal["unreviewed", "approved", "flagged", "rejected"]
    reviewer_id: str = Field(min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


class SegmentationEditVersionRequest(BaseModel):
    reviewer_id: str = Field(min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/models", response_model=list[ModelVersionItem])
def list_model_versions(db: Session = Depends(provide_db)) -> list[ModelVersionItem]:
    models = list(db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc())).all())
    out: list[ModelVersionItem] = []
    for mv in models:
        ckpt = db.get(Artifact, mv.checkpoint_artifact_id) if mv.checkpoint_artifact_id else None
        fw = dict(mv.framework_versions_jsonb or {})
        fw_label = ", ".join(f"{k}=={v}" for k, v in fw.items()) if fw else "pinned"
        env = dict(mv.compute_environment_jsonb or {})
        out.append(
            ModelVersionItem(
                id=mv.id,
                name=mv.name,
                version_tag=mv.version,
                architecture=mv.architecture,
                framework=fw_label,
                status="evaluated",
                checkpoint_artifact_id=mv.checkpoint_artifact_id,
                checkpoint_sha256=mv.checkpoint_sha256 or (ckpt.sha256 if ckpt else None),
                checkpoint_size_bytes=ckpt.size_bytes if ckpt else None,
                input_channels=list(mv.channel_order_jsonb or []),
                label_dictionary=dict(mv.label_dictionary_jsonb or {}),
                training_config=dict(env.get("training_config", {})),
                compute_environment=env,
                validation_metrics=dict(env.get("validation_metrics", {})),
                created_at=mv.created_at,
            )
        )
    return out


@router.get("/experiments", response_model=list[ExperimentEvalSummary])
def list_experiments(db: Session = Depends(provide_db)) -> list[ExperimentEvalSummary]:
    exps = list(db.scalars(select(Experiment).order_by(Experiment.code.asc())).all())
    out: list[ExperimentEvalSummary] = []
    for exp in exps:
        eval_rows = list(
            db.execute(
                select(EvaluationResult, Case.case_code)
                .outerjoin(Case, EvaluationResult.case_id == Case.id)
                .where(EvaluationResult.experiment_id == exp.id)
                .order_by(EvaluationResult.created_at.desc())
            ).all()
        )
        evals = [
            {
                "id": str(ev.id),
                "case_id": str(ev.case_id) if ev.case_id else None,
                "case_code": cc,
                "metric_group": ev.metric_group,
                "metrics": ev.metrics_jsonb,
                "created_at": ev.created_at.isoformat(),
            }
            for ev, cc in eval_rows
        ]
        out.append(
            ExperimentEvalSummary(
                id=exp.id,
                code=exp.code,
                name=exp.name,
                description=exp.description,
                status=exp.status,
                split_manifest_artifact_id=None,
                config_jsonb={
                    **dict(exp.config_jsonb or {}),
                    "split_manifest_sha256": exp.split_manifest_sha256,
                },
                evaluation_count=len(evals),
                evaluations=evals,
                created_at=exp.created_at,
            )
        )
    return out


@router.get("/cases/{case_id}/segmentations", response_model=list[CaseSegmentationItem])
def list_case_segmentations(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> list[CaseSegmentationItem]:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    rows = list(
        db.execute(
            select(Segmentation, Artifact)
            .join(Artifact, Segmentation.artifact_id == Artifact.id)
            .where(Segmentation.case_id == case_id)
            .order_by(Segmentation.created_at.desc())
        ).all()
    )

    items: list[CaseSegmentationItem] = []
    for seg, art in rows:
        run = db.scalar(
            select(SegmentationRun).where(SegmentationRun.output_segmentation_id == seg.id)
        )
        mv_dict: dict[str, Any] | None = None
        run_metrics: dict[str, Any] | None = None
        in_channels: list[dict[str, Any]] = []

        if run is not None:
            run_metrics = dict(run.metrics_jsonb or {})
            mv = db.get(ModelVersion, run.model_version_id)
            if mv is not None:
                ckpt = db.get(Artifact, mv.checkpoint_artifact_id) if mv.checkpoint_artifact_id else None
                mv_dict = {
                    "id": str(mv.id),
                    "name": mv.name,
                    "version_tag": mv.version,
                    "architecture": mv.architecture,
                    "framework": ", ".join(
                        f"{k}=={v}" for k, v in (mv.framework_versions_jsonb or {}).items()
                    ),
                    "checkpoint_sha256": mv.checkpoint_sha256 or (ckpt.sha256 if ckpt else None),
                    "input_channels": mv.channel_order_jsonb,
                    "compute_environment": mv.compute_environment_jsonb,
                }
            inputs = list(
                db.scalars(
                    select(SegmentationRunInput)
                    .where(SegmentationRunInput.segmentation_run_id == run.id)
                    .order_by(SegmentationRunInput.channel_index.asc())
                ).all()
            )
            in_channels = [
                {
                    "channel_index": inp.channel_index,
                    "modality": inp.modality,
                    "artifact_id": str(inp.artifact_id),
                }
                for inp in inputs
            ]

        items.append(
            CaseSegmentationItem(
                id=seg.id,
                case_id=seg.case_id,
                artifact_id=seg.artifact_id,
                source_type=seg.source_type,
                parent_segmentation_id=seg.parent_segmentation_id,
                label_dictionary=dict(seg.label_dictionary_jsonb or {}),
                review_status=seg.review_status,
                reviewer_id=seg.reviewer_id,
                version_number=seg.version_number,
                sha256=art.sha256,
                size_bytes=art.size_bytes,
                download_url=f"/api/v1/artifacts/{art.id}/download",
                created_at=seg.created_at,
                model_version=mv_dict,
                run_metrics=run_metrics,
                input_channels=in_channels,
            )
        )
    return items


@router.post(
    "/cases/{case_id}/segmentations/{segmentation_id}/review",
    response_model=CaseSegmentationItem,
)
def review_case_segmentation(
    case_id: uuid.UUID,
    segmentation_id: uuid.UUID,
    payload: SegmentationReviewRequest,
    db: Session = Depends(provide_db),
) -> CaseSegmentationItem:
    seg = db.get(Segmentation, segmentation_id)
    if seg is None or seg.case_id != case_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Segmentation not found for case"
        )
    seg.review_status = payload.review_status
    seg.reviewer_id = payload.reviewer_id

    # Record review audit note on the case's metadata log (never mutating immutable artifact rows)
    case = db.get(Case, case_id)
    if case is not None:
        log = list(case.metadata_jsonb.get("segmentation_review_log", []))
        log.append(
            {
                "segmentation_id": str(seg.id),
                "review_status": payload.review_status,
                "reviewer_id": payload.reviewer_id,
                "notes": payload.notes,
            }
        )
        case.metadata_jsonb = {**case.metadata_jsonb, "segmentation_review_log": log}

    db.commit()
    all_segs = list_case_segmentations(case_id, db)
    return next(s for s in all_segs if s.id == seg.id)


@router.post(
    "/cases/{case_id}/segmentations/{segmentation_id}/create-edited-version",
    response_model=CaseSegmentationItem,
    status_code=status.HTTP_201_CREATED,
)
def create_edited_segmentation_version(
    case_id: uuid.UUID,
    segmentation_id: uuid.UUID,
    payload: SegmentationEditVersionRequest,
    db: Session = Depends(provide_db),
) -> CaseSegmentationItem:
    """Create a new versioned `expert_edited` Segmentation pointing to its immutable parent."""
    parent = db.get(Segmentation, segmentation_id)
    if parent is None or parent.case_id != case_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Parent segmentation not found"
        )
    new_seg = Segmentation(
        case_id=case_id,
        artifact_id=parent.artifact_id,
        source_type="expert_edited",
        parent_segmentation_id=parent.id,
        label_dictionary_jsonb=dict(parent.label_dictionary_jsonb or {}),
        review_status="approved",
        reviewer_id=payload.reviewer_id,
        version_number=parent.version_number + 1,
    )
    db.add(new_seg)
    db.commit()
    db.refresh(new_seg)

    all_segs = list_case_segmentations(case_id, db)
    return next(s for s in all_segs if s.id == new_seg.id)
