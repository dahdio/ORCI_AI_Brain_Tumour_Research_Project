"""Phase 9 Tier 1 Unit Tests — Patient-Level Biostatistics, Pseudo-Replication Guard & CLAIM 2024."""

from __future__ import annotations

import pytest

from experiments.audit.claim_2024 import (
    build_claim_2024_checklist,
    build_official_claim_2024_44_items,
    render_claim_2024_markdown,
    render_official_claim_2024_markdown,
)
from experiments.biostatistics.patient_stats import (
    PseudoReplicationError,
    assert_unique_patients,
    build_failure_case_audit,
    compute_paired_patient_comparison,
)


def test_patient_independence_blocks_slice_or_duplicate_pseudo_replication() -> None:
    assert_unique_patients(["P001", "P002", "P003"])
    with pytest.raises(PseudoReplicationError, match="duplicate subject_ids"):
        assert_unique_patients(["P001", "P002", "P001"])


def test_paired_wilcoxon_ttest_and_deterministic_bootstrap_95_ci() -> None:
    subjects = [f"UCSF-{i:03d}" for i in range(1, 16)]
    plan_a = [58.5, 59.0, 58.2, 59.4, 58.8, 59.1, 57.9, 58.6, 59.2, 58.4, 59.0, 58.7, 58.3, 59.3, 58.9]
    plan_b = [69.5, 70.1, 68.8, 70.4, 69.9, 70.2, 68.5, 69.7, 70.3, 69.4, 70.0, 69.8, 69.1, 70.5, 69.9]

    r1 = compute_paired_patient_comparison(
        subjects, plan_a, plan_b, metric_name="BTV_D95_Gy", n_bootstrap=1000, seed=42
    )
    r2 = compute_paired_patient_comparison(
        subjects, plan_a, plan_b, metric_name="BTV_D95_Gy", n_bootstrap=1000, seed=42
    )

    assert r1 == r2  # Exact determinism
    assert r1["unit_of_analysis"] == "unique_patient_subject_id"
    assert r1["n_patients"] == 15
    assert r1["paired_difference_b_minus_a"]["mean"] > 10.0
    assert r1["wilcoxon_signed_rank"]["p_value"] < 0.001
    assert r1["paired_t_test"]["p_value"] < 0.001
    ci_lo, ci_hi = r1["bootstrap_95_ci"]["mean_diff_ci_95"]
    assert 9.5 < ci_lo < ci_hi < 12.0


def test_failure_case_audit_and_claim_2024_checklist() -> None:
    recs = [
        {"subject_id": f"S{i:02d}", "case_code": f"C{i:02d}", "status": "feasible", "dice": 0.85 + 0.01 * i}
        for i in range(1, 10)
    ]
    recs.append(
        {
            "subject_id": "S10",
            "case_code": "C10",
            "status": "infeasible_oar_violation",
            "dice": 0.42,
            "reason": "Brainstem Dmax 61.2 Gy > 54.0 Gy",
        }
    )
    audit = build_failure_case_audit(recs, metric_key="dice", lower_is_worse=True, worst_fraction=0.20)
    assert audit["explicit_failures_count"] == 1
    assert audit["explicit_failures"][0]["case_code"] == "C10"
    assert audit["worst_decile_cases"][0]["case_code"] == "C10"

    internal_cl = build_claim_2024_checklist(
        git_commit="abc1234",
        ucsf_total_rows=501,
        ucsf_included_gbm=368,
        ucsf_excluded_count=133,
        cfb_total_patients=264,
        cfb_dose_inspection_ready=194,
        cfb_rt_reopt_ready=0,
        split_sha256="f" * 64,
        test_tiers_passed=5,
    )
    assert internal_cl["total_items_audited"] == 19
    assert internal_cl["verified_count"] >= 18
    md_internal = render_claim_2024_markdown(internal_cl)
    assert "AILATS-R01" in md_internal and "AILATS-R19" in md_internal and "368 unique adult IDH-wt GBM" in md_internal

    official_cl = build_official_claim_2024_44_items(
        git_commit="abc1234",
        ucsf_total_subjects=495,
        ucsf_total_exams=501,
        ucsf_included_unique_patients=368,
        ucsf_excluded_unique_patients=127,
        ucsf_excluded_followup_exams=6,
        cfb_total_patients=264,
        cfb_dose_inspection_ready=194,
        cfb_rt_reopt_ready=0,
        cfb_clinical_plan_recon_ready=0,
        split_sha256="f" * 64,
    )
    assert official_cl["total_items"] == 44
    assert len(official_cl["items"]) == 44
    assert (
        official_cl["verified_count"]
        + official_cl["pending_scientific_execution_count"]
        + official_cl["not_applicable_stage1_count"]
        == 44
    )
    md_official = render_official_claim_2024_markdown(official_cl)
    assert "CLAIM-2024-01" in md_official and "CLAIM-2024-44" in md_official
