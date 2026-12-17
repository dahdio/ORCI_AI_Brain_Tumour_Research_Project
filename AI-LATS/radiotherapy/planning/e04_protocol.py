"""3-Entity E04a (Matched CFB-GBM) & E04b (Synthetic OAR Stress-Test) Protocol Invariants.

Three Strictly Separated Entities (Blueprint Section 1.2 & Phase 7):
  - Entity 1 (`clinical_reference_rtdose`): Original clinical RTDOSE used ONLY for retrospective
    alignment checks and descriptive dose analysis inside the Candidate BTV. NEVER silently
    substituted for matRad Plan A.
  - Entity 2 (`matrad_conventional_plan_a`): Fresh uniform anatomical PTV prescription (e.g. 60 Gy/30 fx)
    + QUANTEC-aligned brain OAR constraints in `matRad v3.2.3`.
  - Entity 3 (`matrad_adc_sib_plan_b`): IDENTICAL `matRad v3.2.3` CT, base structures, machine/beam
    geometry, dose grid, optimization budget, and OAR constraints — adding ONLY the experimental
    Candidate Low-ADC BTV SIB boost objective.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

SIMULATION_DISCLAIMER = "In-Silico Research Simulation Only — Not for Clinical Treatment Delivery"

STANDARD_BRAIN_OAR_CONSTRAINTS_GY: dict[str, dict[str, Any]] = {
    "Brainstem": {"metric": "Dmax", "limit_gy": 54.0, "critical_serial": True, "source": "QUANTEC/RTOG-0825"},
    "OpticChiasm": {"metric": "Dmax", "limit_gy": 54.0, "critical_serial": True, "source": "QUANTEC/RTOG-0825"},
    "OpticNerve_L": {"metric": "Dmax", "limit_gy": 54.0, "critical_serial": True, "source": "QUANTEC/RTOG-0825"},
    "OpticNerve_R": {"metric": "Dmax", "limit_gy": 54.0, "critical_serial": True, "source": "QUANTEC/RTOG-0825"},
    "Cochlea_L": {"metric": "Dmean", "limit_gy": 45.0, "critical_serial": False, "source": "QUANTEC"},
    "Cochlea_R": {"metric": "Dmean", "limit_gy": 45.0, "critical_serial": False, "source": "QUANTEC"},
}


class PairedPlanFairnessError(ValueError):
    """Raised if Plan A and Plan B violate identical engine/CT/beam/grid/OAR fairness controls."""


class TrackGovernanceError(ValueError):
    """Raised if E04a (matched clinical ADC-BTV) and E04b (synthetic OAR stress-test) are mixed."""


@dataclass(frozen=True)
class PairedPlanConfig:
    plan_type: Literal["matrad_conventional_plan_a", "matrad_adc_sib_plan_b"]
    track: Literal["e04a_matched", "e04b_synthetic_stress", "tg119_smoke"]
    engine_name: str
    engine_version: str
    planning_ct_sha256: str
    dose_grid_mm: tuple[float, float, float]
    fractions: int
    prescription_gy: float
    boost_gy: float | None
    beam_config: dict[str, Any] = field(default_factory=dict)
    oar_constraints_gy: dict[str, float] = field(default_factory=dict)
    optimizer_budget: dict[str, Any] = field(default_factory=dict)


def assert_track_separation(
    track: Literal["e04a_matched", "e04b_synthetic_stress", "tg119_smoke"],
    *,
    btv_is_synthetic: bool,
) -> None:
    """Enforce strict separation between E04a matched ADC-BTV and E04b Burdenko synthetic OAR stress-test."""
    if track == "e04a_matched" and btv_is_synthetic:
        raise TrackGovernanceError(
            "Track violation: Synthetic BTVs are STRICTLY PROHIBITED in E04a matched cohort. "
            "Use track='e04b_synthetic_stress' instead."
        )
    if track == "e04b_synthetic_stress" and not btv_is_synthetic:
        raise TrackGovernanceError(
            "Track violation: E04b is strictly reserved for labelled synthetic BTV OAR stress-testing, "
            "not ADC-derived BTVs."
        )


def assert_paired_plan_fairness(plan_a: PairedPlanConfig, plan_b: PairedPlanConfig) -> dict[str, Any]:
    """Verify Plan A & Plan B share identical physics, geometry, machine, grid, budget & OAR constraints."""
    if plan_a.plan_type != "matrad_conventional_plan_a":
        raise PairedPlanFairnessError(f"Expected plan_a type matrad_conventional_plan_a, got {plan_a.plan_type}")
    if plan_b.plan_type != "matrad_adc_sib_plan_b":
        raise PairedPlanFairnessError(f"Expected plan_b type matrad_adc_sib_plan_b, got {plan_b.plan_type}")

    mismatches: list[str] = []
    if plan_a.track != plan_b.track:
        mismatches.append(f"track: {plan_a.track} != {plan_b.track}")
    if plan_a.engine_name != plan_b.engine_name or plan_a.engine_version != plan_b.engine_version:
        mismatches.append(
            f"engine: {plan_a.engine_name} {plan_a.engine_version} != {plan_b.engine_name} {plan_b.engine_version}"
        )
    if plan_a.planning_ct_sha256 != plan_b.planning_ct_sha256:
        mismatches.append("planning_ct_sha256 differs between Plan A and Plan B")
    if list(plan_a.dose_grid_mm) != list(plan_b.dose_grid_mm):
        mismatches.append(f"dose_grid_mm: {plan_a.dose_grid_mm} != {plan_b.dose_grid_mm}")
    if plan_a.fractions != plan_b.fractions:
        mismatches.append(f"fractions: {plan_a.fractions} != {plan_b.fractions}")
    if abs(plan_a.prescription_gy - plan_b.prescription_gy) > 1e-6:
        mismatches.append(f"base prescription_gy: {plan_a.prescription_gy} != {plan_b.prescription_gy}")
    if plan_a.beam_config != plan_b.beam_config:
        mismatches.append("beam_config differs between Plan A and Plan B")
    if plan_a.oar_constraints_gy != plan_b.oar_constraints_gy:
        mismatches.append("oar_constraints_gy differs between Plan A and Plan B")
    if plan_a.optimizer_budget != plan_b.optimizer_budget:
        mismatches.append("optimizer_budget differs between Plan A and Plan B")

    if plan_a.boost_gy is not None and plan_a.boost_gy > plan_a.prescription_gy:
        mismatches.append("Plan A must be uniform anatomical PTV reference without SIB boost")
    if plan_b.boost_gy is None or plan_b.boost_gy <= plan_b.prescription_gy:
        mismatches.append("Plan B must define a Candidate BTV SIB boost > base PTV prescription")

    if mismatches:
        raise PairedPlanFairnessError(
            "Paired E04 Plan A vs. Plan B fairness check FAILED: " + "; ".join(mismatches)
        )

    return {
        "fairness_verified": True,
        "shared_engine": f"{plan_a.engine_name} {plan_a.engine_version}",
        "shared_ct_sha256": plan_a.planning_ct_sha256,
        "shared_dose_grid_mm": list(plan_a.dose_grid_mm),
        "shared_fractions": plan_a.fractions,
        "shared_oar_constraints_gy": plan_a.oar_constraints_gy,
        "experimental_delta": (
            f"Plan B adds Candidate BTV SIB objective ({plan_b.boost_gy:.1f} Gy) "
            f"over identical Plan A base ({plan_a.prescription_gy:.1f} Gy)"
        ),
    }
