"""Pydantic v2 request, response, and Colab manifest contracts for AI-LATS."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


AccessTier = Literal["public_open", "public_controlled", "institutional_restricted"]
TreatmentStatus = Literal["treatment_naive", "post_op", "recurrent", "post_treatment", "unknown"]
InclusionStatus = Literal["pending", "included", "excluded"]
ArtifactScope = Literal["case", "global"]
ArtifactPurpose = Literal[
    "scientific_source",
    "derived_output",
    "display_derivative",
    "model_checkpoint",
    "manifest",
    "report",
]
StorageProvider = Literal["google_drive", "local_cache", "colab_staging"]
ExecutionMode = Literal["local_redis", "colab_batch"]
JobStatus = Literal[
    "queued",
    "awaiting_external_runner",
    "running",
    "completed",
    "failed",
    "cancelled",
]


# --- Health ---


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    postgres: str
    memurai: str
    execution_mode: str = "local_memurai"
    research_disclaimer: str = (
        "Research Prototype / In-Silico Simulation - Not for Clinical Treatment Decisions"
    )


# --- Invite-Only Auth (Option A) ---


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    user: UserRead
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


# --- Datasets ---


class DatasetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    version: str = Field(min_length=1, max_length=64)
    doi: str | None = None
    access_tier: AccessTier = "public_open"
    license_id: str = Field(min_length=1, max_length=128)
    usage_policy_url: str | None = None
    policy_version: str = "v1"
    cloud_export_allowed: bool = False
    allowed_compute_locations: list[str] = Field(default_factory=lambda: ["local_windows"])
    redistribution_allowed: bool = False
    approval_reference: str | None = None
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class DatasetRead(DatasetCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


# --- Subjects & Cases ---


class SubjectCreate(BaseModel):
    dataset_id: uuid.UUID
    external_subject_id: str = Field(min_length=1, max_length=128)
    age_years: float | None = None
    sex: str | None = None
    diagnosis: str | None = None
    who_grade: str | None = None
    idh_status: str | None = None
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class SubjectRead(SubjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class CaseCreate(BaseModel):
    subject_id: uuid.UUID
    case_code: str = Field(min_length=2, max_length=128)
    timepoint_label: str = Field(default="T0", min_length=1, max_length=64)
    treatment_status: TreatmentStatus = "unknown"
    cohort_inclusion_status: InclusionStatus = "pending"
    exclusion_reason_code: str | None = None
    segmentation_ready: bool = False
    adc_ready: bool = False
    dose_inspection_ready: bool = False
    rt_reopt_ready: bool = False
    clinical_plan_reconstruction_ready: bool = False
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class CaseRead(CaseCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


# --- Artifacts ---


class ArtifactCreate(BaseModel):
    scope: ArtifactScope = "case"
    case_id: uuid.UUID | None = None
    artifact_type: str = Field(min_length=1, max_length=64)
    purpose: ArtifactPurpose = "scientific_source"
    storage_provider: StorageProvider = "google_drive"
    storage_key: str = Field(min_length=1)
    external_file_id: str | None = None
    sha256: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(ge=0, default=0)
    mime_type: str = "application/octet-stream"
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class ArtifactRead(ArtifactCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    is_immutable: bool
    created_by_job_id: uuid.UUID | None = None
    created_at: datetime


# --- Jobs & Colab Manifest Bridge ---


class JobCreate(BaseModel):
    case_id: uuid.UUID | None = None
    experiment_id: uuid.UUID | None = None
    job_type: str = Field(min_length=1, max_length=64)
    execution_mode: ExecutionMode = "local_redis"
    idempotency_key: str | None = None
    max_attempts: int = Field(default=3, ge=1, le=10)
    params_jsonb: dict[str, Any] = Field(default_factory=dict)


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID | None = None
    experiment_id: uuid.UUID | None = None
    job_type: str
    execution_mode: ExecutionMode
    status: JobStatus
    stage: str | None = None
    progress_pct: int | None = None
    idempotency_key: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None = None
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    manifest_schema_version: str | None = None
    manifest_sha256: str | None = None
    config_hash: str | None = None
    params_jsonb: dict[str, Any]
    compute_environment_jsonb: dict[str, Any]
    result_summary_jsonb: dict[str, Any]
    error_code: str | None = None
    error_detail: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ManifestArtifactRef(BaseModel):
    artifact_id: uuid.UUID | None = None
    artifact_type: str
    purpose: ArtifactPurpose = "derived_output"
    scope: ArtifactScope = "case"
    storage_provider: StorageProvider = "local_cache"
    storage_key: str
    external_file_id: str | None = None
    sha256: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(ge=0, default=0)
    mime_type: str = "application/octet-stream"
    relationship_type: str = "derived_from"
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class JobManifestPayload(BaseModel):
    manifest_schema_version: str = "1.0.0"
    job_id: uuid.UUID
    case_id: uuid.UUID | None = None
    job_type: str
    idempotency_key: str
    attempt_number: int
    config_hash: str
    dataset_access_policy: dict[str, Any]
    parent_artifact_ids: list[uuid.UUID] = Field(default_factory=list)
    inputs: list[ManifestArtifactRef] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    exported_at_utc: str
    hmac_key_id: str
    hmac_signature: str


class ResultManifestImport(BaseModel):
    manifest_schema_version: str = "1.0.0"
    job_id: uuid.UUID
    idempotency_key: str
    attempt_number: int
    status: Literal["completed", "failed"] = "completed"
    config_hash: str
    parent_artifact_ids: list[uuid.UUID] = Field(default_factory=list)
    input_sha256_map: dict[str, str] = Field(default_factory=dict)
    outputs: list[ManifestArtifactRef] = Field(default_factory=list)
    compute_environment: dict[str, Any] = Field(default_factory=dict)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_detail: str | None = None
    completed_at_utc: str
    hmac_key_id: str
    hmac_signature: str


class ResultImportResponse(BaseModel):
    job_id: uuid.UUID
    status: JobStatus
    idempotent_replay: bool = False
    registered_artifact_ids: list[uuid.UUID] = Field(default_factory=list)
    lineage_edges_created: int = 0
