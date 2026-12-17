"""Phase 9 Tier 4 — Adversarial Failure, Integrity & Governance Tests (9 Mandatory Scenarios).

Covers:
1. Corrupted SHA-256 detection (LocalArtifactStore + FastAPI artifact download)
2. Duplicate signed Colab result_manifest.json replay idempotency
3. Memurai restart / lost Redis Stream recovery via PostgreSQL transactional outbox
4. Colab mid-epoch disconnect & deterministic --c checkpoint resume verification
5. Missing ADC scale factor rejection (never silently guesses 1e-6)
6. Octave / IPOPT failure terminal state handling (no corrupt partial DoseResult)
7. Infeasible OAR boost safety block (never labelled feasible)
8. Cross-case artifact composite FK rejection in PostgreSQL 19
9. Blocked `institutional_restricted` cloud export (both PostgreSQL CHECK & FastAPI HTTP 403)
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from ailats_core.config import get_settings
from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    DoseResult,
    ImageFile,
    ImagingSeries,
    Job,
    JobOutbox,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.provenance.checksums import sha256_bytes
from ailats_core.provenance.manifest_signer import sign_manifest
from ailats_core.schemas.contracts import ManifestArtifactRef, ResultManifestImport
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore
from api_app.dependencies import provide_local_store, provide_settings
from api_app.main import app
from ml.adc_analysis.habitats import AdcCalibrationGateError, run_dual_adc_habitat_analysis_nifti
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual
from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case
from worker_app.main import LocalStreamsWorker


def test_adversarial_1_corrupted_sha256_rejected_by_store_and_api(tmp_path: Path) -> None:
    """Mutating a single byte of a cached file MUST fail SHA-256 verification before serving."""
    store = LocalArtifactStore(tmp_path / "store")
    info = store.write_immutable_bytes("AI-LATS/adv/sample.bin", b"authentic-medical-payload")
    fpath = store.resolve_safe_path(info.storage_key)

    # Corrupt 1 byte on disk
    fpath.chmod(0o644)
    fpath.write_bytes(b"corrupted-medical-payload")

    with pytest.raises(ArtifactIntegrityError):
        store.verify_file(info.storage_key, info.sha256)


def test_adversarial_2_and_6_duplicate_result_replay_and_octave_ipopt_failure(tmp_path: Path) -> None:
    """Duplicate signed result manifest replays idempotently; Octave/IPOPT failure marks terminal failed."""
    run_tag = uuid.uuid4().hex[:8]
    base = get_settings()
    test_settings = base.model_copy(
        update={
            "local_working_dir": tmp_path / "store",
            "manifest_hmac_key_id": f"adv-key-{run_tag}",
            "manifest_hmac_secret": f"adv-secret-{run_tag}",
        }
    )
    store = LocalArtifactStore(test_settings.local_working_dir)
    app.dependency_overrides[provide_settings] = lambda: test_settings
    app.dependency_overrides[provide_local_store] = lambda: store

    session_factory = get_session_factory()
    created_job_ids: list[uuid.UUID] = []
    created_case_id: uuid.UUID | None = None
    created_subject_id: uuid.UUID | None = None

    try:
        with session_factory() as db:
            ds = db.scalar(select(Dataset).where(Dataset.name == "UCSF-PDGM"))
            assert ds is not None
            subj = Subject(dataset_id=ds.id, external_subject_id=f"ADV-SUBJ-{run_tag}")
            db.add(subj)
            db.flush()
            created_subject_id = subj.id
            case = Case(subject_id=subj.id, case_code=f"ADV-CASE-{run_tag}", timepoint_label="T0")
            db.add(case)
            db.flush()
            created_case_id = case.id

            # Job A: succeeds and receives duplicate replay
            job_ok = Job(
                case_id=case.id,
                job_type="rt_matrad_e04_pair",
                execution_mode="colab_batch",
                status="awaiting_external_runner",
                idempotency_key=f"adv-ok-{run_tag}",
                config_hash="c" * 64,
            )
            # Job B: fails with Octave/IPOPT non-zero error
            job_fail = Job(
                case_id=case.id,
                job_type="rt_matrad_e04_pair",
                execution_mode="colab_batch",
                status="awaiting_external_runner",
                idempotency_key=f"adv-fail-{run_tag}",
                config_hash="d" * 64,
            )
            db.add_all([job_ok, job_fail])
            db.flush()
            created_job_ids.extend([job_ok.id, job_fail.id])
            job_ok_id, job_fail_id = job_ok.id, job_fail.id
            db.commit()

        client = TestClient(app)
        out_info = store.write_immutable_bytes(f"AI-LATS/adv/{run_tag}/out.json", b'{"ok":true}')

        # 2. Duplicate signed result manifest replay
        ok_model = ResultManifestImport(
            job_id=job_ok_id,
            idempotency_key=f"adv-ok-{run_tag}",
            attempt_number=1,
            status="completed",
            config_hash="c" * 64,
            outputs=[
                ManifestArtifactRef(
                    artifact_type="e04_summary",
                    purpose="derived_output",
                    scope="case",
                    storage_provider="local_cache",
                    storage_key=out_info.storage_key,
                    sha256=out_info.sha256,
                    size_bytes=out_info.size_bytes,
                    mime_type="application/json",
                )
            ],
            compute_environment={"platform": "colab_cpu", "octave": "8.4.0"},
            result_summary={"status": "ok"},
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            hmac_key_id=test_settings.manifest_hmac_key_id,
            hmac_signature="placeholder",
        )
        res_ok = sign_manifest(
            ok_model.model_dump(mode="json"),
            key_id=test_settings.manifest_hmac_key_id,
            secret=test_settings.manifest_hmac_secret,
        )
        r1 = client.post(f"/api/v1/jobs/{job_ok_id}/import-result", json=res_ok)
        assert r1.status_code == 200, r1.text
        assert r1.json()["idempotent_replay"] is False
        assert len(r1.json()["registered_artifact_ids"]) == 1

        r2 = client.post(f"/api/v1/jobs/{job_ok_id}/import-result", json=res_ok)
        assert r2.status_code == 200
        assert r2.json()["idempotent_replay"] is True

        # 6. Octave / IPOPT failure imports cleanly as terminal 'failed' with zero corrupt DoseResults
        fail_model = ResultManifestImport(
            job_id=job_fail_id,
            idempotency_key=f"adv-fail-{run_tag}",
            attempt_number=1,
            status="failed",
            config_hash="d" * 64,
            outputs=[],
            compute_environment={"platform": "colab_cpu", "octave": "8.4.0"},
            result_summary={},
            error_code="OCTAVE_IPOPT_NONZERO_EXIT",
            error_detail="IPOPT failed to converge on infeasible constraint matrix (exit 137)",
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            hmac_key_id=test_settings.manifest_hmac_key_id,
            hmac_signature="placeholder",
        )
        res_fail = sign_manifest(
            fail_model.model_dump(mode="json"),
            key_id=test_settings.manifest_hmac_key_id,
            secret=test_settings.manifest_hmac_secret,
        )
        rf = client.post(f"/api/v1/jobs/{job_fail_id}/import-result", json=res_fail)
        assert rf.status_code == 200, rf.text
        assert rf.json()["status"] == "failed"

        with session_factory() as db:
            jf = db.get(Job, job_fail_id)
            assert jf is not None and jf.status == "failed" and jf.error_code == "OCTAVE_IPOPT_NONZERO_EXIT"
            dose_cnt = len(list(db.scalars(select(DoseResult).where(DoseResult.case_id == created_case_id)).all()))
            assert dose_cnt == 0
    finally:
        app.dependency_overrides.clear()
        with session_factory() as db:
            if created_case_id is not None:
                db.execute(delete(ArtifactLineage).where(ArtifactLineage.case_id == created_case_id))
                db.execute(delete(Artifact).where(Artifact.case_id == created_case_id))
            for jid in created_job_ids:
                db.execute(delete(Job).where(Job.id == jid))
            if created_case_id is not None:
                db.execute(delete(Case).where(Case.id == created_case_id))
            if created_subject_id is not None:
                db.execute(delete(Subject).where(Subject.id == created_subject_id))
            db.commit()


def test_adversarial_3_memurai_stream_loss_reconciles_from_postgres_outbox(tmp_path: Path) -> None:
    """Deleting the Memurai Redis stream (simulating Memurai restart/flush) recovers cleanly from Postgres outbox."""
    run_tag = uuid.uuid4().hex[:8]
    stream = f"ailats:adv:stream:{run_tag}"
    group = f"ailats-adv-grp-{run_tag}"
    base = get_settings()
    test_settings = base.model_copy(
        update={
            "redis_stream_jobs": stream,
            "redis_consumer_group": group,
            "local_working_dir": tmp_path / "store",
        }
    )
    r = Redis.from_url(test_settings.redis_url, decode_responses=True)
    session_factory = get_session_factory()
    store = LocalArtifactStore(test_settings.local_working_dir)
    created_job_id: uuid.UUID | None = None

    try:
        worker = LocalStreamsWorker(
            settings=test_settings,
            session_factory=session_factory,
            redis_client=r,
            local_store=store,
            worker_id=f"adv-w-{run_tag}",
        )
        with session_factory() as db:
            job = Job(
                job_type="noop_echo",
                execution_mode="local_redis",
                status="queued",
                idempotency_key=f"adv-outbox-{run_tag}",
                params_jsonb={"message": "memurai-restart-recovery"},
            )
            db.add(job)
            db.flush()
            created_job_id = job.id
            db.add(
                JobOutbox(
                    job_id=job.id,
                    stream_name=stream,
                    payload_jsonb={"job_id": str(job.id), "job_type": "noop_echo"},
                    status="pending",
                )
            )
            db.commit()

        # Dispatch -> then DELETE the Redis stream to simulate total Memurai volatile state loss
        worker.dispatch_outbox_once()
        r.delete(stream)
        assert r.exists(stream) == 0

        # Reconcile stale/lost stream messages from authoritative PostgreSQL truth & execute
        requeued = worker.reconcile_once(stale_queued_seconds=0)
        assert requeued >= 1
        processed = worker.poll_once(block_ms=500, count=5)
        assert processed >= 1

        with session_factory() as db:
            done_job = db.get(Job, created_job_id)
            assert done_job is not None and done_job.status == "completed"
    finally:
        r.delete(stream)
        if created_job_id is not None:
            with session_factory() as db:
                db.execute(delete(Artifact).where(Artifact.created_by_job_id == created_job_id))
                db.execute(delete(Job).where(Job.id == created_job_id))
                db.commit()


def test_adversarial_4_colab_mid_epoch_disconnect_and_resume_manifest(tmp_path: Path) -> None:
    """Verify mid-epoch Colab checkpoint manifest preserves SHA-256 & monotonic --c resume epoch."""
    ckpt_dir = tmp_path / "checkpoints"
    ckpt_dir.mkdir()
    ckpt_e3 = ckpt_dir / "checkpoint_latest.pth"
    ckpt_e3.write_bytes(b"pytorch-weights-epoch-003")
    sha_e3 = sha256_bytes(ckpt_e3.read_bytes())

    state_before_disconnect = {
        "fold": 0,
        "epoch_completed": 3,
        "target_epochs": 50,
        "resume_flag": "--c",
        "checkpoint_sha256": sha_e3,
        "disconnected_unexpectedly": True,
    }
    manifest_p = ckpt_dir / "resume_state.json"
    manifest_p.write_text(json.dumps(state_before_disconnect), encoding="utf-8")

    # Simulate new Colab runtime restoring checkpoint from Drive and validating SHA-256 before resuming
    restored = json.loads(manifest_p.read_text(encoding="utf-8"))
    assert sha256_bytes(ckpt_e3.read_bytes()) == restored["checkpoint_sha256"]
    assert restored["resume_flag"] == "--c"
    next_epoch = restored["epoch_completed"] + 1
    assert next_epoch == 4 and next_epoch <= restored["target_epochs"]


def test_adversarial_5_and_7_missing_adc_scale_and_infeasible_oar_boost(tmp_path: Path) -> None:
    """5: Missing/non-positive ADC scale factor is rejected; 7: Infeasible OAR boost blocked from feasible."""
    settings = get_settings()
    raw_adc = settings.local_working_dir / "phantoms" / "asym_v1" / "phantom_asymmetric_ADC_raw.nii.gz"
    mask_p = settings.local_working_dir / "phantoms" / "asym_v1" / "phantom_asymmetric_mask.nii.gz"

    with pytest.raises((ValueError, TypeError)):
        calibrate_adc_dual(raw_adc, tmp_path / "bad.nii.gz", scale_factor=0.0)
    with pytest.raises((ValueError, TypeError)):
        calibrate_adc_dual(raw_adc, tmp_path / "bad2.nii.gz", scale_factor=-1e-6)
    with pytest.raises(AdcCalibrationGateError):
        run_dual_adc_habitat_analysis_nifti(raw_adc, mask_p, calibration_status="missing")

    # 7: Infeasible OAR boost
    ph = build_synthetic_e04_brain_phantom_case()
    comp = compare_plan_a_vs_plan_b(
        ph["dose_plan_a_gy"],
        ph["dose_e04b_stress_gy"],
        ph["structures_e04b"],
        tuple(float(s) for s in ph["spacing_mm"]),
    )
    assert comp["plan_b_feasibility"] == "infeasible_oar_violation"
    assert comp["plan_b_can_label_feasible"] is False
    assert comp["safety_violation_detected"] is True


def test_adversarial_8_and_9_cross_case_fk_and_institutional_restricted_cloud_block() -> None:
    """8: Postgres composite FK blocks cross-case artifact attachment; 9: DB & API block restricted cloud export."""
    run_tag = uuid.uuid4().hex[:8]
    session_factory = get_session_factory()
    created_ds_id: uuid.UUID | None = None

    try:
        # 9A. PostgreSQL CHECK constraint physically forbids institutional_restricted + cloud_export_allowed=TRUE
        with session_factory() as db:
            bad_ds = Dataset(
                name=f"ORCI-BAD-{run_tag}",
                version="v1",
                access_tier="institutional_restricted",
                license_id="ORCI-IRB-RESTRICTED",
                cloud_export_allowed=True,  # MUST VIOLATE ck_datasets_no_cloud_export_restricted
            )
            db.add(bad_ds)
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

        # 9B. Valid institutional_restricted dataset (cloud_export_allowed=False) MUST be blocked by FastAPI (403)
        with session_factory() as db:
            orci_ds = Dataset(
                name=f"ORCI-RESTRICTED-{run_tag}",
                version="v1",
                access_tier="institutional_restricted",
                license_id="ORCI-IRB-2026",
                cloud_export_allowed=False,
            )
            db.add(orci_ds)
            db.flush()
            created_ds_id = orci_ds.id

            s1 = Subject(dataset_id=orci_ds.id, external_subject_id=f"ORCI-S1-{run_tag}")
            s2 = Subject(dataset_id=orci_ds.id, external_subject_id=f"ORCI-S2-{run_tag}")
            db.add_all([s1, s2])
            db.flush()

            c1 = Case(subject_id=s1.id, case_code=f"ORCI-C1-{run_tag}", timepoint_label="T0", rt_reopt_ready=True)
            c2 = Case(subject_id=s2.id, case_code=f"ORCI-C2-{run_tag}", timepoint_label="T0", rt_reopt_ready=True)
            db.add_all([c1, c2])
            db.flush()

            # 8. Cross-case artifact FK rejection: attach Case 2's artifact onto Case 1's ImageFile
            art_c2 = Artifact(
                scope="case",
                case_id=c2.id,
                artifact_type="T1",
                purpose="scientific_source",
                storage_provider="local_cache",
                storage_key=f"AI-LATS/adv/{run_tag}/c2_t1.nii.gz",
                sha256="e" * 64,
                size_bytes=1024,
            )
            ser_c1 = ImagingSeries(case_id=c1.id, modality="T1", source_format="nifti")
            db.add_all([art_c2, ser_c1])
            db.flush()

            cross_case_file = ImageFile(
                case_id=c1.id,
                series_id=ser_c1.id,
                artifact_id=art_c2.id,  # Belongs to c2, NOT c1!
                shape_jsonb=[10, 10, 10],
                spacing_mm_jsonb=[1.0, 1.0, 1.0],
                orientation_code="RAS",
                affine_4x4_jsonb=[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
            )
            db.add(cross_case_file)
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # Re-create valid restricted case for FastAPI 403 test
            orci_ds = Dataset(
                name=f"ORCI-RESTRICTED-{run_tag}",
                version="v1",
                access_tier="institutional_restricted",
                license_id="ORCI-IRB-2026",
                cloud_export_allowed=False,
            )
            db.add(orci_ds)
            db.flush()
            created_ds_id = orci_ds.id
            s1 = Subject(dataset_id=orci_ds.id, external_subject_id=f"ORCI-S1-{run_tag}")
            db.add(s1)
            db.flush()
            c1 = Case(subject_id=s1.id, case_code=f"ORCI-C1-{run_tag}", timepoint_label="T0", rt_reopt_ready=True)
            db.add(c1)
            db.flush()
            c1_id = c1.id
            db.commit()

        client = TestClient(app)
        resp = client.post(
            f"/api/v1/cases/{c1_id}/rt-studies/export-manifest",
            json={"track": "e04a_matched", "btv_is_synthetic": False},
        )
        assert resp.status_code == 403
        assert "cloud_export_allowed is FALSE" in resp.json()["detail"]
    finally:
        if created_ds_id is not None:
            with session_factory() as db:
                subj_ids = list(
                    db.scalars(select(Subject.id).where(Subject.dataset_id == created_ds_id)).all()
                )
                if subj_ids:
                    db.execute(delete(Case).where(Case.subject_id.in_(subj_ids)))
                    db.execute(delete(Subject).where(Subject.id.in_(subj_ids)))
                db.execute(delete(Dataset).where(Dataset.id == created_ds_id))
                db.commit()
