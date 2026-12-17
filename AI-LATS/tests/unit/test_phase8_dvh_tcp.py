"""Phase 8 Analytical Unit Tests — Locked-Bin DVH, SlicerRT Cross-Check, LQ+Poisson TCP & Validated-Only NTCP."""

from __future__ import annotations

import numpy as np
import pytest

from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case
from radiotherapy.dvh.engine import (
    DEFAULT_LOCKED_BINNING,
    compare_dvh_against_slicerrt,
    compute_comprehensive_dosimetry,
)
from radiotherapy.radiobiology.ntcp.lkb_ntcp import evaluate_validated_ntcp_suite
from radiotherapy.radiobiology.tcp.poisson_lq import (
    GBM_TCP_SENSITIVITY_SCENARIOS,
    compute_paired_tcp_sensitivity,
    compute_poisson_lq_tcp,
)


def test_locked_bin_cumulative_and_differential_dvh_plus_normal_brain_and_ci_hi() -> None:
    """Verify locked binning, exact % vs cm^3 cumulative/differential DVHs, CI/HI/GI & NormalBrain Vx."""
    ph = build_synthetic_e04_brain_phantom_case()
    sp = tuple(float(s) for s in ph["spacing_mm"])

    dos_a = compute_comprehensive_dosimetry(
        ph["dose_plan_a_gy"], ph["structures_e04a"], sp, prescription_gy=60.0
    )
    dos_b = compute_comprehensive_dosimetry(
        ph["dose_plan_b_gy"], ph["structures_e04a"], sp, prescription_gy=60.0, boost_gy=70.0
    )

    # Identical locked dose axis across Plan A and Plan B
    assert dos_a["binning"] == dos_b["binning"]
    assert dos_a["binning"]["locked"] is True
    assert dos_a["dvh"]["PTV"]["dose_gy"] == dos_b["dvh"]["PTV"]["dose_gy"]
    assert len(dos_a["dvh"]["PTV"]["dose_gy"]) == len(DEFAULT_LOCKED_BINNING.cumulative_edges())

    # Cumulative DVH starts at 100% (at 0 Gy) and is monotonically non-increasing
    cum_pct = dos_b["dvh"]["BTV_CANDIDATE"]["cumulative_pct"]
    cum_cm3 = dos_b["dvh"]["BTV_CANDIDATE"]["cumulative_cm3"]
    assert cum_pct[0] == 100.0
    assert all(cum_pct[i] >= cum_pct[i + 1] for i in range(len(cum_pct) - 1))
    assert abs(cum_cm3[0] - dos_b["dvh"]["BTV_CANDIDATE"]["volume_cm3"]) < 1e-3

    # Differential DVH integrates to ~100%
    bw = DEFAULT_LOCKED_BINNING.bin_width_gy
    diff_integral_pct = sum(dos_b["dvh"]["BTV_CANDIDATE"]["differential_pct_per_gy"]) * bw
    assert 98.0 <= diff_integral_pct <= 102.0

    # Paddick CI, ICRU HI, GI, and NormalBrain explicit % & cm^3
    ptv_m = dos_b["target_metrics"]["PTV"]
    assert 0.0 < ptv_m["paddick_conformity_index"] <= 1.0
    assert ptv_m["homogeneity_index_icru83"] >= 0.0
    assert ptv_m["dose_gradient_index_gi"] is not None and ptv_m["dose_gradient_index_gi"] > 1.0

    nb = dos_b["normal_brain_metrics"]
    assert nb is not None and nb["volume_cm3"] > 0.0
    assert "pct" in nb["vx"]["V30Gy"] and "cm3" in nb["vx"]["V30Gy"]


def test_slicerrt_dvh_cross_check_pass_and_fail_detection() -> None:
    """SlicerRT comparator accepts within-tolerance CSV/dict and flags out-of-tolerance discrepancies."""
    ph = build_synthetic_e04_brain_phantom_case()
    sp = tuple(float(s) for s in ph["spacing_mm"])
    dos_b = compute_comprehensive_dosimetry(
        ph["dose_plan_b_gy"], ph["structures_e04a"], sp, prescription_gy=60.0, boost_gy=70.0
    )

    ptv_d95 = dos_b["target_metrics"]["PTV"]["D95_gy"]
    bs_dmax = dos_b["oar_constraints_status"]["Brainstem"]["Dmax_gy"]

    csv_pass = f"Structure,D95_gy,Dmax_gy\nPTV,{ptv_d95 - 0.12:.2f},\nBrainstem,,{bs_dmax + 0.18:.2f}\n"
    res_pass = compare_dvh_against_slicerrt(dos_b, csv_pass, dose_tolerance_gy=0.50)
    assert res_pass["cross_check_passed"] is True
    assert res_pass["max_dose_abs_diff_gy"] <= 0.20

    csv_fail = f"Structure,D95_gy\nPTV,{ptv_d95 - 2.50:.2f}\n"
    res_fail = compare_dvh_against_slicerrt(dos_b, csv_fail, dose_tolerance_gy=0.50)
    assert res_fail["cross_check_passed"] is False
    assert res_fail["max_dose_abs_diff_gy"] >= 2.40


def test_paired_lq_poisson_tcp_analytical_monotonicity_and_sensitivity_bounds() -> None:
    """Analytical check: higher dose yields higher TCP; Low/Central/High bracket exposes parameter uncertainty."""
    shape = (10, 10, 10)
    mask = np.zeros(shape, dtype=np.uint8)
    mask[2:8, 2:8, 2:8] = 1  # 216 voxels * 0.027 cm^3 = 5.832 cm^3

    dose_60 = np.full(shape, 60.0, dtype=np.float32)
    dose_70 = np.full(shape, 70.0, dtype=np.float32)
    spacing = (3.0, 3.0, 3.0)

    r60 = compute_poisson_lq_tcp(
        dose_60, mask, spacing, fractions=30, params=GBM_TCP_SENSITIVITY_SCENARIOS["central"]
    )
    r70 = compute_poisson_lq_tcp(
        dose_70, mask, spacing, fractions=30, params=GBM_TCP_SENSITIVITY_SCENARIOS["central"]
    )
    assert 0.0 < r60["tcp_fraction"] < r70["tcp_fraction"] <= 1.0

    paired = compute_paired_tcp_sensitivity(
        dose_60, dose_70, mask, spacing, fractions=30, target_name="BTV_CANDIDATE"
    )
    assert paired["identical_assumptions_verified"] is True
    assert paired["central_delta_tcp_pct"] > 0.0
    assert set(paired["scenarios"].keys()) == {"low", "central", "high"}
    # Low bound (more radioresistant) has lower absolute TCP than high bound (more radiosensitive)
    assert paired["scenarios"]["low"]["plan_a_tcp_pct"] < paired["scenarios"]["central"]["plan_a_tcp_pct"]
    assert paired["scenarios"]["central"]["plan_a_tcp_pct"] < paired["scenarios"]["high"]["plan_a_tcp_pct"]
    assert "NOT a validated clinical survival" in paired["scientific_disclaimer"]


def test_validated_only_lkb_ntcp_and_hard_oar_infeasibility_blocking() -> None:
    """LKB NTCP computes ONLY validated QUANTEC organs & regimes; OAR violation blocks 'feasible' label."""
    ph = build_synthetic_e04_brain_phantom_case()
    sp = tuple(float(s) for s in ph["spacing_mm"])

    # Standard 60 Gy / 30 fx (2.0 Gy/fx) computes Brainstem/Chiasm/OpticNerves and defers NormalBrain
    ntcp_std = evaluate_validated_ntcp_suite(
        ph["dose_plan_b_gy"],
        {**ph["structures_e04a"], "NormalBrain": ph["structures_e04a"]["BODY"] & (~ph["structures_e04a"]["PTV"])},
        fractions=30,
        nominal_prescription_gy=60.0,
    )
    assert ntcp_std["organs"]["Brainstem"]["status"] == "computed_validated_lkb"
    assert ntcp_std["organs"]["Brainstem"]["ntcp_pct"] < 5.0
    assert ntcp_std["organs"]["NormalBrain"]["status"] == "not_parameterized_future_extension"
    assert ntcp_std["organs"]["NormalBrain"]["ntcp_pct"] is None

    # Hypofractionated 5-fx SRS (6 Gy/fx) falls outside [1.5, 2.5] Gy/fx -> refuses to extrapolate
    ntcp_hypo = evaluate_validated_ntcp_suite(
        ph["dose_plan_b_gy"], ph["structures_e04a"], fractions=5, nominal_prescription_gy=30.0
    )
    assert ntcp_hypo["organs"]["Brainstem"]["status"] == "not_parameterized_future_extension"

    # Full comparison on E04b OAR-stress phantom MUST hard-block 'feasible' label & raise safety banner
    comp_stress = compare_plan_a_vs_plan_b(
        ph["dose_plan_a_gy"],
        ph["dose_e04b_stress_gy"],
        ph["structures_e04b"],
        sp,
        prescription_gy=60.0,
        boost_gy=70.0,
        fractions=30,
    )
    assert comp_stress["plan_b_feasibility"] == "infeasible_oar_violation"
    assert comp_stress["plan_b_can_label_feasible"] is False
    assert comp_stress["safety_violation_detected"] is True
    assert len(comp_stress["safety_banners"]) >= 1
    assert "dose_slices_2d" in comp_stress and len(comp_stress["dose_slices_2d"]["slices"]) >= 3
