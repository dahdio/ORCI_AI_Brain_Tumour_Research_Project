"""Transactional Outbox, Redis Streams Dispatch, Recovery & Colab Manifest Bridge."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    Job,
    JobOutbox,
    Subject,
)
from ailats_core.provenance.checksums import sha256_json
from ailats_core.provenance.manifest_signer import (
    ManifestSignatureError,
    sign_manifest,
    verify_manifest_signature,
)
from ailats_core.schemas.contracts import (
    JobCreate,
    JobManifestPayload,
    ManifestArtifactRef,
    ResultImportResponse,
    ResultManifestImport,
)
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore


class GovernanceViolationError(PermissionError):
    """Raised when a dataset's governance policy prohibits cloud export."""


class ManifestValidationError(ValueError):
    """Raised when an imported Colab result manifest fails integrity or state checks."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def create_job_with_outbox(
    session: Session,
    req: JobCreate,
    *,
    stream_name: str,
) -> tuple[Job, bool]:
    """Create a Job (and JobOutbox row for local_redis) atomically in one Postgres tx.

    Returns (job, created_new). If `idempotency_key` already exists, returns the
    existing job idempotently without duplicating outbox rows.
    """
    idem_key = req.idempotency_key or f"{req.job_type}:{uuid.uuid4()}"
    existing = session.scalar(select(Job).where(Job.idempotency_key == idem_key))
    if existing is not None:
        return existing, False

    initial_status = (
        "queued" if req.execution_mode == "local_redis" else "awaiting_external_runner"
    )
    config_hash = sha256_json(
        {
            "job_type": req.job_type,
            "case_id": str(req.case_id) if req.case_id else None,
            "params": req.params_jsonb,
        }
    )
    job = Job(
        case_id=req.case_id,
        experiment_id=req.experiment_id,
        job_type=req.job_type,
        execution_mode=req.execution_mode,
        status=initial_status,
        stage="created",
        idempotency_key=idem_key,
        max_attempts=req.max_attempts,
        config_hash=config_hash,
        params_jsonb=req.params_jsonb,
    )
    session.add(job)
    session.flush()  # allocate job.id within the same transaction

    if req.execution_mode == "local_redis":
        outbox = JobOutbox(
            job_id=job.id,
            stream_name=stream_name,
            payload_jsonb={
                "job_id": str(job.id),
                "job_type": job.job_type,
                "attempt_number": job.attempt_number,
                "idempotency_key": job.idempotency_key,
            },
            status="pending",
        )
        session.add(outbox)

    session.commit()
    session.refresh(job)
    return job, True


def dispatch_pending_outbox(
    session: Session,
    redis_client: Redis,
    *,
    batch_size: int = 25,
) -> int:
    """Publish pending PostgreSQL outbox events to Memurai Redis Streams via XADD."""
    pending = session.scalars(
        select(JobOutbox)
        .where(JobOutbox.status == "pending")
        .order_by(JobOutbox.created_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    ).all()

    dispatched_count = 0
    for event in pending:
        event.dispatch_attempts += 1
        fields = {k: str(v) for k, v in event.payload_jsonb.items()}
        fields["outbox_id"] = str(event.id)
        msg_id = redis_client.xadd(event.stream_name, fields)
        event.redis_message_id = str(msg_id)
        event.status = "dispatched"
        event.dispatched_at = _utcnow()
        dispatched_count += 1

    if dispatched_count:
        session.commit()
    return dispatched_count


def reconcile_unfinished_local_jobs(
    session: Session,
    *,
    stream_name: str,
    stale_queued_seconds: int = 15,
) -> int:
    """Re-enqueue local_redis jobs whose lease expired or whose Memurai message vanished.

    Guarantees PostgreSQL remains the durable source of truth across Memurai restarts
    or abrupt worker crashes.
    """
    now = _utcnow()
    requeued = 0

    # 1. Reclaim running jobs whose worker lease has expired
    expired_running = session.scalars(
        select(Job).where(
            Job.execution_mode == "local_redis",
            Job.status == "running",
            Job.lease_expires_at.is_not(None),
            Job.lease_expires_at < now,
        )
    ).all()

    for job in expired_running:
        if job.attempt_number >= job.max_attempts:
            job.status = "failed"
            job.stage = "lease_expired_terminal"
            job.error_code = "MAX_ATTEMPTS_EXCEEDED"
            job.error_detail = (
                f"Worker lease expired on attempt {job.attempt_number}/{job.max_attempts}"
            )
            job.completed_at = now
        else:
            job.attempt_number += 1
            job.status = "queued"
            job.stage = "requeued_after_lease_expiry"
            job.worker_id = None
            job.lease_expires_at = None
            session.add(
                JobOutbox(
                    job_id=job.id,
                    stream_name=stream_name,
                    payload_jsonb={
                        "job_id": str(job.id),
                        "job_type": job.job_type,
                        "attempt_number": job.attempt_number,
                        "idempotency_key": job.idempotency_key,
                        "reconciled": "lease_expired",
                    },
                    status="pending",
                )
            )
            requeued += 1

    # 2. Re-publish queued jobs that have no pending outbox event and have sat idle
    cutoff = now - timedelta(seconds=stale_queued_seconds)
    queued_jobs = session.scalars(
        select(Job).where(
            Job.execution_mode == "local_redis",
            Job.status == "queued",
            Job.created_at <= cutoff,
        )
    ).all()

    for job in queued_jobs:
        has_pending = session.scalar(
            select(JobOutbox.id).where(
                JobOutbox.job_id == job.id,
                JobOutbox.status == "pending",
            )
        )
        if has_pending is None:
            session.add(
                JobOutbox(
                    job_id=job.id,
                    stream_name=stream_name,
                    payload_jsonb={
                        "job_id": str(job.id),
                        "job_type": job.job_type,
                        "attempt_number": job.attempt_number,
                        "idempotency_key": job.idempotency_key,
                        "reconciled": "missing_stream_message",
                    },
                    status="pending",
                )
            )
            requeued += 1

    if expired_running or requeued:
        session.commit()
    return requeued


def _resolve_case_dataset_policy(session: Session, case_id: uuid.UUID | None) -> Dataset | None:
    if case_id is None:
        return None
    stmt = (
        select(Dataset)
        .join(Subject, Subject.dataset_id == Dataset.id)
        .join(Case, Case.subject_id == Subject.id)
        .where(Case.id == case_id)
    )
    return session.scalar(stmt)


def export_colab_job_manifest(
    session: Session,
    job_id: uuid.UUID,
    *,
    settings: Settings,
    input_artifact_ids: list[uuid.UUID] | None = None,
) -> JobManifestPayload:
    """Build & HMAC-sign a canonical job_manifest.json for Google Colab batch compute.

    Enforces server-side dataset governance: institutional_restricted or
    cloud_export_allowed=False datasets are hard-blocked.
    """
    job = session.get(Job, job_id)
    if job is None:
        raise ManifestValidationError(f"Job {job_id} not found")
    if job.execution_mode != "colab_batch":
        raise ManifestValidationError(
            f"Job {job_id} has execution_mode='{job.execution_mode}'; only 'colab_batch' jobs export manifests"
        )

    dataset = _resolve_case_dataset_policy(session, job.case_id)
    policy_snapshot: dict[str, Any] = {
        "access_tier": "unspecified",
        "cloud_export_allowed": True,
        "allowed_compute_locations": ["colab_gpu", "colab_cpu"],
    }
    if dataset is not None:
        if dataset.access_tier == "institutional_restricted" or not dataset.cloud_export_allowed:
            raise GovernanceViolationError(
                f"Cloud export blocked by dataset governance policy: dataset='{dataset.name}', "
                f"access_tier='{dataset.access_tier}', cloud_export_allowed={dataset.cloud_export_allowed}"
            )
        policy_snapshot = {
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            "dataset_version": dataset.version,
            "access_tier": dataset.access_tier,
            "license_id": dataset.license_id,
            "policy_version": dataset.policy_version,
            "cloud_export_allowed": dataset.cloud_export_allowed,
            "allowed_compute_locations": dataset.allowed_compute_locations,
        }

    # Resolve input artifacts (must belong to same case or be global)
    resolved_inputs: list[ManifestArtifactRef] = []
    parent_ids: list[uuid.UUID] = []
    requested_ids = input_artifact_ids or [
        uuid.UUID(x) for x in job.params_jsonb.get("input_artifact_ids", [])
    ]
    for art_id in requested_ids:
        art = session.get(Artifact, art_id)
        if art is None:
            raise ManifestValidationError(f"Input artifact {art_id} not found")
        if art.scope == "case" and job.case_id is not None and art.case_id != job.case_id:
            raise ManifestValidationError(
                f"Cross-case artifact rejected: artifact {art.id} belongs to case {art.case_id}, not {job.case_id}"
            )
        parent_ids.append(art.id)
        resolved_inputs.append(
            ManifestArtifactRef(
                artifact_id=art.id,
                artifact_type=art.artifact_type,
                purpose=art.purpose,  # type: ignore[arg-type]
                scope=art.scope,  # type: ignore[arg-type]
                storage_provider=art.storage_provider,  # type: ignore[arg-type]
                storage_key=art.storage_key,
                external_file_id=art.external_file_id,
                sha256=art.sha256,
                size_bytes=art.size_bytes,
                mime_type=art.mime_type,
                metadata_jsonb=art.metadata_jsonb,
            )
        )

    unsigned = {
        "manifest_schema_version": "1.0.0",
        "job_id": str(job.id),
        "case_id": str(job.case_id) if job.case_id else None,
        "job_type": job.job_type,
        "idempotency_key": job.idempotency_key,
        "attempt_number": job.attempt_number,
        "config_hash": job.config_hash or sha256_json(job.params_jsonb),
        "dataset_access_policy": policy_snapshot,
        "parent_artifact_ids": [str(pid) for pid in parent_ids],
        "inputs": [item.model_dump(mode="json") for item in resolved_inputs],
        "params": job.params_jsonb,
        "exported_at_utc": _utcnow().isoformat(),
    }
    signed = sign_manifest(
        unsigned,
        key_id=settings.manifest_hmac_key_id,
        secret=settings.manifest_hmac_secret,
    )

    job.manifest_schema_version = "1.0.0"
    job.manifest_sha256 = sha256_json(signed)
    job.stage = "manifest_exported"
    session.commit()

    return JobManifestPayload.model_validate(signed)


def import_colab_result_manifest(
    session: Session,
    job_id: uuid.UUID,
    manifest: ResultManifestImport,
    *,
    settings: Settings,
    local_store: LocalArtifactStore | None = None,
) -> ResultImportResponse:
    """Verify HMAC signature, SHA-256 outputs & idempotency, then register artifacts & lineage."""
    if manifest.job_id != job_id:
        raise ManifestValidationError(
            f"Path job_id {job_id} does not match manifest job_id {manifest.job_id}"
        )

    # 1. Verify HMAC signature before touching database state
    verify_manifest_signature(
        manifest.model_dump(mode="json"),
        expected_key_id=settings.manifest_hmac_key_id,
        secret=settings.manifest_hmac_secret,
    )

    job = session.get(Job, job_id)
    if job is None:
        raise ManifestValidationError(f"Job {job_id} not found")
    if job.execution_mode != "colab_batch":
        raise ManifestValidationError(f"Job {job_id} is not a colab_batch job")
    if manifest.idempotency_key != job.idempotency_key:
        raise ManifestValidationError("Manifest idempotency_key mismatch")
    if job.config_hash and manifest.config_hash != job.config_hash:
        raise ManifestValidationError("Manifest config_hash mismatch")

    # 2. Idempotent replay handling
    if job.status == "completed":
        existing_arts = session.scalars(
            select(Artifact.id).where(Artifact.created_by_job_id == job.id)
        ).all()
        if manifest.attempt_number == job.attempt_number:
            return ResultImportResponse(
                job_id=job.id,
                status="completed",
                idempotent_replay=True,
                registered_artifact_ids=list(existing_arts),
                lineage_edges_created=0,
            )
        raise ManifestValidationError(
            f"Job {job.id} already completed on attempt {job.attempt_number}; "
            f"rejecting conflicting attempt {manifest.attempt_number}"
        )

    if manifest.status == "failed":
        job.status = "failed"
        job.stage = "colab_failed"
        job.compute_environment_jsonb = manifest.compute_environment
        job.error_code = manifest.error_code or "COLAB_EXECUTION_FAILED"
        job.error_detail = manifest.error_detail
        job.completed_at = _utcnow()
        session.commit()
        return ResultImportResponse(job_id=job.id, status="failed", idempotent_replay=False)

    # 3. Verify output file checksums locally when storage_provider == 'local_cache'
    store = local_store or LocalArtifactStore(settings.local_working_dir)
    for out in manifest.outputs:
        if out.storage_provider == "local_cache":
            store.verify_file(out.storage_key, out.sha256)

    # 4. Register immutable outputs & artifact_lineage atomically
    registered_ids: list[uuid.UUID] = []
    lineage_count = 0

    for out in manifest.outputs:
        art_case_id = job.case_id if out.scope == "case" else None
        if out.scope == "case" and art_case_id is None:
            raise ManifestValidationError(
                f"Output '{out.artifact_type}' declared scope='case' but job {job.id} has no case_id"
            )
        art = Artifact(
            scope=out.scope,
            case_id=art_case_id,
            artifact_type=out.artifact_type,
            purpose=out.purpose,
            storage_provider=out.storage_provider,
            storage_key=out.storage_key,
            external_file_id=out.external_file_id,
            sha256=out.sha256,
            size_bytes=out.size_bytes,
            mime_type=out.mime_type,
            is_immutable=True,
            created_by_job_id=job.id,
            metadata_jsonb=out.metadata_jsonb,
        )
        session.add(art)
        session.flush()
        registered_ids.append(art.id)

        for parent_id in manifest.parent_artifact_ids:
            parent = session.get(Artifact, parent_id)
            if parent is None:
                raise ManifestValidationError(f"Parent artifact {parent_id} not found")
            if parent.scope == "case" and art_case_id is not None and parent.case_id != art_case_id:
                raise ManifestValidationError(
                    f"Cross-case lineage blocked: parent {parent.id} belongs to {parent.case_id}"
                )
            session.add(
                ArtifactLineage(
                    parent_artifact_id=parent.id,
                    child_artifact_id=art.id,
                    case_id=art_case_id,
                    relationship_type=out.relationship_type,
                    transform_metadata_jsonb={
                        "job_id": str(job.id),
                        "job_type": job.job_type,
                        "attempt_number": manifest.attempt_number,
                    },
                )
            )
            lineage_count += 1

    job.status = "completed"
    job.stage = "result_imported"
    job.progress_pct = 100
    job.attempt_number = manifest.attempt_number
    job.compute_environment_jsonb = manifest.compute_environment
    job.result_summary_jsonb = manifest.result_summary
    job.completed_at = _utcnow()
    session.commit()

    return ResultImportResponse(
        job_id=job.id,
        status="completed",
        idempotent_replay=False,
        registered_artifact_ids=registered_ids,
        lineage_edges_created=lineage_count,
    )
