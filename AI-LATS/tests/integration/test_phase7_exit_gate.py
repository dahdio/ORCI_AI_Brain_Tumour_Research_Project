"""Phase 7 Exit-Gate Integration Tests against Live PostgreSQL 19 + FastAPI + Signed Colab Manifest Bridge."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from ailats_core.config import get_settings
from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    DoseResult,
    EvaluationResult,
    Job,
    RtPlan,
    RtStudy,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.provenance.manifest_signer import verify_manifest_signature
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.main import app
from pipelines.export.rtstruct_exporter import RtStructureInput, export_masks_to_dicom_rtstruct
from radiotherapy.adapters.matrad.mat_builder import MatRadStructureSpec, build_matrad_input_mat
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case
from radiotherapy.planning.e04_protocol import PairedPlanConfig
from radiotherapy.planning.persistence import (
    create_rt_study_and_export_colab_manifest,
    import_e04_dose_results_into_postgres,
    record_slicerrt_cross_check,
)


def test_ineligible_real_case_blocked_by_rt_eligibility_gate() -> None:
    """Cases without planning CT/structures (rt_reopt_ready=False) MUST return HTTP 403 on RT manifest export."""
    client = TestClient(app)
    session_factory = get_session_factory()
    with session_factory() as db:
        case = db.scalar(select(Case).where(Case.case_code == "UCSF-PDGM-0004"))
        assert case is not None
        case_id = str(case.id)

    rt_resp = client.get(f"/api/v1/cases/{case_id}/rt-studies")
    assert rt_resp.status_code == 200
    assert rt_resp.json()["rt_reopt_ready"] is False

    exp_resp = client.post(
        f"/api/v1/cases/{case_id}/rt-studies/export-manifest",
        json={"track": "e04a_matched", "btv_is_synthetic": False},
    )
    assert exp_resp.status_code == 403
    assert "not rt_reopt_ready" in exp_resp.json()["detail"]


def test_radiotherapy_tracks_and_brain_phantom_demo_endpoints() -> None:
    """FastAPI exposes strictly separated E04a/E04b tracks and interactive 3-Entity + E04b OAR violation demo."""
    client = TestClient(app)
    tracks = client.get("/api/v1/radiotherapy/tracks")
    assert tracks.status_code == 200
    tbody = tracks.json()
    assert tbody["e04a_matched"]["track_code"] == "e04a_matched"
    assert tbody["e04b_synthetic_stress"]["track_code"] == "e04b_synthetic_stress"
    assert tbody["dose_grid_baseline_mm"] == [3.0, 3.0, 3.0]

    demo = client.get("/api/v1/radiotherapy/demo/e04-brain-phantom")
    assert demo.status_code == 200
    dbody = demo.json()
    assert dbody["fairness_audit"]["fairness_verified"] is True
    assert dbody["octave_preflight_3mm"]["octave_int32_index_safe"] is True
    assert dbody["entity2_plan_a"]["feasibility_status"] == "feasible"
    assert dbody["entity3_plan_b"]["feasibility_status"] == "feasible"
    assert dbody["e04b_synthetic_oar_stress"]["feasibility_status"] == "infeasible_oar_violation"
    assert dbody["e04b_synthetic_oar_stress"]["oar_constraints_status"]["Brainstem"]["passed"] is False


def test_e04_colab_manifest_export_and_3entity_dose_import_in_postgres(tmp_path: Path) -> None:
    """Full Phase 7 Exit Gate: .mat + RTSTRUCT -> signed Colab manifest -> Plan A/B/Clinical Gy import + SlicerRT check."""
    settings = get_settings()
    local_store = LocalArtifactStore(settings.local_working_dir)
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "ph", shape_xyz=(44, 44, 32))
    ct_path = Path(ph["saved_paths"]["planning_ct"])

    # Build validated matRad .mat and DICOM RTSTRUCT
    mat_path = tmp_path / "e04_input.mat"
    build_matrad_input_mat(
        ct_path,
        [
            MatRadStructureSpec("BODY", "OAR", mask_path=Path(ph["saved_paths"]["BODY"]), priority=3),
            MatRadStructureSpec("PTV", "TARGET", mask_path=Path(ph["saved_paths"]["PTV"]), priority=1),
            MatRadStructureSpec(
                "BTV_CANDIDATE", "TARGET", mask_path=Path(ph["saved_paths"]["BTV_CANDIDATE"]), priority=1
            ),
            MatRadStructureSpec("Brainstem", "OAR", mask_path=Path(ph["saved_paths"]["Brainstem"]), priority=2),
        ],
        mat_path,
        case_code="E04-LIVE-TEST",
    )
    rtstruct_path = tmp_path / "e04_rtstruct.dcm"
    export_masks_to_dicom_rtstruct(
        ct_path,
        [
            RtStructureInput("PTV", mask_path=Path(ph["saved_paths"]["PTV"]), interpreted_type="PTV"),
            RtStructureInput(
                "BTV_CANDIDATE", mask_path=Path(ph["saved_paths"]["BTV_CANDIDATE"]), interpreted_type="GTV"
            ),
        ],
        rtstruct_path,
        patient_id="E04-LIVE-TEST",
    )

    run_suffix = uuid.uuid4().hex[:8]
    session_factory = get_session_factory()
    created_case_id: uuid.UUID | None = None
    created_subject_id: uuid.UUID | None = None

    try:
        with session_factory() as db:
            ds = db.scalar(select(Dataset).where(Dataset.name == "CFB-GBM"))
            assert ds is not None

            subj = Subject(dataset_id=ds.id, external_subject_id=f"E04-SUBJ-{run_suffix}")
            db.add(subj)
            db.flush()
            created_subject_id = subj.id

            case = Case(
                subject_id=subj.id,
                case_code=f"E04-CASE-{run_suffix}",
                timepoint_label="T0",
                segmentation_ready=True,
                adc_ready=True,
                dose_inspection_ready=True,
                rt_reopt_ready=True,
            )
            db.add(case)
            db.flush()
            created_case_id = case.id

            ct_info = local_store.copy_immutable_file(
                ct_path, f"AI-LATS/test_e04/{run_suffix}/planning_ct.nii.gz"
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
                mime_type="application/gzip",
                is_immutable=True,
            )
            db.add(ct_art)
            db.flush()

            # 1. Export signed Colab manifest + RtStudy + Job
            exported = create_rt_study_and_export_colab_manifest(
                db,
                case=case,
                settings=settings,
                local_store=local_store,
                planning_ct_artifact=ct_art,
                mat_input_path=mat_path,
                rtstruct_path=rtstruct_path,
                track="e04a_matched",
                btv_is_synthetic=False,
            )
            verify_manifest_signature(
                exported["signed_manifest"],
                expected_key_id=settings.manifest_hmac_key_id,
                secret=settings.manifest_hmac_secret,
            )

            # 2. Import paired Plan A, Plan B & Entity 1 Clinical RTDOSE physical dose grids (Gy)
            rt_study = db.get(RtStudy, uuid.UUID(exported["rt_study_id"]))
            assert rt_study is not None

            shared_oars = {"Brainstem": 54.0, "OpticChiasm": 54.0, "OpticNerve_L": 54.0, "OpticNerve_R": 54.0}
            shared_beams = {"modality": "photons", "machine": "Generic", "angles": [0, 40, 80, 120, 160, 200, 240, 280, 320]}
            cfg_a = PairedPlanConfig(
                plan_type="matrad_conventional_plan_a",
                track="e04a_matched",
                engine_name="matRad",
                engine_version="v3.2.3",
                planning_ct_sha256=ct_art.sha256,
                dose_grid_mm=(3.0, 3.0, 3.0),
                fractions=30,
                prescription_gy=60.0,
                boost_gy=None,
                beam_config=shared_beams,
                oar_constraints_gy=shared_oars,
                optimizer_budget={"max_iter": 500},
            )
            cfg_b = PairedPlanConfig(
                plan_type="matrad_adc_sib_plan_b",
                track="e04a_matched",
                engine_name="matRad",
                engine_version="v3.2.3",
                planning_ct_sha256=ct_art.sha256,
                dose_grid_mm=(3.0, 3.0, 3.0),
                fractions=30,
                prescription_gy=60.0,
                boost_gy=70.0,
                beam_config=shared_beams,
                oar_constraints_gy=shared_oars,
                optimizer_budget={"max_iter": 500},
            )

            imported = import_e04_dose_results_into_postgres(
                db,
                rt_study=rt_study,
                local_store=local_store,
                plan_a_dose_nifti_path=Path(ph["saved_paths"]["dose_plan_a_gy"]),
                plan_b_dose_nifti_path=Path(ph["saved_paths"]["dose_plan_b_gy"]),
                structure_masks=ph["structures_e04a"],
                plan_a_config=cfg_a,
                plan_b_config=cfg_b,
                job_id=uuid.UUID(exported["job_id"]),
                clinical_rtdose_nifti_path=Path(ph["saved_paths"]["dose_clinical_gy"]),
            )
            assert imported["fairness_audit"]["fairness_verified"] is True
            assert imported["plans"]["plan_a"]["feasibility_status"] == "feasible"
            assert imported["plans"]["plan_b"]["feasibility_status"] == "feasible"
            assert "clinical_reference" in imported["plans"]

            # 3. Record 3D Slicer + SlicerRT cross-check on Plan B
            plan_b_dose_id = uuid.UUID(imported["plans"]["plan_b"]["dose_result_id"])
            updated_dose = record_slicerrt_cross_check(db, plan_b_dose_id, passed=True)
            assert updated_dose.slicerrt_cross_checked is True

        # 4. Verify live FastAPI GET /cases/{id}/rt-studies returns all 3 separated entities
        client = TestClient(app)
        resp = client.get(f"/api/v1/cases/{created_case_id}/rt-studies")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["studies"]) == 1
        assert len(body["plans"]) == 3
        plan_types = {p["plan_type"] for p in body["plans"]}
        assert plan_types == {
            "clinical_reference_rtdose",
            "matrad_conventional_plan_a",
            "matrad_adc_sib_plan_b",
        }
        plan_b_item = next(p for p in body["plans"] if p["plan_type"] == "matrad_adc_sib_plan_b")
        assert plan_b_item["dose_result"]["slicerrt_cross_checked"] is True
    finally:
        if created_case_id is not None:
            with session_factory() as db:
                db.execute(delete(EvaluationResult).where(EvaluationResult.case_id == created_case_id))
                db.execute(delete(DoseResult).where(DoseResult.case_id == created_case_id))
                db.execute(delete(RtPlan).where(RtPlan.case_id == created_case_id))
                db.execute(delete(RtStudy).where(RtStudy.case_id == created_case_id))
                db.execute(delete(Job).where(Job.case_id == created_case_id))
                db.execute(delete(ArtifactLineage).where(ArtifactLineage.case_id == created_case_id))
                db.execute(delete(Artifact).where(Artifact.case_id == created_case_id))
                db.execute(delete(Case).where(Case.id == created_case_id))
                if created_subject_id is not None:
                    db.execute(delete(Subject).where(Subject.id == created_subject_id))
                db.commit()
