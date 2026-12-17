"""Phase 6 Exit-Gate Integration Tests against Live PostgreSQL 19 + FastAPI + Asymmetric Phantom."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from ailats_core.config import get_settings
from ailats_core.database.models import (
    AdcAnalysis,
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    BtvResult,
    Case,
    Dataset,
    EvaluationResult,
    HabitatResult,
    RtPlan,
    RtStudy,
    Segmentation,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.main import app
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual


def test_uncalibrated_real_case_blocked_by_server_calibration_gate() -> None:
    """Real UCSF-PDGM pilot cases without verified physical ADC MUST be blocked (HTTP 403)."""
    client = TestClient(app)
    session_factory = get_session_factory()
    with session_factory() as db:
        case = db.scalar(select(Case).where(Case.case_code == "UCSF-PDGM-0004"))
        assert case is not None
        case_id = str(case.id)

    get_resp = client.get(f"/api/v1/cases/{case_id}/adc-analyses")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["calibration_verified"] is False

    run_resp = client.post(
        f"/api/v1/cases/{case_id}/adc-analyses/run",
        json={"domain": "whole_tumour", "btv_source_method": "Q25", "min_component_cm3": 0.1},
    )
    assert run_resp.status_code == 403
    assert "verified physical ADC calibration" in run_resp.json()["detail"]


def test_asymmetric_phantom_e03_demo_endpoint_returns_calibrated_hist_btv_and_meshes() -> None:
    """Live E03 demo endpoint on Asymmetric Phantom returns Q25, K-means, 100% BTV & VTK.js meshes."""
    client = TestClient(app)
    resp = client.get("/api/v1/phantoms/asymmetric/e03-demo?domain=whole_tumour&btv_method=Q25")
    assert resp.status_code == 200
    data = resp.json()

    assert data["calibration_status"] == "verified"
    assert data["adc_unit"] == "mm2/s"
    assert data["scale_factor"] == 1e-6

    c1, c2, c3 = data["kmeans_centroids_mm2s"]
    assert c1 < c2 < c3
    assert data["percentiles_mm2s"]["Q10"] <= data["percentiles_mm2s"]["Q20"] <= data["percentiles_mm2s"]["Q25"]
    assert len(data["histogram"]["bin_centers_mm2s"]) > 10
    assert data["btv_validation"]["containment_passed"] is True
    assert data["btv_validation"]["outside_voxel_count"] == 0
    assert data["btv_validation"]["evidence_label"] == "candidate_low_adc_imaging_btv"
    assert data["tumour_mesh"]["vertex_count"] > 0
    assert data["btv_mesh"]["vertex_count"] > 0


def test_calibrated_case_e03_persists_to_postgres_and_marks_downstream_rt_plans_stale(
    tmp_path: Path,
) -> None:
    """End-to-end PostgreSQL 19 E03 persistence, CSV export, VTK mesh API & RtPlan stale flagging."""
    settings = get_settings()
    local_store = LocalArtifactStore(settings.local_working_dir)
    pdir = settings.local_working_dir / "phantoms" / "asym_v1"
    raw_adc_src = pdir / "phantom_asymmetric_ADC_raw.nii.gz"
    mask_src = pdir / "phantom_asymmetric_mask.nii.gz"
    assert raw_adc_src.is_file() and mask_src.is_file()

    cal_tmp = tmp_path / "cal_adc.nii.gz"
    calibrate_adc_dual(raw_adc_src, cal_tmp, scale_factor=1e-6, enforce_plausible_range=True)

    run_suffix = uuid.uuid4().hex[:8]
    case_code = f"E03-TEST-{run_suffix}"
    session_factory = get_session_factory()

    created_case_id: uuid.UUID | None = None
    created_subject_id: uuid.UUID | None = None
    created_rt_plan_id: uuid.UUID | None = None

    try:
        with session_factory() as db:
            ds = db.scalar(select(Dataset).where(Dataset.name == "UCSF-PDGM"))
            assert ds is not None

            subj = Subject(dataset_id=ds.id, external_subject_id=f"E03-SUBJ-{run_suffix}")
            db.add(subj)
            db.flush()
            created_subject_id = subj.id

            case = Case(
                subject_id=subj.id,
                case_code=case_code,
                timepoint_label="T0",
                segmentation_ready=True,
                adc_ready=True,
            )
            db.add(case)
            db.flush()
            created_case_id = case.id

            raw_info = local_store.copy_immutable_file(
                raw_adc_src, f"AI-LATS/test_e03/{run_suffix}/raw_adc.nii.gz"
            )
            cal_info = local_store.copy_immutable_file(
                cal_tmp, f"AI-LATS/test_e03/{run_suffix}/cal_adc.nii.gz"
            )
            mask_info = local_store.copy_immutable_file(
                mask_src, f"AI-LATS/test_e03/{run_suffix}/ref_mask.nii.gz"
            )
            ct_info = local_store.write_immutable_bytes(
                f"AI-LATS/test_e03/{run_suffix}/dummy_ct.bin", b"synthetic-ct-placeholder"
            )

            raw_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="adc_raw",
                purpose="scientific_source",
                storage_provider="local_cache",
                storage_key=raw_info.storage_key,
                sha256=raw_info.sha256,
                size_bytes=raw_info.size_bytes,
                mime_type="application/gzip",
                is_immutable=True,
            )
            cal_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="adc_calibrated_mm2s",
                purpose="derived_output",
                storage_provider="local_cache",
                storage_key=cal_info.storage_key,
                sha256=cal_info.sha256,
                size_bytes=cal_info.size_bytes,
                mime_type="application/gzip",
                is_immutable=True,
            )
            mask_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="reference_mask",
                purpose="scientific_source",
                storage_provider="local_cache",
                storage_key=mask_info.storage_key,
                sha256=mask_info.sha256,
                size_bytes=mask_info.size_bytes,
                mime_type="application/gzip",
                is_immutable=True,
            )
            ct_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="planning_ct",
                purpose="scientific_source",
                storage_provider="local_cache",
                storage_key=ct_info.storage_key,
                sha256=ct_info.sha256,
                size_bytes=ct_info.size_bytes,
                mime_type="application/octet-stream",
                is_immutable=True,
            )
            db.add_all([raw_art, cal_art, mask_art, ct_art])
            db.flush()

            db.add(
                AdcCalibration(
                    case_id=case.id,
                    raw_adc_artifact_id=raw_art.id,
                    calibrated_adc_artifact_id=cal_art.id,
                    scale_factor=1e-6,
                    adc_unit="mm2/s",
                    conversion_method="synthetic_test_phantom",
                    calibration_status="verified",
                )
            )
            seg = Segmentation(
                case_id=case.id,
                source_type="dataset_reference",
                artifact_id=mask_art.id,
                label_dictionary_jsonb={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
                review_status="approved",
                version_number=1,
            )
            db.add(seg)
            rt_study = RtStudy(
                case_id=case.id,
                track="e04b_synthetic_stress",
                planning_ct_artifact_id=ct_art.id,
                eligibility_status="rt_reopt_ready",
            )
            db.add(rt_study)
            db.flush()

            rt_plan = RtPlan(
                case_id=case.id,
                rt_study_id=rt_study.id,
                plan_type="matrad_adc_sib_plan_b",
                prescription_gy=60.0,
                boost_gy=70.0,
                fractions=30,
                is_stale=False,
            )
            db.add(rt_plan)
            db.flush()
            created_rt_plan_id = rt_plan.id
            db.commit()

        # Execute E03 via FastAPI POST endpoint
        client = TestClient(app)
        run_resp = client.post(
            f"/api/v1/cases/{created_case_id}/adc-analyses/run",
            json={
                "domain": "whole_tumour",
                "btv_source_method": "Q25",
                "min_component_cm3": 0.05,
                "random_seed": 42,
            },
        )
        assert run_resp.status_code == 201, run_resp.text
        run_data = run_resp.json()
        assert run_data["containment_passed"] is True
        assert run_data["stale_rt_plans_marked"] == 1
        btv_id = run_data["btv_result_id"]

        # Verify GET /adc-analyses, /export.csv, /btvs, and /btvs/{id}/meshes
        adc_resp = client.get(f"/api/v1/cases/{created_case_id}/adc-analyses")
        assert adc_resp.status_code == 200
        assert adc_resp.json()["calibration_verified"] is True
        assert len(adc_resp.json()["analyses"]) == 2  # percentile_threshold + kmeans

        csv_resp = client.get(f"/api/v1/cases/{created_case_id}/adc-analyses/export.csv")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "percentile_threshold" in csv_resp.text and "kmeans" in csv_resp.text

        btvs_resp = client.get(f"/api/v1/cases/{created_case_id}/btvs")
        assert btvs_resp.status_code == 200
        btvs_body = btvs_resp.json()
        assert btvs_body["stale_rt_plans_count"] == 1
        assert len(btvs_body["btvs"]) == 1
        assert btvs_body["btvs"][0]["containment_passed"] is True
        assert btvs_body["btvs"][0]["evidence_label"] == "candidate_low_adc_imaging_btv"

        mesh_resp = client.get(f"/api/v1/cases/{created_case_id}/btvs/{btv_id}/meshes")
        assert mesh_resp.status_code == 200
        mesh_body = mesh_resp.json()
        assert mesh_body["tumour_mesh"]["vertex_count"] > 0
        assert mesh_body["btv_mesh"]["vertex_count"] > 0

        # Confirm PostgreSQL RtPlan row was actually flipped to is_stale=True
        with session_factory() as db:
            plan_after = db.get(RtPlan, created_rt_plan_id)
            assert plan_after is not None and plan_after.is_stale is True
    finally:
        # Clean teardown from PostgreSQL 19 so production dev DB remains pristine
        if created_case_id is not None:
            with session_factory() as db:
                db.execute(delete(EvaluationResult).where(EvaluationResult.case_id == created_case_id))
                db.execute(delete(RtPlan).where(RtPlan.case_id == created_case_id))
                db.execute(delete(RtStudy).where(RtStudy.case_id == created_case_id))
                db.execute(delete(BtvResult).where(BtvResult.case_id == created_case_id))
                db.execute(delete(HabitatResult).where(HabitatResult.case_id == created_case_id))
                db.execute(delete(AdcAnalysis).where(AdcAnalysis.case_id == created_case_id))
                db.execute(delete(AdcCalibration).where(AdcCalibration.case_id == created_case_id))
                db.execute(delete(Segmentation).where(Segmentation.case_id == created_case_id))
                db.execute(delete(ArtifactLineage).where(ArtifactLineage.case_id == created_case_id))
                db.execute(delete(Artifact).where(Artifact.case_id == created_case_id))
                db.execute(delete(Case).where(Case.id == created_case_id))
                if created_subject_id is not None:
                    db.execute(delete(Subject).where(Subject.id == created_subject_id))
                db.commit()
