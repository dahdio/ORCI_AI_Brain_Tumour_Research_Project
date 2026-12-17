"""PostgreSQL 19 Persistence for Phase 8 Comparative DVH, Sensitivity-Bounded TCP & Validated-Only NTCP."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import DoseResult, EvaluationResult, Experiment, RtPlan


def persist_phase8_comparative_evaluation(
    session: Session,
    *,
    plan_a_dose_result_id: uuid.UUID,
    plan_b_dose_result_id: uuid.UUID,
    comparison_payload: dict[str, Any],
    slicerrt_audit: dict[str, Any] | None = None,
    experiment_code: str = "E04a",
) -> dict[str, Any]:
    """Update DoseResult JSONB fields with locked DVHs, sensitivity TCP & validated NTCP + log EvaluationResult."""
    dr_a = session.get(DoseResult, plan_a_dose_result_id)
    dr_b = session.get(DoseResult, plan_b_dose_result_id)
    if dr_a is None or dr_b is None:
        raise ValueError("Both Plan A and Plan B DoseResult rows must exist before Phase 8 persistence.")
    if dr_a.case_id != dr_b.case_id:
        raise ValueError("Cross-case contamination blocked: Plan A and Plan B belong to different cases.")

    plan_a = session.get(RtPlan, dr_a.rt_plan_id)
    plan_b = session.get(RtPlan, dr_b.rt_plan_id)
    assert plan_a is not None and plan_b is not None

    if plan_a.plan_type == "clinical_reference_rtdose":
        raise ValueError(
            "Clinical RTDOSE (Entity 1) cannot be used as Plan A in paired matRad comparative evaluation."
        )

    dos_a = comparison_payload["plan_a_dosimetry"]
    dos_b = comparison_payload["plan_b_dosimetry"]

    # Enforce hard OAR infeasibility status on RtPlan rows
    plan_a.feasibility_status = dos_a["feasibility_status"]
    plan_b.feasibility_status = dos_b["feasibility_status"]

    # Persist locked cumulative (% & cm^3) + differential DVH & full metrics
    dr_a.dvh_jsonb = dos_a["dvh"]
    dr_a.target_metrics_jsonb = {
        **dos_a["target_metrics"],
        "_normal_brain": dos_a["normal_brain_metrics"],
        "_binning": dos_a["binning"],
    }
    dr_a.oar_constraints_status_jsonb = dos_a["oar_constraints_status"]
    dr_a.tcp_estimates_jsonb = comparison_payload["tcp_sensitivity"]
    dr_a.ntcp_estimates_jsonb = comparison_payload["ntcp_validated_only"]["plan_a"]

    dr_b.dvh_jsonb = dos_b["dvh"]
    dr_b.target_metrics_jsonb = {
        **dos_b["target_metrics"],
        "_normal_brain": dos_b["normal_brain_metrics"],
        "_binning": dos_b["binning"],
    }
    dr_b.oar_constraints_status_jsonb = dos_b["oar_constraints_status"]
    dr_b.tcp_estimates_jsonb = comparison_payload["tcp_sensitivity"]
    dr_b.ntcp_estimates_jsonb = comparison_payload["ntcp_validated_only"]["plan_b"]

    if slicerrt_audit is not None:
        passed = bool(slicerrt_audit.get("cross_check_passed", False))
        dr_a.slicerrt_cross_checked = passed
        dr_b.slicerrt_cross_checked = passed

    exp = session.scalar(select(Experiment).where(Experiment.code == experiment_code))
    if exp is not None:
        session.add(
            EvaluationResult(
                experiment_id=exp.id,
                case_id=dr_b.case_id,
                metric_group=f"phase8_dvh_tcp_ntcp_{uuid.uuid4().hex[:8]}",
                reference_standard="paired_in_silico_plan",
                metrics_jsonb={
                    "plan_a_feasibility": plan_a.feasibility_status,
                    "plan_b_feasibility": plan_b.feasibility_status,
                    "safety_violation_detected": comparison_payload["safety_violation_detected"],
                    "paired_deltas": comparison_payload["paired_deltas"],
                    "tcp_btv_central_delta_pct": (
                        comparison_payload["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"]
                        if comparison_payload["tcp_sensitivity"].get("BTV_CANDIDATE")
                        else None
                    ),
                    "tcp_btv_uncertainty_interval_pct": (
                        comparison_payload["tcp_sensitivity"]["BTV_CANDIDATE"]["uncertainty_interval_delta_tcp_pct"]
                        if comparison_payload["tcp_sensitivity"].get("BTV_CANDIDATE")
                        else None
                    ),
                    "slicerrt_audit": slicerrt_audit,
                },
            )
        )

    session.commit()
    return {
        "case_id": str(dr_b.case_id),
        "plan_a_feasibility": plan_a.feasibility_status,
        "plan_b_feasibility": plan_b.feasibility_status,
        "slicerrt_cross_checked": dr_b.slicerrt_cross_checked,
        "tcp_provenance_persisted": True,
        "ntcp_validated_only_persisted": True,
    }
