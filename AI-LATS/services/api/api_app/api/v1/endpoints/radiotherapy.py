"""Phase 7 FastAPI Endpoints: 3-Entity E04a/E04b Radiotherapy Simulation, Track Governance & Brain Phantom Demo."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import (
    Case,
    Dataset,
    DoseResult,
    RtPlan,
    RtStudy,
    Subject,
)
from api_app.dependencies import provide_db, provide_settings
from radiotherapy.adapters.matrad.mat_builder import estimate_octave_32bit_preflight
from radiotherapy.dose_analysis.metrics import (
    build_synthetic_e04_brain_phantom_case,
    evaluate_dose_grid_against_structures,
    inspect_clinical_rtdose_on_btv,
)
from radiotherapy.planning.e04_protocol import (
    PairedPlanConfig,
    SIMULATION_DISCLAIMER,
    STANDARD_BRAIN_OAR_CONSTRAINTS_GY,
    assert_paired_plan_fairness,
)

router = APIRouter(tags=["radiotherapy"])


class CaseRtStudiesResponse(BaseModel):
    case_id: uuid.UUID
    case_code: str
    dose_inspection_ready: bool
    rt_reopt_ready: bool
    clinical_plan_reconstruction_ready: bool
    simulation_disclaimer: str
    studies: list[dict[str, Any]]
    plans: list[dict[str, Any]]


class RtTracksSummaryResponse(BaseModel):
    simulation_disclaimer: str
    engine_target: str
    dose_grid_baseline_mm: list[float]
    e04a_matched: dict[str, Any]
    e04b_synthetic_stress: dict[str, Any]


class ExportRtManifestRequest(BaseModel):
    track: Literal["e04a_matched", "e04b_synthetic_stress"] = "e04a_matched"
    btv_is_synthetic: bool = False
    dose_grid_mm: list[float] = Field(default_factory=lambda: [3.0, 3.0, 3.0])
    prescription_gy: float = Field(default=60.0, gt=0.0, le=80.0)
    boost_gy: float = Field(default=70.0, gt=0.0, le=90.0)
    fractions: int = Field(default=30, ge=1, le=45)


class E04BrainPhantomDemoResponse(BaseModel):
    phantom_id: str
    simulation_disclaimer: str
    evidence_label: str
    engine_target: str
    octave_preflight_3mm: dict[str, Any]
    fairness_audit: dict[str, Any]
    entity1_clinical_rtdose: dict[str, Any]
    entity2_plan_a: dict[str, Any]
    entity3_plan_b: dict[str, Any]
    e04b_synthetic_oar_stress: dict[str, Any]


@router.get("/cases/{case_id}/rt-studies", response_model=CaseRtStudiesResponse)
def get_case_rt_studies(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> CaseRtStudiesResponse:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    studies = list(
        db.scalars(
            select(RtStudy).where(RtStudy.case_id == case.id).order_by(RtStudy.created_at.desc())
        ).all()
    )
    plans = list(
        db.scalars(
            select(RtPlan).where(RtPlan.case_id == case.id).order_by(RtPlan.created_at.desc())
        ).all()
    )

    plan_items: list[dict[str, Any]] = []
    for p in plans:
        dose_res = db.scalar(
            select(DoseResult)
            .where(DoseResult.rt_plan_id == p.id)
            .order_by(DoseResult.created_at.desc())
        )
        plan_items.append(
            {
                "id": str(p.id),
                "rt_study_id": str(p.rt_study_id),
                "plan_type": p.plan_type,
                "entity_label": (
                    "Entity 1 — Clinical RTDOSE Reference (Retrospective Only)"
                    if p.plan_type == "clinical_reference_rtdose"
                    else "Entity 2 — matRad Plan A (Conventional Uniform PTV)"
                    if p.plan_type == "matrad_conventional_plan_a"
                    else "Entity 3 — matRad Plan B (ADC-Guided Candidate BTV SIB)"
                ),
                "engine_name": p.engine_name,
                "engine_version": p.engine_version,
                "prescription_gy": p.prescription_gy,
                "boost_gy": p.boost_gy,
                "fractions": p.fractions,
                "dose_grid_mm": p.dose_grid_mm_jsonb,
                "feasibility_status": p.feasibility_status,
                "is_stale": p.is_stale,
                "created_at": p.created_at.isoformat(),
                "dose_result": (
                    {
                        "id": str(dose_res.id),
                        "dose_grid_artifact_id": str(dose_res.dose_grid_artifact_id),
                        "download_url": f"/api/v1/artifacts/{dose_res.dose_grid_artifact_id}/download",
                        "target_metrics": dose_res.target_metrics_jsonb,
                        "oar_constraints_status": dose_res.oar_constraints_status_jsonb,
                        "dvh": dose_res.dvh_jsonb,
                        "slicerrt_cross_checked": dose_res.slicerrt_cross_checked,
                    }
                    if dose_res
                    else None
                ),
            }
        )

    return CaseRtStudiesResponse(
        case_id=case.id,
        case_code=case.case_code,
        dose_inspection_ready=bool(case.dose_inspection_ready),
        rt_reopt_ready=bool(case.rt_reopt_ready),
        clinical_plan_reconstruction_ready=bool(case.clinical_plan_reconstruction_ready),
        simulation_disclaimer=SIMULATION_DISCLAIMER,
        studies=[
            {
                "id": str(s.id),
                "track": s.track,
                "eligibility_status": s.eligibility_status,
                "planning_ct_artifact_id": str(s.planning_ct_artifact_id),
                "rtstruct_artifact_id": str(s.rtstruct_artifact_id) if s.rtstruct_artifact_id else None,
                "clinical_rtdose_artifact_id": str(s.clinical_rtdose_artifact_id)
                if s.clinical_rtdose_artifact_id
                else None,
                "metadata": s.metadata_jsonb,
                "created_at": s.created_at.isoformat(),
            }
            for s in studies
        ],
        plans=plan_items,
    )


@router.post("/cases/{case_id}/rt-studies/export-manifest")
def gate_case_rt_manifest_export(
    case_id: uuid.UUID,
    payload: ExportRtManifestRequest,
    db: Session = Depends(provide_db),
) -> dict[str, Any]:
    """Server-side eligibility & dataset cloud-export gate before generating Colab matRad manifests."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    subj = db.get(Subject, case.subject_id)
    ds = db.get(Dataset, subj.dataset_id) if subj else None
    if ds is None or not ds.cloud_export_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cloud Colab export blocked for {case.case_code}: dataset cloud_export_allowed is FALSE.",
        )

    if payload.track == "e04a_matched" and payload.btv_is_synthetic:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Synthetic BTVs are prohibited in E04a matched cohort; use e04b_synthetic_stress.",
        )

    if payload.track == "e04a_matched" and not case.rt_reopt_ready:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Case {case.case_code} is not rt_reopt_ready. An ADC volume alone cannot provide "
                "physical electron-density/CT information for radiotherapy dose calculation; compatible "
                "planning CT, structures, rigid MRI-CT fusion, and Candidate BTV are required."
            ),
        )

    return {
        "eligible": True,
        "case_code": case.case_code,
        "track": payload.track,
        "message": "Case passed server-side RT eligibility and cloud export governance checks.",
    }


@router.get("/radiotherapy/tracks", response_model=RtTracksSummaryResponse)
def get_radiotherapy_tracks_summary(db: Session = Depends(provide_db)) -> RtTracksSummaryResponse:
    """Strictly separated E04a (matched CFB-GBM) vs E04b (Burdenko synthetic OAR stress-test) summary."""
    dose_insp = db.scalar(select(func.count(Case.id)).where(Case.dose_inspection_ready.is_(True))) or 0
    rt_reopt = db.scalar(select(func.count(Case.id)).where(Case.rt_reopt_ready.is_(True))) or 0
    e04a_studies = db.scalar(select(func.count(RtStudy.id)).where(RtStudy.track == "e04a_matched")) or 0
    e04b_studies = (
        db.scalar(select(func.count(RtStudy.id)).where(RtStudy.track == "e04b_synthetic_stress")) or 0
    )

    return RtTracksSummaryResponse(
        simulation_disclaimer=SIMULATION_DISCLAIMER,
        engine_target="matRad v3.2.3 (GNU Octave 8.4 on Colab CPU; MATLAB fallback if blocked)",
        dose_grid_baseline_mm=[3.0, 3.0, 3.0],
        e04a_matched={
            "track_code": "e04a_matched",
            "title": "E04a — Matched CFB-GBM 3-Entity In-Silico Comparison",
            "btv_source": "Calibrated ADC-derived Candidate BTV (never synthetic)",
            "dose_inspection_ready_cases": int(dose_insp),
            "rt_reopt_ready_cases": int(rt_reopt),
            "persisted_rt_studies": int(e04a_studies),
            "entities": [
                "Entity 1: Clinical RTDOSE Reference (retrospective inspection only)",
                "Entity 2: matRad Plan A (fresh uniform anatomical PTV)",
                "Entity 3: matRad Plan B (identical matRad config + Candidate BTV SIB)",
            ],
        },
        e04b_synthetic_stress={
            "track_code": "e04b_synthetic_stress",
            "title": "E04b — Burdenko Optional OAR Proximity Stress-Test (Strictly Separated)",
            "btv_source": "Labelled synthetic BTV (NEVER mixed into E04a clinical cohort)",
            "purpose": "Verify brainstem, optic chiasm, and optic nerve constraints & infeasible_oar_violation reporting.",
            "persisted_rt_studies": int(e04b_studies),
            "oar_constraints_gy": STANDARD_BRAIN_OAR_CONSTRAINTS_GY,
        },
    )


@router.get("/radiotherapy/demo/e04-brain-phantom", response_model=E04BrainPhantomDemoResponse)
def get_e04_brain_phantom_demo(
    _settings: Settings = Depends(provide_settings),
) -> E04BrainPhantomDemoResponse:
    """Interactive In-Silico 3-Entity E04a + E04b OAR Stress-Test Verification Phantom Demo."""
    ph = build_synthetic_e04_brain_phantom_case()
    spacing = tuple(float(s) for s in ph["spacing_mm"])
    shape = tuple(int(s) for s in ph["shape_xyz"])

    preflight = estimate_octave_32bit_preflight(shape, spacing, dose_grid_mm=(3.0, 3.0, 3.0))

    shared_oars = {"Brainstem": 54.0, "OpticChiasm": 54.0, "OpticNerve_L": 54.0, "OpticNerve_R": 54.0}
    shared_beams = {"modality": "photons", "machine": "Generic", "gantry_angles": [0, 40, 80, 120, 160, 200, 240, 280, 320], "bixel_width_mm": 5.0}
    shared_budget = {"optimizer": "IPOPT", "max_iter": 500, "run_dao": False}
    ct_hash_demo = "a" * 64

    cfg_a = PairedPlanConfig(
        plan_type="matrad_conventional_plan_a",
        track="e04a_matched",
        engine_name="matRad",
        engine_version="v3.2.3",
        planning_ct_sha256=ct_hash_demo,
        dose_grid_mm=(3.0, 3.0, 3.0),
        fractions=30,
        prescription_gy=60.0,
        boost_gy=None,
        beam_config=shared_beams,
        oar_constraints_gy=shared_oars,
        optimizer_budget=shared_budget,
    )
    cfg_b = PairedPlanConfig(
        plan_type="matrad_adc_sib_plan_b",
        track="e04a_matched",
        engine_name="matRad",
        engine_version="v3.2.3",
        planning_ct_sha256=ct_hash_demo,
        dose_grid_mm=(3.0, 3.0, 3.0),
        fractions=30,
        prescription_gy=60.0,
        boost_gy=70.0,
        beam_config=shared_beams,
        oar_constraints_gy=shared_oars,
        optimizer_budget=shared_budget,
    )
    fairness = assert_paired_plan_fairness(cfg_a, cfg_b)

    e1 = inspect_clinical_rtdose_on_btv(
        ph["dose_clinical_gy"],
        ph["structures_e04a"]["BTV_CANDIDATE"],
        ph["structures_e04a"]["PTV"],
        spacing,
        nominal_prescription_gy=60.0,
    )
    e2 = evaluate_dose_grid_against_structures(
        ph["dose_plan_a_gy"],
        ph["structures_e04a"],
        spacing,
        prescription_gy=60.0,
        boost_gy=None,
        oar_limits_gy=shared_oars,
    )
    e3 = evaluate_dose_grid_against_structures(
        ph["dose_plan_b_gy"],
        ph["structures_e04a"],
        spacing,
        prescription_gy=60.0,
        boost_gy=70.0,
        oar_limits_gy=shared_oars,
    )
    e04b = evaluate_dose_grid_against_structures(
        ph["dose_e04b_stress_gy"],
        ph["structures_e04b"],
        spacing,
        prescription_gy=60.0,
        boost_gy=70.0,
        oar_limits_gy=shared_oars,
    )

    return E04BrainPhantomDemoResponse(
        phantom_id=ph["phantom_id"],
        simulation_disclaimer=SIMULATION_DISCLAIMER,
        evidence_label="Synthetic Verification Brain Phantom (In-Silico Demo — Not Clinical Patient Results)",
        engine_target="matRad v3.2.3 · GNU Octave 8.4 · 3.0 mm isotropic baseline",
        octave_preflight_3mm=asdict(preflight),
        fairness_audit=fairness,
        entity1_clinical_rtdose=e1,
        entity2_plan_a=e2,
        entity3_plan_b=e3,
        e04b_synthetic_oar_stress={
            "track": "e04b_synthetic_stress",
            "scenario": "Synthetic BTV abutting Brainstem (OAR proximity stress test)",
            "btv_is_synthetic": True,
            **e04b,
        },
    )
