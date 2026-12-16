"""Phase 2 Live Exit-Gate Integration Tests against Native PostgreSQL 19 & Memurai 4.3.2.

Validates every Phase 2 requirement end-to-end:
1. /api/v1/health reports live PostgreSQL 19 & Memurai connectivity + research disclaimer header.
2. PostgreSQL schema invariants:
   - Composite FK `(case_id, artifact_id)` blocks cross-case artifact contamination.
   - Global vs. case artifact scope CHECK constraint.
   - PL/pgSQL immutability trigger (`trg_artifacts_immutable`) blocks `sha256`/`storage_key` edits.
   - Governance guard blocks `institutional_restricted` datasets from cloud export at API & DB level.
3. Local Redis Streams + Transactional Outbox end-to-end execution:
   - `POST /api/v1/jobs` (`202 Accepted`) + idempotency key deduplication.
   - `LocalStreamsWorker` dispatches outbox -> `XADD` -> `XREADGROUP` -> lease/heartbeat ->
     commits immutable artifact & `completed` state BEFORE `XACK` (`XPENDING` == 0).
   - `GET /api/v1/artifacts/{id}/download` supports SHA-256 verification and HTTP Range (`206`).
4. Crash & Reconcile recovery test:
   - Deterministic retry (`fail_once_then_succeed`) succeeds on attempt 2.
   - Simulated worker crash (expired lease) + vanished Memurai stream (simulated restart)
     reconciles from PostgreSQL truth and completes cleanly.
5. Authenticated Colab Manifest Bridge roundtrip:
   - `POST /api/v1/jobs/{id}/export-manifest` signs canonical `job_manifest.json` (and blocks restricted datasets).
   - Tampered HMAC -> `401`; tampered output SHA-256 -> `400`.
   - Valid signed `result_manifest.json` -> registers immutable output + `artifact_lineage` +
     `compute_environment_jsonb` + marks job `completed`.
   - Replaying the same manifest returns `idempotent_replay=True` with zero duplicate artifacts;
     conflicting attempt number is rejected (`400`).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, InternalError, ProgrammingError
from sqlalchemy.orm import Session

from ailats_core.config import Settings, get_settings
from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    Job,
    JobOutbox,
    Segmentation,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.provenance.checksums import sha256_bytes
from ailats_core.provenance.manifest_signer import sign_manifest, verify_manifest_signature
from ailats_core.schemas.contracts import ResultManifestImport
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.dependencies import provide_local_store, provide_settings
from api_app.main import app
from worker_app.main import LocalStreamsWorker


@pytest.fixture()
def isolated_env(tmp_path: Path) -> Iterator[dict]:
    """Create isolated Redis stream/group & local cache dir while using live PostgreSQL 19 & Memurai."""
    run_tag = uuid.uuid4().hex[:10]
    stream_name = f"ailats:test:jobs:{run_tag}"
    consumer_group = f"ailats-test-workers-{run_tag}"

    base = get_settings()
    test_settings = base.model_copy(
        update={
            "redis_stream_jobs": stream_name,
            "redis_consumer_group": consumer_group,
            "local_working_dir": tmp_path / "local_store",
            "manifest_hmac_key_id": f"test-key-{run_tag}",
            "manifest_hmac_secret": f"test-secret-{run_tag}-hmac",
        }
    )
    store = LocalArtifactStore(test_settings.local_working_dir, cache_max_bytes=50 * 1024 * 1024)
    redis_client = Redis.from_url(test_settings.redis_url, decode_responses=True)
    session_factory = get_session_factory()

    app.dependency_overrides[provide_settings] = lambda: test_settings
    app.dependency_overrides[provide_local_store] = lambda: store

    created_dataset_ids: list[uuid.UUID] = []
    created_job_ids: list[uuid.UUID] = []
    created_artifact_ids: list[uuid.UUID] = []

    try:
        yield {
            "run_tag": run_tag,
            "settings": test_settings,
            "store": store,
            "redis": redis_client,
            "session_factory": session_factory,
            "client": TestClient(app),
            "created_dataset_ids": created_dataset_ids,
            "created_job_ids": created_job_ids,
            "created_artifact_ids": created_artifact_ids,
        }
    finally:
        app.dependency_overrides.clear()
        try:
            redis_client.delete(stream_name)
        finally:
            redis_client.close()

        # Clean up test records from ailats_dev so dev DB stays tidy
        with session_factory() as session:
            for job_id in created_job_ids:
                session.execute(
                    text("DELETE FROM artifact_lineage WHERE child_artifact_id IN (SELECT id FROM artifacts WHERE created_by_job_id = :jid) OR parent_artifact_id IN (SELECT id FROM artifacts WHERE created_by_job_id = :jid)"),
                    {"jid": job_id},
                )
                session.execute(
                    text("DELETE FROM artifacts WHERE created_by_job_id = :jid"),
                    {"jid": job_id},
                )
                session.execute(text("DELETE FROM job_outbox WHERE job_id = :jid"), {"jid": job_id})
                session.execute(text("DELETE FROM jobs WHERE id = :jid"), {"jid": job_id})
            for art_id in created_artifact_ids:
                session.execute(
                    text("DELETE FROM artifact_lineage WHERE parent_artifact_id = :aid OR child_artifact_id = :aid"),
                    {"aid": art_id},
                )
                session.execute(text("DELETE FROM artifacts WHERE id = :aid"), {"aid": art_id})
            for ds_id in created_dataset_ids:
                # Delete in strict child-to-parent order (schema enforces ON DELETE RESTRICT)
                case_subq = (
                    "SELECT c.id FROM cases c "
                    "JOIN subjects s ON c.subject_id = s.id WHERE s.dataset_id = :dsid"
                )
                session.execute(
                    text(f"DELETE FROM artifact_lineage WHERE case_id IN ({case_subq})"),
                    {"dsid": ds_id},
                )
                session.execute(
                    text(f"DELETE FROM segmentations WHERE case_id IN ({case_subq})"),
                    {"dsid": ds_id},
                )
                session.execute(
                    text(f"DELETE FROM artifacts WHERE case_id IN ({case_subq})"),
                    {"dsid": ds_id},
                )
                session.execute(
                    text(f"DELETE FROM jobs WHERE case_id IN ({case_subq})"),
                    {"dsid": ds_id},
                )
                session.execute(
                    text(f"DELETE FROM cases WHERE id IN ({case_subq})"),
                    {"dsid": ds_id},
                )
                session.execute(
                    text("DELETE FROM subjects WHERE dataset_id = :dsid"),
                    {"dsid": ds_id},
                )
                session.execute(text("DELETE FROM datasets WHERE id = :dsid"), {"dsid": ds_id})
            session.commit()


def _create_dataset_subject_case(
    client: TestClient,
    created_dataset_ids: list[uuid.UUID],
    *,
    tag: str,
    access_tier: str = "public_open",
    cloud_export_allowed: bool = True,
    case_suffix: str = "C01",
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    ds_resp = client.post(
        "/api/v1/datasets",
        json={
            "name": f"TEST-DS-{tag}-{case_suffix}",
            "version": "v1.0",
            "access_tier": access_tier,
            "license_id": "CC-BY-4.0" if access_tier == "public_open" else "ORCI-IRB-RESTRICTED",
            "cloud_export_allowed": cloud_export_allowed,
            "allowed_compute_locations": (
                ["local_windows", "colab_gpu", "colab_cpu"]
                if cloud_export_allowed
                else ["local_windows"]
            ),
        },
    )
    assert ds_resp.status_code == 201, ds_resp.text
    ds_id = uuid.UUID(ds_resp.json()["id"])
    created_dataset_ids.append(ds_id)

    subj_resp = client.post(
        "/api/v1/subjects",
        json={
            "dataset_id": str(ds_id),
            "external_subject_id": f"SUBJ-{tag}-{case_suffix}",
            "diagnosis": "Glioblastoma",
        },
    )
    assert subj_resp.status_code == 201, subj_resp.text
    subj_id = uuid.UUID(subj_resp.json()["id"])

    case_resp = client.post(
        "/api/v1/cases",
        json={
            "subject_id": str(subj_id),
            "case_code": f"CASE-{tag}-{case_suffix}",
            "timepoint_label": "T0",
            "treatment_status": "treatment_naive",
            "cohort_inclusion_status": "included",
            "segmentation_ready": True,
            "adc_ready": True,
        },
    )
    assert case_resp.status_code == 201, case_resp.text
    case_id = uuid.UUID(case_resp.json()["id"])
    return ds_id, subj_id, case_id


def test_health_endpoint_live_postgres_and_memurai(isolated_env: dict) -> None:
    client: TestClient = isolated_env["client"]
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["postgres"] == "ok"
    assert body["memurai"] == "ok"
    assert "Not for Clinical" in body["research_disclaimer"]
    assert resp.headers.get("X-Request-ID")
    assert "Not for Clinical" in resp.headers.get("X-AI-LATS-Notice", "")


def test_postgresql_schema_invariants_composite_fk_scope_immutability_and_governance(
    isolated_env: dict,
) -> None:
    client: TestClient = isolated_env["client"]
    session_factory = isolated_env["session_factory"]
    tag = isolated_env["run_tag"]

    # 1. Governance guard at API level: institutional_restricted + cloud_export_allowed=True -> 403
    bad_ds = client.post(
        "/api/v1/datasets",
        json={
            "name": f"ORCI-BAD-{tag}",
            "version": "v1",
            "access_tier": "institutional_restricted",
            "license_id": "ORCI-IRB",
            "cloud_export_allowed": True,
        },
    )
    assert bad_ds.status_code == 403

    # Create two separate cases (Case A and Case B)
    _, _, case_a = _create_dataset_subject_case(
        client, isolated_env["created_dataset_ids"], tag=tag, case_suffix="A"
    )
    _, _, case_b = _create_dataset_subject_case(
        client, isolated_env["created_dataset_ids"], tag=tag, case_suffix="B"
    )

    # Register an artifact scoped to Case B
    art_b_resp = client.post(
        "/api/v1/artifacts",
        json={
            "scope": "case",
            "case_id": str(case_b),
            "artifact_type": "adc_volume",
            "purpose": "scientific_source",
            "storage_provider": "google_drive",
            "storage_key": f"AI-LATS/test/{tag}/case_b_adc.nii.gz",
            "sha256": sha256_bytes(b"case-b-adc"),
            "size_bytes": 10,
        },
    )
    assert art_b_resp.status_code == 201, art_b_resp.text
    art_b_id = uuid.UUID(art_b_resp.json()["id"])

    # 2. Global vs. case scope validation (API 422 and DB CHECK)
    bad_global = client.post(
        "/api/v1/artifacts",
        json={
            "scope": "global",
            "case_id": str(case_a),
            "artifact_type": "model_ckpt",
            "purpose": "model_checkpoint",
            "storage_provider": "google_drive",
            "storage_key": f"AI-LATS/test/{tag}/bad_global.pt",
            "sha256": sha256_bytes(b"ckpt"),
            "size_bytes": 4,
        },
    )
    assert bad_global.status_code == 422

    # 3. Composite FK `(case_id, artifact_id)` blocks linking Case B's artifact into Case A
    with session_factory() as session:
        session.add(
            Segmentation(
                case_id=case_a,
                artifact_id=art_b_id,
                source_type="ai_predicted",
            )
        )
        with pytest.raises(IntegrityError) as exc_info:
            session.commit()
        session.rollback()
        assert "fk_segmentations_case_artifact" in str(exc_info.value)

    # 4. Immutability trigger blocks modifying sha256 or storage_key on immutable artifacts
    with session_factory() as session:
        with pytest.raises((InternalError, ProgrammingError, IntegrityError)) as exc_info:
            session.execute(
                text("UPDATE artifacts SET sha256 = :new_hash WHERE id = :aid"),
                {"new_hash": "f" * 64, "aid": art_b_id},
            )
            session.commit()
        session.rollback()
        assert "AI-LATS immutability violation" in str(exc_info.value)

    # 5. DB-level governance CHECK constraint blocks institutional_restricted + cloud_export_allowed=True
    with session_factory() as session:
        session.add(
            Dataset(
                name=f"ORCI-DB-CHECK-{tag}",
                version="v1",
                access_tier="institutional_restricted",
                license_id="ORCI-IRB",
                cloud_export_allowed=True,
                allowed_compute_locations=["local_windows"],
            )
        )
        with pytest.raises(IntegrityError) as exc_info:
            session.commit()
        session.rollback()
        assert "ck_datasets_no_cloud_export_restricted" in str(exc_info.value)


def test_local_redis_streams_worker_end_to_end_and_range_download(isolated_env: dict) -> None:
    client: TestClient = isolated_env["client"]
    settings: Settings = isolated_env["settings"]
    store: LocalArtifactStore = isolated_env["store"]
    redis_client: Redis = isolated_env["redis"]
    session_factory = isolated_env["session_factory"]
    tag = isolated_env["run_tag"]

    _, _, case_id = _create_dataset_subject_case(
        client, isolated_env["created_dataset_ids"], tag=tag, case_suffix="LOCAL"
    )

    idem_key = f"phase2-local-echo-{tag}"
    resp1 = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(case_id),
            "job_type": "noop_echo",
            "execution_mode": "local_redis",
            "idempotency_key": idem_key,
            "params_jsonb": {"message": "hello-ailats-phase2", "tag": tag},
        },
    )
    assert resp1.status_code == 202, resp1.text
    job1 = resp1.json()
    job_id = uuid.UUID(job1["id"])
    isolated_env["created_job_ids"].append(job_id)
    assert job1["status"] == "queued"

    # Duplicate submission with same idempotency_key returns same job without duplicating outbox
    resp2 = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(case_id),
            "job_type": "noop_echo",
            "execution_mode": "local_redis",
            "idempotency_key": idem_key,
            "params_jsonb": {"message": "hello-ailats-phase2", "tag": tag},
        },
    )
    assert resp2.status_code == 202
    assert resp2.json()["id"] == job1["id"]

    with session_factory() as session:
        outbox_rows = session.scalars(select(JobOutbox).where(JobOutbox.job_id == job_id)).all()
        assert len(outbox_rows) == 1
        assert outbox_rows[0].status == "pending"

    # Execute via LocalStreamsWorker against live Memurai + PostgreSQL
    worker = LocalStreamsWorker(
        settings=settings,
        session_factory=session_factory,
        redis_client=redis_client,
        local_store=store,
        worker_id=f"test-worker-{tag}",
    )
    processed = worker.poll_once(block_ms=200, count=5)
    assert processed == 1

    # Verify PostgreSQL job completed & Memurai XPENDING == 0
    job_resp = client.get(f"/api/v1/jobs/{job_id}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "completed"
    assert job_data["progress_pct"] == 100
    assert job_data["worker_id"] == f"test-worker-{tag}"
    artifact_id = job_data["result_summary_jsonb"]["artifact_id"]
    expected_sha256 = job_data["result_summary_jsonb"]["sha256"]

    pending_summary = redis_client.xpending(settings.redis_stream_jobs, settings.redis_consumer_group)
    assert pending_summary["pending"] == 0

    # Verify authenticated SHA-256 download + HTTP Range (206 Partial Content)
    full_dl = client.get(f"/api/v1/artifacts/{artifact_id}/download")
    assert full_dl.status_code == 200
    assert full_dl.headers["X-Artifact-SHA256"] == expected_sha256
    assert full_dl.headers["Accept-Ranges"] == "bytes"
    assert sha256_bytes(full_dl.content) == expected_sha256

    partial_dl = client.get(
        f"/api/v1/artifacts/{artifact_id}/download",
        headers={"Range": "bytes=0-15"},
    )
    assert partial_dl.status_code == 206
    assert len(partial_dl.content) == 16
    assert partial_dl.content == full_dl.content[:16]


def test_local_worker_retry_and_crash_reconcile_recovery(isolated_env: dict) -> None:
    client: TestClient = isolated_env["client"]
    settings: Settings = isolated_env["settings"]
    store: LocalArtifactStore = isolated_env["store"]
    redis_client: Redis = isolated_env["redis"]
    session_factory = isolated_env["session_factory"]
    tag = isolated_env["run_tag"]

    _, _, case_id = _create_dataset_subject_case(
        client, isolated_env["created_dataset_ids"], tag=tag, case_suffix="RECOVERY"
    )
    worker = LocalStreamsWorker(
        settings=settings,
        session_factory=session_factory,
        redis_client=redis_client,
        local_store=store,
        worker_id=f"recovery-worker-{tag}",
    )

    # Part A: Deterministic transient failure -> retry -> succeeds on attempt 2
    retry_resp = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(case_id),
            "job_type": "fail_once_then_succeed",
            "execution_mode": "local_redis",
            "idempotency_key": f"retry-test-{tag}",
            "max_attempts": 3,
            "params_jsonb": {"retry_check": True},
        },
    )
    assert retry_resp.status_code == 202
    retry_job_id = uuid.UUID(retry_resp.json()["id"])
    isolated_env["created_job_ids"].append(retry_job_id)

    assert worker.poll_once(block_ms=200, count=5) == 1  # Attempt 1 fails & enqueues retry
    mid = client.get(f"/api/v1/jobs/{retry_job_id}").json()
    assert mid["status"] == "queued"
    assert mid["attempt_number"] == 2
    assert mid["stage"] == "retry_scheduled"

    assert worker.poll_once(block_ms=200, count=5) == 1  # Attempt 2 succeeds
    done = client.get(f"/api/v1/jobs/{retry_job_id}").json()
    assert done["status"] == "completed"
    assert done["attempt_number"] == 2

    # Part B: Simulated worker crash (expired lease) + vanished Memurai stream (Memurai restart)
    crash_resp = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(case_id),
            "job_type": "noop_echo",
            "execution_mode": "local_redis",
            "idempotency_key": f"crash-reconcile-{tag}",
            "max_attempts": 3,
            "params_jsonb": {"recovery": "lease_expired_plus_stream_loss"},
        },
    )
    assert crash_resp.status_code == 202
    crash_job_id = uuid.UUID(crash_resp.json()["id"])
    isolated_env["created_job_ids"].append(crash_job_id)

    # Simulate: dispatcher sent outbox, crashed worker claimed job with expired lease,
    # AND Memurai restarted losing the stream entirely.
    worker.dispatch_outbox_once()
    redis_client.delete(settings.redis_stream_jobs)

    with session_factory() as session:
        crashed_job = session.get(Job, crash_job_id)
        assert crashed_job is not None
        crashed_job.status = "running"
        crashed_job.worker_id = "dead-worker-pid99999"
        crashed_job.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        session.commit()

    requeued = worker.reconcile_once(stale_queued_seconds=0)
    assert requeued >= 1

    processed = worker.poll_once(block_ms=200, count=5)
    assert processed == 1

    recovered = client.get(f"/api/v1/jobs/{crash_job_id}").json()
    assert recovered["status"] == "completed"
    assert recovered["attempt_number"] == 2
    assert recovered["worker_id"] == f"recovery-worker-{tag}"


def test_colab_manifest_bridge_roundtrip_governance_and_idempotency(isolated_env: dict) -> None:
    client: TestClient = isolated_env["client"]
    settings: Settings = isolated_env["settings"]
    store: LocalArtifactStore = isolated_env["store"]
    session_factory = isolated_env["session_factory"]
    tag = isolated_env["run_tag"]

    # 1. Governance hard-block: institutional_restricted case CANNOT export Colab manifest
    _, _, restricted_case = _create_dataset_subject_case(
        client,
        isolated_env["created_dataset_ids"],
        tag=tag,
        access_tier="institutional_restricted",
        cloud_export_allowed=False,
        case_suffix="ORCI",
    )
    restricted_job_resp = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(restricted_case),
            "job_type": "nnunet_inference",
            "execution_mode": "colab_batch",
            "idempotency_key": f"orci-blocked-{tag}",
        },
    )
    assert restricted_job_resp.status_code == 202
    restricted_job_id = uuid.UUID(restricted_job_resp.json()["id"])
    isolated_env["created_job_ids"].append(restricted_job_id)

    blocked_export = client.post(f"/api/v1/jobs/{restricted_job_id}/export-manifest")
    assert blocked_export.status_code == 403
    assert "governance policy" in blocked_export.json()["detail"].lower()

    # 2. Public TCIA case: export signed job_manifest.json -> Colab executes -> signed import-result
    _, _, public_case = _create_dataset_subject_case(
        client,
        isolated_env["created_dataset_ids"],
        tag=tag,
        access_tier="public_open",
        cloud_export_allowed=True,
        case_suffix="UCSF",
    )

    # Register an input MRI artifact for the case
    input_bytes = b"simulated-nifti-t1ce-volume-header-and-voxels"
    input_stored = store.write_immutable_bytes(f"phase2_colab/{tag}/input_t1ce.nii.gz", input_bytes)
    in_art_resp = client.post(
        "/api/v1/artifacts",
        json={
            "scope": "case",
            "case_id": str(public_case),
            "artifact_type": "mri_t1ce",
            "purpose": "scientific_source",
            "storage_provider": "local_cache",
            "storage_key": input_stored.storage_key,
            "sha256": input_stored.sha256,
            "size_bytes": input_stored.size_bytes,
            "mime_type": "application/gzip",
        },
    )
    assert in_art_resp.status_code == 201
    in_art_id = uuid.UUID(in_art_resp.json()["id"])

    colab_job_resp = client.post(
        "/api/v1/jobs",
        json={
            "case_id": str(public_case),
            "job_type": "nnunet_inference",
            "execution_mode": "colab_batch",
            "idempotency_key": f"colab-roundtrip-{tag}",
            "params_jsonb": {
                "model_family": "nnunet_v2",
                "input_artifact_ids": [str(in_art_id)],
            },
        },
    )
    assert colab_job_resp.status_code == 202
    colab_job = colab_job_resp.json()
    colab_job_id = uuid.UUID(colab_job["id"])
    isolated_env["created_job_ids"].append(colab_job_id)
    assert colab_job["status"] == "awaiting_external_runner"

    # Export canonical HMAC-signed job_manifest.json
    export_resp = client.post(f"/api/v1/jobs/{colab_job_id}/export-manifest")
    assert export_resp.status_code == 200, export_resp.text
    job_manifest = export_resp.json()
    verify_manifest_signature(
        job_manifest,
        expected_key_id=settings.manifest_hmac_key_id,
        secret=settings.manifest_hmac_secret,
    )
    assert job_manifest["inputs"][0]["sha256"] == input_stored.sha256
    assert job_manifest["dataset_access_policy"]["cloud_export_allowed"] is True

    # Simulate Colab producing an immutable prediction mask artifact + signed result_manifest.json
    output_bytes = b"simulated-predicted-whole-tumour-mask-binary"
    output_stored = store.write_immutable_bytes(
        f"phase2_colab/{tag}/pred_wt_mask.nii.gz", output_bytes
    )

    def _build_signed_result(
        *,
        attempt_number: int = 1,
        output_sha256: str = output_stored.sha256,
        secret: str = settings.manifest_hmac_secret,
    ) -> dict:
        draft = ResultManifestImport(
            manifest_schema_version="1.0.0",
            job_id=colab_job_id,
            idempotency_key=job_manifest["idempotency_key"],
            attempt_number=attempt_number,
            status="completed",
            config_hash=job_manifest["config_hash"],
            parent_artifact_ids=[in_art_id],
            input_sha256_map={str(in_art_id): input_stored.sha256},
            outputs=[
                {
                    "artifact_type": "predicted_tumour_mask",
                    "purpose": "derived_output",
                    "scope": "case",
                    "storage_provider": "local_cache",
                    "storage_key": output_stored.storage_key,
                    "sha256": output_sha256,
                    "size_bytes": output_stored.size_bytes,
                    "mime_type": "application/gzip",
                    "relationship_type": "predicted_from",
                    "metadata_jsonb": {"model": "nnunetv2==2.8.1"},
                }
            ],
            compute_environment={
                "runtime": "google_colab_gpu",
                "gpu_name": "Tesla T4",
                "vram_gib": 14.56,
                "monai": "1.6.2",
                "nnunetv2": "2.8.1",
            },
            result_summary={"whole_tumour_volume_cc": 42.3, "dummy_roundtrip": True},
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            hmac_key_id=settings.manifest_hmac_key_id,
            hmac_signature="placeholder",
        ).model_dump(mode="json")
        return sign_manifest(draft, key_id=settings.manifest_hmac_key_id, secret=secret)

    # Tampered HMAC -> 401 Unauthorized
    bad_sig = _build_signed_result(secret="wrong-secret")
    resp_401 = client.post(f"/api/v1/jobs/{colab_job_id}/import-result", json=bad_sig)
    assert resp_401.status_code == 401

    # Tampered SHA-256 (valid signature but file hash mismatches disk) -> 400 Bad Request
    bad_hash = _build_signed_result(output_sha256="a" * 64)
    resp_400_hash = client.post(f"/api/v1/jobs/{colab_job_id}/import-result", json=bad_hash)
    assert resp_400_hash.status_code == 400
    assert "SHA-256 mismatch" in resp_400_hash.json()["detail"]

    # Valid signed result manifest -> 200 OK, registers artifact + lineage + marks completed
    valid_result = _build_signed_result(attempt_number=1)
    imp1 = client.post(f"/api/v1/jobs/{colab_job_id}/import-result", json=valid_result)
    assert imp1.status_code == 200, imp1.text
    imp1_body = imp1.json()
    assert imp1_body["status"] == "completed"
    assert imp1_body["idempotent_replay"] is False
    assert len(imp1_body["registered_artifact_ids"]) == 1
    assert imp1_body["lineage_edges_created"] == 1

    # Idempotent replay of exact same result -> 200 OK, idempotent_replay=True, zero duplicates
    imp2 = client.post(f"/api/v1/jobs/{colab_job_id}/import-result", json=valid_result)
    assert imp2.status_code == 200
    imp2_body = imp2.json()
    assert imp2_body["idempotent_replay"] is True
    assert imp2_body["registered_artifact_ids"] == imp1_body["registered_artifact_ids"]
    assert imp2_body["lineage_edges_created"] == 0

    # Conflicting attempt_number after completion -> 400 Bad Request
    conflict = _build_signed_result(attempt_number=2)
    imp3 = client.post(f"/api/v1/jobs/{colab_job_id}/import-result", json=conflict)
    assert imp3.status_code == 400

    # Confirm lineage edge and compute telemetry persisted in PostgreSQL 19
    with session_factory() as session:
        out_art_id = uuid.UUID(imp1_body["registered_artifact_ids"][0])
        edge = session.scalar(
            select(ArtifactLineage).where(
                ArtifactLineage.parent_artifact_id == in_art_id,
                ArtifactLineage.child_artifact_id == out_art_id,
            )
        )
        assert edge is not None
        assert edge.relationship_type == "predicted_from"
        assert edge.case_id == public_case

        job_row = session.get(Job, colab_job_id)
        assert job_row is not None
        assert job_row.status == "completed"
        assert job_row.compute_environment_jsonb["gpu_name"] == "Tesla T4"
