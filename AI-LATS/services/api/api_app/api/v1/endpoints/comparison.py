"""Phase 8 FastAPI Endpoints: Comparative DVH, Sensitivity-Bounded TCP, Validated-Only NTCP & SlicerRT Cross-Check."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import Case, DoseResult, RtPlan
from api_app.dependencies import provide_db
from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import (
    build_synthetic_e04_brain_phantom_case,
    inspect_clinical_rtdose_on_btv,
)
from radiotherapy.dvh.engine import compare_dvh_against_slicerrt
from radiotherapy.planning.e04_protocol import SIMULATION_DISCLAIMER

router = APIRouter(tags=["comparison"])


class CaseComparisonResponse(BaseModel):
    case_id: uuid.UUID
    case_code: str
    has_paired_plans: bool
    simulation_disclaimer: str
    entity1_clinical_reference: dict[str, Any] | None = None
    plan_a: dict[str, Any] | None = None
    plan_b: dict[str, Any] | None = None
    safety_violation_detected: bool = False
    safety_banners: list[str] = Field(default_factory=list)


class SlicerRtCrossCheckRequest(BaseModel):
    slicerrt_csv: str | None = None
    slicerrt_metrics: dict[str, dict[str, float]] | None = None
    dose_tolerance_gy: float = Field(default=0.50, gt=0.0, le=5.0)
    volume_tolerance_pct: float = Field(default=1.0, gt=0.0, le=10.0)


class E04FullComparisonDemoResponse(BaseModel):
    phantom_id: str
    simulation_disclaimer: str
    evidence_label: str
    entity1_clinical_reference: dict[str, Any]
    e04a_feasible: dict[str, Any]
    e04b_oar_stress: dict[str, Any]
    slicerrt_demo_crosscheck: dict[str, Any]
    paired_dot_plot_demo: list[dict[str, Any]]


@router.get("/comparison/cases/{case_id}", response_model=CaseComparisonResponse)
def get_case_plan_comparison(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> CaseComparisonResponse:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    plans = list(
        db.scalars(
            select(RtPlan).where(RtPlan.case_id == case.id).order_by(RtPlan.created_at.desc())
        ).all()
    )

    def _pack(plan: RtPlan | None) -> dict[str, Any] | None:
        if plan is None:
            return None
        dr = db.scalar(
            select(DoseResult)
            .where(DoseResult.rt_plan_id == plan.id)
            .order_by(DoseResult.created_at.desc())
        )
        return {
            "rt_plan_id": str(plan.id),
            "plan_type": plan.plan_type,
            "engine_name": plan.engine_name,
            "engine_version": plan.engine_version,
            "prescription_gy": plan.prescription_gy,
            "boost_gy": plan.boost_gy,
            "fractions": plan.fractions,
            "feasibility_status": plan.feasibility_status,
            "is_stale": plan.is_stale,
            "dose_result_id": str(dr.id) if dr else None,
            "dvh": dr.dvh_jsonb if dr else {},
            "target_metrics": dr.target_metrics_jsonb if dr else {},
            "oar_constraints_status": dr.oar_constraints_status_jsonb if dr else {},
            "tcp_estimates": dr.tcp_estimates_jsonb if dr else {},
            "ntcp_estimates": dr.ntcp_estimates_jsonb if dr else {},
            "slicerrt_cross_checked": bool(dr.slicerrt_cross_checked) if dr else False,
        }

    e1_plan = next((p for p in plans if p.plan_type == "clinical_reference_rtdose"), None)
    plan_a = next((p for p in plans if p.plan_type == "matrad_conventional_plan_a"), None)
    plan_b = next((p for p in plans if p.plan_type == "matrad_adc_sib_plan_b"), None)

    banners: list[str] = []
    violation = False
    for p in (plan_a, plan_b):
        if p and p.feasibility_status == "infeasible_oar_violation":
            violation = True
            banners.append(
                f"INFEASIBLE PLAN — {p.plan_type} violated a critical serial OAR constraint and cannot be labelled feasible."
            )
        if p and p.is_stale:
            banners.append(f"STALE PLAN — {p.plan_type} predates the latest Candidate BTV update.")

    return CaseComparisonResponse(
        case_id=case.id,
        case_code=case.case_code,
        has_paired_plans=bool(plan_a and plan_b),
        simulation_disclaimer=SIMULATION_DISCLAIMER,
        entity1_clinical_reference=_pack(e1_plan),
        plan_a=_pack(plan_a),
        plan_b=_pack(plan_b),
        safety_violation_detected=violation,
        safety_banners=banners,
    )


@router.post("/comparison/dose-results/{dose_result_id}/slicerrt-crosscheck")
def run_slicerrt_dvh_crosscheck(
    dose_result_id: uuid.UUID,
    payload: SlicerRtCrossCheckRequest,
    db: Session = Depends(provide_db),
) -> dict[str, Any]:
    """Cross-check persisted AI-LATS DoseResult metrics against 3D Slicer / SlicerRT reference export."""
    dr = db.get(DoseResult, dose_result_id)
    if dr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="DoseResult not found")

    ref: dict[str, dict[str, float]] | str | None = payload.slicerrt_csv or payload.slicerrt_metrics
    if not ref:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either slicerrt_csv or slicerrt_metrics for SlicerRT DVH cross-check.",
        )

    ailats_struct = {
        "target_metrics": {k: v for k, v in dr.target_metrics_jsonb.items() if not k.startswith("_")},
        "normal_brain_metrics": dr.target_metrics_jsonb.get("_normal_brain"),
        "oar_constraints_status": dr.oar_constraints_status_jsonb,
    }
    audit = compare_dvh_against_slicerrt(
        ailats_struct,
        ref,
        dose_tolerance_gy=payload.dose_tolerance_gy,
        volume_tolerance_pct=payload.volume_tolerance_pct,
    )
    dr.slicerrt_cross_checked = bool(audit["cross_check_passed"])
    db.commit()
    return {"dose_result_id": str(dr.id), "slicerrt_cross_checked": dr.slicerrt_cross_checked, **audit}


@router.get("/comparison/demo/e04-full", response_model=E04FullComparisonDemoResponse)
def get_phase8_full_comparison_demo() -> E04FullComparisonDemoResponse:
    """Interactive Phase 8 Comparative Analytics Demo (Locked DVH, TCP Sensitivity, Validated NTCP & Dose Diff)."""
    ph = build_synthetic_e04_brain_phantom_case()
    spacing = tuple(float(s) for s in ph["spacing_mm"])
    oars = {"Brainstem": 54.0, "OpticChiasm": 54.0, "OpticNerve_L": 54.0, "OpticNerve_R": 54.0}

    e1 = inspect_clinical_rtdose_on_btv(
        ph["dose_clinical_gy"],
        ph["structures_e04a"]["BTV_CANDIDATE"],
        ph["structures_e04a"]["PTV"],
        spacing,
        nominal_prescription_gy=60.0,
    )

    e04a = compare_plan_a_vs_plan_b(
        ph["dose_plan_a_gy"],
        ph["dose_plan_b_gy"],
        ph["structures_e04a"],
        spacing,
        prescription_gy=60.0,
        boost_gy=70.0,
        fractions=30,
        oar_limits_gy=oars,
        include_2d_slices=True,
    )

    e04b = compare_plan_a_vs_plan_b(
        ph["dose_plan_a_gy"],
        ph["dose_e04b_stress_gy"],
        ph["structures_e04b"],
        spacing,
        prescription_gy=60.0,
        boost_gy=70.0,
        fractions=30,
        oar_limits_gy=oars,
        include_2d_slices=True,
    )

    # SlicerRT reference verification example (within 0.12 Gy tolerance on E04a Plan B)
    pb_t = e04a["plan_b_dosimetry"]["target_metrics"]
    pb_o = e04a["plan_b_dosimetry"]["oar_constraints_status"]
    slicer_ref = {
        "PTV": {
            "D95_gy": round(pb_t["PTV"]["D95_gy"] - 0.08, 2),
            "Dmean_gy": round(pb_t["PTV"]["Dmean_gy"] + 0.05, 2),
        },
        "BTV_CANDIDATE": {
            "D95_gy": round(pb_t["BTV_CANDIDATE"]["D95_gy"] - 0.10, 2),
            "Dmean_gy": round(pb_t["BTV_CANDIDATE"]["Dmean_gy"] + 0.04, 2),
        },
        "Brainstem": {
            "Dmax_gy": round(pb_o["Brainstem"]["Dmax_gy"] + 0.12, 2),
        },
    }
    slicer_audit = compare_dvh_against_slicerrt(e04a["plan_b_dosimetry"], slicer_ref, dose_tolerance_gy=0.50)

    # Paired synthetic verification dot-plot (strictly labelled synthetic verification scenarios — NOT real patients)
    btv_a_d95 = e04a["plan_a_dosimetry"]["target_metrics"]["BTV_CANDIDATE"]["D95_gy"]
    btv_b_d95 = e04a["plan_b_dosimetry"]["target_metrics"]["BTV_CANDIDATE"]["D95_gy"]
    bs_a = e04a["plan_a_dosimetry"]["oar_constraints_status"]["Brainstem"]["Dmax_gy"]
    bs_b = e04a["plan_b_dosimetry"]["oar_constraints_status"]["Brainstem"]["Dmax_gy"]
    bs_b_stress = e04b["plan_b_dosimetry"]["oar_constraints_status"]["Brainstem"]["Dmax_gy"]
    tcp_delta_a = e04a["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"]
    tcp_delta_b = e04b["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"]

    dot_plot = [
        {
            "case_label": "SYNTH-E04a (Frontal Feasible)",
            "track": "e04a_matched",
            "feasible": True,
            "plan_a_btv_d95_gy": btv_a_d95,
            "plan_b_btv_d95_gy": btv_b_d95,
            "plan_a_brainstem_dmax_gy": bs_a,
            "plan_b_brainstem_dmax_gy": bs_b,
            "central_delta_tcp_pct": tcp_delta_a,
        },
        {
            "case_label": "SYNTH-E04b (Brainstem Stress)",
            "track": "e04b_synthetic_stress",
            "feasible": False,
            "plan_a_btv_d95_gy": btv_a_d95,
            "plan_b_btv_d95_gy": e04b["plan_b_dosimetry"]["target_metrics"]["BTV_CANDIDATE"]["D95_gy"],
            "plan_a_brainstem_dmax_gy": bs_a,
            "plan_b_brainstem_dmax_gy": bs_b_stress,
            "central_delta_tcp_pct": tcp_delta_b,
        },
    ]

    return E04FullComparisonDemoResponse(
        phantom_id=ph["phantom_id"],
        simulation_disclaimer=SIMULATION_DISCLAIMER,
        evidence_label="In-Silico Synthetic Verification Phantom — Phase 8 Comparative Analytics Demo (Not Clinical Patient Results)",
        entity1_clinical_reference=e1,
        e04a_feasible=e04a,
        e04b_oar_stress=e04b,
        slicerrt_demo_crosscheck=slicer_audit,
        paired_dot_plot_demo=dot_plot,
    )
