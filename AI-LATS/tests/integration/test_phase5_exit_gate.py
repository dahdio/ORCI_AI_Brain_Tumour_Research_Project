"""Phase 5 Live Exit-Gate Tests: Patient Splits, Dataset501, Model Registry, Metrics & Review API."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from ailats_core.config import get_settings
from ailats_core.database.models import Artifact, Case, Experiment, ModelVersion, Segmentation
from ailats_core.database.session import get_session_factory
from ailats_core.provenance.checksums import sha256_bytes
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.main import app
from ml.segmentation.ingest_results import ingest_segmentation_prediction, register_model_version
from ml.segmentation.tar_packager import extract_and_verify_tar_shards


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_frozen_patient_splits_and_dataset501_tar_verified(tmp_path: Path) -> None:
    split_json = REPO_ROOT / "experiments" / "splits" / "ucsf_pdgm_v5_patient_splits_v1.json"
    assert split_json.is_file()
    manifest = json.loads(split_json.read_text(encoding="utf-8"))
    assert manifest["total_included_subjects"] == 368
    assert manifest["trainval_subject_count"] + manifest["held_out_test_subject_count"] == 368
    assert manifest["adc_excluded_from_baseline_training"] is True
    assert manifest["input_channels"] == ["T1", "T1ce", "T2", "FLAIR"]
    assert manifest["leakage_verified"] is True

    # Independently assert zero subject overlap across all 5 folds and held-out test
    test_cases = set(manifest["held_out_test_cases"])
    for fold in manifest["cv_folds"]:
        trn = set(fold["train_cases"])
        val = set(fold["val_cases"])
        assert not (trn & val)
        assert not (trn & test_cases)
        assert not (val & test_cases)

    # Verify Dataset501_Glioma plain .tar shard SHA-256 & extracted structure
    tar_manifest = (
        get_settings().local_working_dir
        / "nnunet"
        / "tar_shards"
        / "Dataset501_Glioma_pilot10_tar_manifest.json"
    )
    assert tar_manifest.is_file()
    extracted = extract_and_verify_tar_shards(tar_manifest, tmp_path / "ds501_check")
    ds_json = json.loads((extracted / "dataset.json").read_text(encoding="utf-8"))
    assert ds_json["numTraining"] == 8
    assert ds_json["channel_names"] == {"0": "T1", "1": "T1ce", "2": "T2", "3": "FLAIR"}
    assert ds_json["labels"] == {"background": 0, "NCR_NET": 1, "ED": 2, "ET": 3}


def test_phase5_model_registry_segmentation_run_and_review_api_roundtrip(tmp_path: Path) -> None:
    """Verify full E01/E02 ModelVersion -> SegmentationRun -> Metrics -> Review API -> Cleanup."""
    tag = uuid.uuid4().hex[:8]
    session_factory = get_session_factory()
    store = LocalArtifactStore(get_settings().local_working_dir)
    client = TestClient(app)

    created_mv_id: uuid.UUID | None = None
    created_pred_art_id: uuid.UUID | None = None
    created_ckpt_art_id: uuid.UUID | None = None
    created_job_id: uuid.UUID | None = None
    case_id: uuid.UUID | None = None
    created_seg_ids: list[uuid.UUID] = []

    try:
        with session_factory() as session:
            # Verify E01 & E02 experiments exist in PostgreSQL 19
            e01 = session.scalar(select(Experiment).where(Experiment.code == "E01"))
            e02 = session.scalar(select(Experiment).where(Experiment.code == "E02"))
            assert e01 is not None and e02 is not None
            assert e01.split_manifest_sha256 == e02.split_manifest_sha256

            case = session.scalar(select(Case).where(Case.case_code == "UCSF-PDGM-0176"))
            assert case is not None
            case_id = case.id

            # Build a geometry-identical synthetic test prediction from reference mask (for API/DB plumbing check)
            ref_seg = session.scalar(
                select(Segmentation).where(
                    Segmentation.case_id == case.id,
                    Segmentation.source_type == "dataset_reference",
                )
            )
            assert ref_seg is not None
            ref_art = session.get(Artifact, ref_seg.artifact_id)
            assert ref_art is not None
            ref_path = store.verify_file(ref_art.storage_key, ref_art.sha256)
            ref_img = nib.load(str(ref_path))
            pred_arr = np.roll(np.asarray(ref_img.dataobj), shift=1, axis=0).astype(np.uint8)
            tmp_pred = tmp_path / f"test_pred_{tag}.nii.gz"
            nib.save(nib.Nifti1Image(pred_arr, ref_img.affine), str(tmp_pred))

            mv = register_model_version(
                session,
                name=f"test-nnunet-{tag}",
                version_tag=f"smoke-{tag}",
                architecture="nnunet_v2",
                framework_versions={"monai": "1.6.2", "nnunetv2": "2.8.1"},
                checkpoint_path=None,
                checkpoint_storage_key=f"AI-LATS/test_ckpts/{tag}/ckpt.pth",
                checkpoint_sha256=sha256_bytes(b"test-ckpt-bytes"),
                checkpoint_size_bytes=15,
                input_channels=["T1", "T1ce", "T2", "FLAIR"],
                label_dictionary={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
                training_config={"epochs": 1, "test_only": True},
                compute_environment={"gpu": "Tesla T4", "test_only": True},
                validation_metrics={"wt_dice": 0.0},
            )
            created_mv_id = mv.id
            created_ckpt_art_id = mv.checkpoint_artifact_id

            ing = ingest_segmentation_prediction(
                session,
                case=case,
                model_version=mv,
                experiment_code="E01",
                predicted_mask_path=tmp_pred,
                local_store=store,
                compute_environment={"gpu": "Tesla T4", "test_only": True},
                split_partition="unit_test_roundtrip",
            )
            created_pred_art_id = uuid.UUID(ing["artifact_id"])
            created_seg_ids.append(uuid.UUID(ing["segmentation_id"]))
            assert ing["metrics"]["geometry_verified"] is True
            assert 0.5 < ing["metrics"]["compartments"]["WT"]["dice"] < 1.0

        # Exercise Phase 5 REST endpoints live
        r_models = client.get("/api/v1/models")
        assert r_models.status_code == 200
        assert any(m["id"] == str(created_mv_id) for m in r_models.json())

        r_exps = client.get("/api/v1/experiments")
        assert r_exps.status_code == 200
        assert {e["code"] for e in r_exps.json()} >= {"E01", "E02"}

        r_segs = client.get(f"/api/v1/cases/{case_id}/segmentations")
        assert r_segs.status_code == 200
        ai_seg = next(s for s in r_segs.json() if s["id"] == str(created_seg_ids[0]))
        assert len(ai_seg["input_channels"]) == 4
        assert ai_seg["run_metrics"]["compartments"]["WT"]["hd95_mm"] is not None

        # Approve & create immutable expert-edited version v2
        r_rev = client.post(
            f"/api/v1/cases/{case_id}/segmentations/{created_seg_ids[0]}/review",
            json={"review_status": "approved", "reviewer_id": "test_physicist", "notes": "Aligned"},
        )
        assert r_rev.status_code == 200
        assert r_rev.json()["review_status"] == "approved"

        r_ver = client.post(
            f"/api/v1/cases/{case_id}/segmentations/{created_seg_ids[0]}/create-edited-version",
            json={"reviewer_id": "test_physicist", "notes": "Minor contour refinement"},
        )
        assert r_ver.status_code == 201
        assert r_ver.json()["version_number"] == 2
        assert r_ver.json()["source_type"] == "expert_edited"
        created_seg_ids.append(uuid.UUID(r_ver.json()["id"]))
    finally:
        # Clean up test records & temporary local store file
        with session_factory() as session:
            if created_mv_id is not None:
                session.execute(
                    text("DELETE FROM evaluation_results WHERE metric_group = :mg"),
                    {"mg": f"segmentation_smoke-{tag}"},
                )
                session.execute(
                    text("DELETE FROM segmentation_runs WHERE model_version_id = :mvid"),
                    {"mvid": created_mv_id},
                )
            for sid in reversed(created_seg_ids):
                session.execute(text("DELETE FROM segmentations WHERE id = :sid"), {"sid": sid})
            if created_pred_art_id is not None:
                pred_art = session.get(Artifact, created_pred_art_id)
                if pred_art is not None:
                    created_job_id = pred_art.created_by_job_id
                    local_p = store.resolve_safe_path(pred_art.storage_key)
                    local_p.unlink(missing_ok=True)
                session.execute(
                    text("DELETE FROM artifact_lineage WHERE child_artifact_id = :aid"),
                    {"aid": created_pred_art_id},
                )
                session.execute(
                    text("DELETE FROM artifacts WHERE id = :aid"),
                    {"aid": created_pred_art_id},
                )
            if created_job_id is not None:
                session.execute(text("DELETE FROM jobs WHERE id = :jid"), {"jid": created_job_id})
            if created_mv_id is not None:
                session.execute(
                    text("DELETE FROM model_versions WHERE id = :mvid"), {"mvid": created_mv_id}
                )
            if created_ckpt_art_id is not None:
                session.execute(
                    text("DELETE FROM artifacts WHERE id = :aid"), {"aid": created_ckpt_art_id}
                )
            session.commit()
