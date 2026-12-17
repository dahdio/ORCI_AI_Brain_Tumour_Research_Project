"""Phase 8 Exit-Gate Integration Tests against Live PostgreSQL 19 + FastAPI Comparative Analytics."""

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
    RtPlan,
    RtStudy,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.main import app
from radiotherapy.comparison.persistence import persist_phase8_comparative_evaluation
from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case
from radiotherapy.planning.e04_protocol import PairedPlanConfig
from radiotherapy.planning.persistence import import_e04_dose_results_into_postgres


def test_phase8_full_comparison_demo_endpoint() -> None:
    """GET /api/v1/comparison/demo/e04-full returns locked DVH, TCP sensitivity, NTCP, dose-diff & SlicerRT pass."""
    client = TestClient(app)
    resp = client.get("/api/v1/comparison/demo/e04-full")
    assert resp.status_code == 200
    data = resp.json()

    assert data["slicerrt_demo_crosscheck"]["cross_check_passed"] is True
    assert data["e04a_feasible"]["plan_b_can_label_feasible"] is True
    assert data["e04a_feasible"]["safety_violation_detected"] is False
    assert data["e04a_feasible"]["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"] > 0.0
    assert (
        data["e04a_feasible"]["ntcp_validated_only"]["plan_b"]["organs"]["NormalBrain"]["status"]
        == "not_parameterized_future_extension"
    )
    assert data["e04b_oar_stress"]["plan_b_feasibility"] == "infeasible_oar_violation"
    assert data["e04b_oar_stress"]["plan_b_can_label_feasible"] is False
    assert data["e04b_oar_stress"]["safety_violation_detected"] is True
    assert len(data["e04a_feasible"]["dose_slices_2d"]["slices"]) >= 3


def test_phase8_postgres_persistence_tcp_ntcp_and_slicerrt_crosscheck_api(tmp_path: Path) -> None:
    """Persist Phase 8 locked DVH, TCP provenance & validated NTCP into PostgreSQL 19 & verify live APIs."""
    settings = get_settings()
    local_store = LocalArtifactStore(settings.local_working_dir)
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "ph", shape_xyz=(44, 44, 32))
    sp = tuple(float(s) for s in ph["spacing_mm"])
    ct_path = Path(ph["saved_paths"]["planning_ct"])

    run_suffix = uuid.uuid4().hex[:8]
    session_factory = get_session_factory()
    created_case_id: uuid.UUID | None = None
    created_subject_id: uuid.UUID | None = None

    try:
        with session_factory() as db:
            ds = db.scalar(select(Dataset).where(Dataset.name == "CFB-GBM"))
            assert ds is not None

            subj = Subject(dataset_id=ds.id, external_subject_id=f"P8-SUBJ-{run_suffix}")
            db.add(subj)
            db.flush()
            created_subject_id = subj.id

            case = Case(
                subject_id=subj.id,
                case_code=f"P8-CASE-{run_suffix}",
                timepoint_label="T0",
                rt_reopt_ready=True,
                dose_inspection_ready=True,
            )
            db.add(case)
            db.flush()
            created_case_id = case.id

            ct_info = local_store.copy_immutable_file(
                ct_path, f"AI-LATS/test_p8/{run_suffix}/planning_ct.nii.gz"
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

            rt_study = RtStudy(
                case_id=case.id,
                track="e04a_matched",
                planning_ct_artifact_id=ct_art.id,
                eligibility_status="rt_reopt_ready",
            )
            db.add(rt_study)
            db.flush()

            shared_oars = {"Brainstem": 54.0, "OpticChiasm": 54.0, "OpticNerve_L": 54.0, "OpticNerve_R": 54.0}
            shared_beams = {"modality": "photons", "machine": "Generic"}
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
                clinical_rtdose_nifti_path=Path(ph["saved_paths"]["dose_clinical_gy"]),
            )
            dr_a_id = uuid.UUID(imported["plans"]["plan_a"]["dose_result_id"])
            dr_b_id = uuid.UUID(imported["plans"]["plan_b"]["dose_result_id"])

            comp = compare_plan_a_vs_plan_b(
                ph["dose_plan_a_gy"],
                ph["dose_plan_b_gy"],
                ph["structures_e04a"],
                sp,
                prescription_gy=60.0,
                boost_gy=70.0,
                fractions=30,
                oar_limits_gy=shared_oars,
                include_2d_slices=False,
            )
            persisted = persist_phase8_comparative_evaluation(
                db,
                plan_a_dose_result_id=dr_a_id,
                plan_b_dose_result_id=dr_b_id,
                comparison_payload=comp,
            )
            assert persisted["tcp_provenance_persisted"] is True
            assert persisted["ntcp_validated_only_persisted"] is True

        # Verify live GET /api/v1/comparison/cases/{case_id} and POST SlicerRT cross-check
        client = TestClient(app)
        c_resp = client.get(f"/api/v1/comparison/cases/{created_case_id}")
        assert c_resp.status_code == 200
        c_body = c_resp.json()
        assert c_body["has_paired_plans"] is True
        assert c_body["entity1_clinical_reference"]["plan_type"] == "clinical_reference_rtdose"
        assert c_body["plan_b"]["tcp_estimates"]["BTV_CANDIDATE"]["central_delta_tcp_pct"] > 0.0
        assert (
            c_body["plan_b"]["ntcp_estimates"]["organs"]["NormalBrain"]["status"]
            == "not_parameterized_future_extension"
        )

        # POST live SlicerRT cross-check against persisted Plan B DoseResult
        ptv_d95 = c_body["plan_b"]["target_metrics"]["PTV"]["D95_gy"]
        sc_resp = client.post(
            f"/api/v1/comparison/dose-results/{dr_b_id}/slicerrt-crosscheck",
            json={"slicerrt_metrics": {"PTV": {"D95_gy": round(ptv_d95 - 0.1, 2)}}},
        )
        assert sc_resp.status_code == 200
        assert sc_resp.json()["cross_check_passed"] is True
        assert sc_resp.json()["slicerrt_cross_checked"] is True
    finally:
        if created_case_id is not None:
            with session_factory() as db:
                db.execute(delete(EvaluationResult).where(EvaluationResult.case_id == created_case_id))
                db.execute(delete(DoseResult).where(DoseResult.case_id == created_case_id))
                db.execute(delete(RtPlan).where(RtPlan.case_id == created_case_id))
                db.execute(delete(RtStudy).where(RtStudy.case_id == created_case_id))
                db.execute(delete(ArtifactLineage).where(ArtifactLineage.case_id == created_case_id))
                db.execute(delete(Artifact).where(Artifact.case_id == created_case_id))
                db.execute(delete(Case).where(Case.id == created_case_id))
                if created_subject_id is not None:
                    db.execute(delete(Subject).where(Subject.id == created_subject_id))
                db.commit()
