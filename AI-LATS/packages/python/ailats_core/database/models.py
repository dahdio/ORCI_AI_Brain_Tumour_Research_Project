"""SQLAlchemy 2.x PostgreSQL 19 schema models for AI-LATS (Phase 2).

Key Architectural Invariants:
1. Dataset -> Subject -> Case strict hierarchy prevents cross-patient or
   cross-timepoint data mixing.
2. Artifacts are separated into `case`-scoped (case_id NOT NULL) and `global`
   (case_id IS NULL, e.g., checkpoints, shared configs).
3. Case-scoped derived entities reference `artifacts` via composite foreign keys
   `(case_id, artifact_id) -> artifacts(case_id, id)` so PostgreSQL itself
   structurally blocks cross-case artifact contamination.
4. Zero medical imaging binaries are stored in PostgreSQL; artifacts hold
   logical storage references (`storage_provider`, `storage_key`,
   `external_file_id`, `sha256`).
5. `jobs` + `job_outbox` provide transactional dispatch with Memurai Redis
   Streams while keeping PostgreSQL as the sole durable source of truth.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ailats_core.database.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# =============================================================================
# 1. COHORT & GOVERNANCE HIERARCHY (datasets -> subjects -> cases)
# =============================================================================


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(
            "access_tier IN ('public_open', 'public_controlled', 'institutional_restricted')",
            name="ck_datasets_access_tier",
        ),
        CheckConstraint(
            "NOT (access_tier = 'institutional_restricted' AND cloud_export_allowed = TRUE)",
            name="ck_datasets_no_cloud_export_restricted",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    doi: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Full dataset governance policy (enforced server-side)
    access_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="public_open")
    license_id: Mapped[str] = mapped_column(String(128), nullable=False)
    usage_policy_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    cloud_export_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allowed_compute_locations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=lambda: ["local_windows"]
    )
    redistribution_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)

    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    subjects: Mapped[list[Subject]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("dataset_id", "external_subject_id", name="uq_subjects_dataset_ext_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_subject_id: Mapped[str] = mapped_column(String(128), nullable=False)
    age_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    sex: Mapped[str | None] = mapped_column(String(32), nullable=True)
    diagnosis: Mapped[str | None] = mapped_column(String(255), nullable=True)
    who_grade: Mapped[str | None] = mapped_column(String(32), nullable=True)
    idh_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    dataset: Mapped[Dataset] = relationship(back_populates="subjects")
    cases: Mapped[list[Case]] = relationship(back_populates="subject", cascade="all, delete-orphan")


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("subject_id", "timepoint_label", name="uq_cases_subject_timepoint"),
        CheckConstraint(
            "treatment_status IN ('treatment_naive', 'post_op', 'recurrent', 'post_treatment', 'unknown')",
            name="ck_cases_treatment_status",
        ),
        CheckConstraint(
            "cohort_inclusion_status IN ('pending', 'included', 'excluded')",
            name="ck_cases_inclusion_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    case_code: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    timepoint_label: Mapped[str] = mapped_column(String(64), nullable=False, default="T0")
    treatment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    cohort_inclusion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    exclusion_reason_code: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Five explicit case-level readiness flags (Rev 2.1.1)
    segmentation_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    adc_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dose_inspection_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rt_reopt_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clinical_plan_reconstruction_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    subject: Mapped[Subject] = relationship(back_populates="cases")


# =============================================================================
# 2. ARTIFACTS, PROVENANCE LINEAGE & ASYNC JOBS / OUTBOX
# =============================================================================


class Artifact(Base):
    """Immutable logical reference to a binary artifact in Drive or local cache."""

    __tablename__ = "artifacts"
    __table_args__ = (
        UniqueConstraint("case_id", "id", name="uq_artifacts_case_id_id"),
        CheckConstraint(
            "(scope = 'case' AND case_id IS NOT NULL) OR (scope = 'global' AND case_id IS NULL)",
            name="ck_artifacts_scope_case_id",
        ),
        CheckConstraint(
            "storage_provider IN ('google_drive', 'local_cache', 'colab_staging')",
            name="ck_artifacts_storage_provider",
        ),
        CheckConstraint(
            "purpose IN ('scientific_source', 'derived_output', 'display_derivative', 'model_checkpoint', 'manifest', 'report')",
            name="ck_artifacts_purpose",
        ),
        CheckConstraint("char_length(sha256) = 64", name="ck_artifacts_sha256_len"),
        Index("ix_artifacts_case_type", "case_id", "artifact_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="case")
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="scientific_source")
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="google_drive")
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    external_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False, default="application/octet-stream")
    is_immutable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL", use_alter=True, name="fk_artifacts_created_by_job"),
        nullable=True,
    )
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ArtifactLineage(Base):
    __tablename__ = "artifact_lineage"
    __table_args__ = (
        UniqueConstraint(
            "parent_artifact_id",
            "child_artifact_id",
            "relationship_type",
            name="uq_artifact_lineage_edge",
        ),
        CheckConstraint("parent_artifact_id <> child_artifact_id", name="ck_artifact_lineage_no_self"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    child_artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False, default="derived_from")
    transform_metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint(
            "code IN ('E01', 'E02', 'E03', 'E04a', 'E04b', 'PILOT', 'TG119')",
            name="ck_experiments_code",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=True
    )
    split_manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    config_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    git_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Job(Base):
    """Authoritative job state for both local Memurai worker and Colab batch runs."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "execution_mode IN ('local_redis', 'colab_batch')",
            name="ck_jobs_execution_mode",
        ),
        CheckConstraint(
            "status IN ('queued', 'awaiting_external_runner', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_jobs_status",
        ),
        Index("ix_jobs_status_mode", "status", "execution_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    experiment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="local_redis")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    progress_pct: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Idempotency, retries, and lease/heartbeat recovery
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Manifest provenance & compute telemetry
    manifest_schema_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    config_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    params_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    compute_environment_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    result_summary_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JobOutbox(Base):
    """Transactional outbox written in the same Postgres tx as `jobs`."""

    __tablename__ = "job_outbox"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'dispatched', 'failed')", name="ck_job_outbox_status"),
        Index("ix_job_outbox_pending", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stream_name: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    redis_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dispatch_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# =============================================================================
# 3. IMAGING SERIES, FILES & DUAL-ADC CALIBRATION
# =============================================================================


class ImagingSeries(Base):
    __tablename__ = "imaging_series"
    __table_args__ = (
        CheckConstraint(
            "modality IN ('T1', 'T1ce', 'T2', 'FLAIR', 'DWI', 'ADC', 'CT', 'RTSTRUCT', 'RTPLAN', 'RTDOSE', 'MASK')",
            name="ck_imaging_series_modality",
        ),
        CheckConstraint(
            "source_format IN ('nifti', 'dicom', 'dicom_rt')",
            name="ck_imaging_series_source_format",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    modality: Mapped[str] = mapped_column(String(32), nullable=False)
    series_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    series_description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_format: Mapped[str] = mapped_column(String(32), nullable=False, default="nifti")
    scanner_metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    qc_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ImageFile(Base):
    __tablename__ = "image_files"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_image_files_case_artifact",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    series_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("imaging_series.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    shape_jsonb: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    spacing_mm_jsonb: Mapped[list[float]] = mapped_column(JSONB, nullable=False)
    orientation_code: Mapped[str] = mapped_column(String(16), nullable=False)
    affine_4x4_jsonb: Mapped[list[list[float]]] = mapped_column(JSONB, nullable=False)
    physical_units: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dtype: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qc_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AdcCalibration(Base):
    __tablename__ = "adc_calibrations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "raw_adc_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_adc_cal_raw_case_artifact",
        ),
        ForeignKeyConstraint(
            ["case_id", "calibrated_adc_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_adc_cal_cal_case_artifact",
        ),
        CheckConstraint(
            "calibration_status IN ('pending', 'verified', 'failed')",
            name="ck_adc_calibrations_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    raw_adc_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calibrated_adc_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    scale_factor: Mapped[float | None] = mapped_column(Float, nullable=True)
    scale_source_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="RESTRICT"), nullable=True
    )
    conversion_method: Mapped[str] = mapped_column(String(128), nullable=False)
    adc_unit: Mapped[str] = mapped_column(String(32), nullable=False, default="mm2/s")
    calibration_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    finite_voxel_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    qc_summary_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


# =============================================================================
# 4. AI MODELS, SEGMENTATIONS, ADC HABITATS & CANDIDATE BTV
# =============================================================================


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_model_versions_name_version"),
        CheckConstraint(
            "architecture IN ('nnunet_v2', 'segresnet', 'dynunet', 'other')",
            name="ck_model_versions_arch",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    architecture: Mapped[str] = mapped_column(String(32), nullable=False)
    framework_versions_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    checkpoint_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="RESTRICT"), nullable=True
    )
    checkpoint_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    channel_order_jsonb: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    label_dictionary_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    git_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    compute_environment_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Segmentation(Base):
    __tablename__ = "segmentations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_segmentations_case_artifact",
        ),
        CheckConstraint(
            "source_type IN ('dataset_reference', 'ai_predicted', 'expert_edited')",
            name="ck_segmentations_source_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_segmentation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("segmentations.id", ondelete="RESTRICT"), nullable=True
    )
    label_dictionary_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unreviewed")
    reviewer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class SegmentationRun(Base):
    __tablename__ = "segmentation_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_versions.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False
    )
    output_segmentation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("segmentations.id", ondelete="RESTRICT"), nullable=False
    )
    metrics_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    qc_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class SegmentationRunInput(Base):
    """Composite junction table guaranteeing every input channel belongs to the same case."""

    __tablename__ = "segmentation_run_inputs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_seg_run_inputs_case_artifact",
        ),
        UniqueConstraint("segmentation_run_id", "channel_index", name="uq_seg_run_inputs_channel"),
    )

    segmentation_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("segmentation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    channel_index: Mapped[int] = mapped_column(Integer, nullable=False)
    modality: Mapped[str] = mapped_column(String(32), nullable=False)


class AdcAnalysis(Base):
    __tablename__ = "adc_analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "calibrated_adc_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_adc_analyses_case_artifact",
        ),
        CheckConstraint(
            "domain_mask_type IN ('whole_tumour', 'tumour_core', 'enhancing_tumour', 'necrosis_excluded_core')",
            name="ck_adc_analyses_domain",
        ),
        CheckConstraint(
            "method IN ('percentile_threshold', 'kmeans')",
            name="ck_adc_analyses_method",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    segmentation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("segmentations.id", ondelete="RESTRICT"), nullable=False
    )
    calibrated_adc_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    domain_mask_type: Mapped[str] = mapped_column(String(32), nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    parameters_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    summary_stats_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class HabitatResult(Base):
    __tablename__ = "habitat_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "mask_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_habitat_results_case_artifact",
        ),
        CheckConstraint(
            "habitat_class IN ('low_adc', 'intermediate_adc', 'high_adc')",
            name="ck_habitat_results_class",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    adc_analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("adc_analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    habitat_class: Mapped[str] = mapped_column(String(32), nullable=False)
    mask_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    voxel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    volume_cm3: Mapped[float] = mapped_column(Float, nullable=False)
    mean_adc_mm2s: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_adc_mm2s: Mapped[float | None] = mapped_column(Float, nullable=True)
    iqr_adc_mm2s: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class BtvResult(Base):
    __tablename__ = "btv_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "pre_filter_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_btv_results_pre_case_artifact",
        ),
        ForeignKeyConstraint(
            ["case_id", "post_filter_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_btv_results_post_case_artifact",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    adc_analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("adc_analyses.id", ondelete="RESTRICT"), nullable=False
    )
    source_segmentation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("segmentations.id", ondelete="RESTRICT"), nullable=False
    )
    derivation_rule: Mapped[str] = mapped_column(String(128), nullable=False)
    pre_filter_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    post_filter_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    pre_filter_volume_cm3: Mapped[float] = mapped_column(Float, nullable=False)
    post_filter_volume_cm3: Mapped[float] = mapped_column(Float, nullable=False)
    connected_components_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    containment_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence_label: Mapped[str] = mapped_column(
        String(64), nullable=False, default="candidate_low_adc_imaging_btv"
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


# =============================================================================
# 5. RADIOTHERAPY STUDIES, PLANS, DOSE & EVALUATION RESULTS
# =============================================================================


class RtStudy(Base):
    __tablename__ = "rt_studies"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "planning_ct_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_rt_studies_ct_case_artifact",
        ),
        ForeignKeyConstraint(
            ["case_id", "rtstruct_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_rt_studies_rtstruct_case_artifact",
        ),
        ForeignKeyConstraint(
            ["case_id", "clinical_rtdose_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_rt_studies_rtdose_case_artifact",
        ),
        CheckConstraint(
            "track IN ('e04a_matched', 'e04b_synthetic_stress', 'tg119_smoke')",
            name="ck_rt_studies_track",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    track: Mapped[str] = mapped_column(String(32), nullable=False, default="e04a_matched")
    planning_ct_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    rtstruct_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    clinical_rtdose_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    registration_transform_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="RESTRICT"), nullable=True
    )
    eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RtPlan(Base):
    __tablename__ = "rt_plans"
    __table_args__ = (
        CheckConstraint(
            "plan_type IN ('clinical_reference_rtdose', 'matrad_conventional_plan_a', 'matrad_adc_sib_plan_b')",
            name="ck_rt_plans_type",
        ),
        CheckConstraint(
            "feasibility_status IN ('pending', 'feasible', 'limited', 'infeasible_oar_violation')",
            name="ck_rt_plans_feasibility",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    rt_study_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rt_studies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    btv_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("btv_results.id", ondelete="RESTRICT"), nullable=True
    )
    plan_type: Mapped[str] = mapped_column(String(32), nullable=False)
    engine_name: Mapped[str] = mapped_column(String(64), nullable=False, default="matRad")
    engine_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v3.2.3")
    prescription_gy: Mapped[float] = mapped_column(Float, nullable=False)
    boost_gy: Mapped[float | None] = mapped_column(Float, nullable=True)
    fractions: Mapped[int] = mapped_column(Integer, nullable=False)
    dose_grid_mm_jsonb: Mapped[list[float]] = mapped_column(JSONB, nullable=False, default=lambda: [3.0, 3.0, 3.0])
    beam_config_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    constraints_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    feasibility_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class DoseResult(Base):
    __tablename__ = "dose_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "dose_grid_artifact_id"],
            ["artifacts.case_id", "artifacts.id"],
            ondelete="RESTRICT",
            name="fk_dose_results_case_artifact",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    rt_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rt_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dose_grid_artifact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    dvh_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    target_metrics_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    oar_constraints_status_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    tcp_estimates_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    ntcp_estimates_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    slicerrt_cross_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (
        CheckConstraint(
            "reference_standard IN ('dataset_anatomical_mask', 'inter_method_agreement', 'paired_in_silico_plan', 'expert_reviewed', 'software_unit_test')",
            name="ck_evaluation_results_ref_std",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    experiment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    metric_group: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_standard: Mapped[str] = mapped_column(String(64), nullable=False)
    metrics_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


# =============================================================================
# 6. INVITE-ONLY AUTHENTICATION (Option A: PostgreSQL Users + JWT Cookie/Bearer)
# =============================================================================


class User(Base):
    """Invite-only researcher / supervisor account stored in PostgreSQL."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'researcher', 'reviewer')",
            name="ck_users_role",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="researcher")
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
