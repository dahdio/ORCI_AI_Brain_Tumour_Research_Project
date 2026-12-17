"""Validated-Only Lyman-Kutcher-Burman (LKB) NTCP Engine (Phase 8).

Scientific Honesty Policy:
- Compute NTCP ONLY for organs/endpoints that have validated, fractionation-matched QUANTEC
  LKB parameters (`Brainstem`, `OpticChiasm`, `OpticNerve_L`, `OpticNerve_R`) under conventional
  fractionation (`1.5 <= nominal_d_per_fx <= 2.5 Gy`, EQD2-corrected with alpha/beta = 2.0 Gy).
- For any organ without validated fractionation-matched parameters (e.g., `NormalBrain`,
  `Cochlea_L`, `Cochlea_R`, `Hippocampus`) OR outside the validated fractionation regime,
  NEVER fabricate an NTCP value — explicitly report `status = 'not_parameterized_future_extension'`
  and defer to physical OAR dose-volume constraints.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class LkbParameterSet:
    organ: str
    endpoint: str
    td50_gy: float
    m: float
    n: float
    alpha_beta_gy: float
    validated_fx_dose_range_gy: tuple[float, float]
    citation: str


VALIDATED_QUANTEC_LKB_PARAMS: dict[str, LkbParameterSet] = {
    "Brainstem": LkbParameterSet(
        organ="Brainstem",
        endpoint="Permanent Cranial Neuropathy / Necrosis (Grade >= 3)",
        td50_gy=65.0,
        m=0.14,
        n=0.16,
        alpha_beta_gy=2.0,
        validated_fx_dose_range_gy=(1.5, 2.5),
        citation="Mayo C et al., QUANTEC Brainstem, Int J Radiat Oncol Biol Phys. 2010;76(3 Suppl):S36-S41; Burman et al. 1991",
    ),
    "OpticChiasm": LkbParameterSet(
        organ="OpticChiasm",
        endpoint="Radiation-Induced Optic Neuropathy (RION)",
        td50_gy=65.0,
        m=0.14,
        n=0.25,
        alpha_beta_gy=2.0,
        validated_fx_dose_range_gy=(1.5, 2.5),
        citation="Mayo C et al., QUANTEC Optic Nerve/Chiasm, Int J Radiat Oncol Biol Phys. 2010;76(3 Suppl):S28-S35; Burman et al. 1991",
    ),
    "OpticNerve_L": LkbParameterSet(
        organ="OpticNerve_L",
        endpoint="Radiation-Induced Optic Neuropathy (RION)",
        td50_gy=65.0,
        m=0.14,
        n=0.25,
        alpha_beta_gy=2.0,
        validated_fx_dose_range_gy=(1.5, 2.5),
        citation="Mayo C et al., QUANTEC Optic Nerve/Chiasm, Int J Radiat Oncol Biol Phys. 2010;76(3 Suppl):S28-S35; Burman et al. 1991",
    ),
    "OpticNerve_R": LkbParameterSet(
        organ="OpticNerve_R",
        endpoint="Radiation-Induced Optic Neuropathy (RION)",
        td50_gy=65.0,
        m=0.14,
        n=0.25,
        alpha_beta_gy=2.0,
        validated_fx_dose_range_gy=(1.5, 2.5),
        citation="Mayo C et al., QUANTEC Optic Nerve/Chiasm, Int J Radiat Oncol Biol Phys. 2010;76(3 Suppl):S28-S35; Burman et al. 2010",
    ),
}


def _norm_cdf(t: float) -> float:
    return 0.5 * (1.0 + math.erf(t / math.sqrt(2.0)))


def _compute_lkb_ntcp_single(
    dose_gy: np.ndarray,
    organ_mask: np.ndarray,
    *,
    fractions: int,
    params: LkbParameterSet,
) -> dict[str, Any]:
    vals = dose_gy[organ_mask.astype(bool)].astype(np.float64)
    vals = vals[np.isfinite(vals)]
    if vals.size == 0:
        return {
            "status": "not_evaluated_empty_mask",
            "ntcp_pct": None,
            "geud_eqd2_gy": None,
            "parameters": asdict(params),
        }

    # Voxel-wise EQD2 conversion using organ late-responding alpha/beta
    d_fx = vals / float(fractions)
    eqd2 = vals * (d_fx + params.alpha_beta_gy) / (2.0 + params.alpha_beta_gy)
    inv_n = 1.0 / params.n
    # Generalized Equivalent Uniform Dose (gEUD)
    geud = float((np.mean(np.power(np.maximum(eqd2, 0.0), inv_n))) ** params.n)
    t_val = (geud - params.td50_gy) / (params.m * params.td50_gy)
    ntcp = _norm_cdf(t_val)

    return {
        "status": "computed_validated_lkb",
        "organ": params.organ,
        "endpoint": params.endpoint,
        "geud_eqd2_gy": round(geud, 3),
        "ntcp_fraction": round(ntcp, 6),
        "ntcp_pct": round(ntcp * 100.0, 3),
        "parameters": asdict(params),
    }


def evaluate_validated_ntcp_suite(
    dose_gy: np.ndarray,
    structure_masks: dict[str, np.ndarray],
    *,
    fractions: int,
    nominal_prescription_gy: float = 60.0,
) -> dict[str, Any]:
    """Compute LKB NTCP ONLY for validated fractionation-matched OARs; mark others as future extension."""
    nominal_d_per_fx = nominal_prescription_gy / float(max(fractions, 1))
    organs_out: dict[str, Any] = {}

    for name, mask in structure_masks.items():
        if name.upper() in {"BODY", "PTV", "CTV", "GTV", "BTV_CANDIDATE"}:
            continue

        pset = VALIDATED_QUANTEC_LKB_PARAMS.get(name)
        if pset is None:
            organs_out[name] = {
                "status": "not_parameterized_future_extension",
                "organ": name,
                "ntcp_pct": None,
                "geud_eqd2_gy": None,
                "reason": (
                    f"No validated, fractionation-matched LKB NTCP parameter set frozen for '{name}' "
                    "in Protocol v1.0. Rely on physical OAR dose-volume constraints; NTCP deferred to future extension."
                ),
            }
            continue

        lo_fx, hi_fx = pset.validated_fx_dose_range_gy
        if not (lo_fx <= nominal_d_per_fx <= hi_fx):
            organs_out[name] = {
                "status": "not_parameterized_future_extension",
                "organ": name,
                "ntcp_pct": None,
                "geud_eqd2_gy": None,
                "reason": (
                    f"Nominal fractionation ({nominal_d_per_fx:.2f} Gy/fx) falls outside validated "
                    f"QUANTEC LKB regime [{lo_fx}, {hi_fx}] Gy/fx for {name}. Deferred to physical OAR limits."
                ),
            }
            continue

        organs_out[name] = _compute_lkb_ntcp_single(dose_gy, mask, fractions=fractions, params=pset)

    return {
        "model_name": "Lyman-Kutcher-Burman (LKB) EQD2-gEUD NTCP (Validated Organs Only)",
        "nominal_d_per_fx_gy": round(nominal_d_per_fx, 3),
        "organs": organs_out,
        "policy_note": (
            "NTCP is computed strictly for organs/endpoints with validated, fractionation-matched "
            "QUANTEC parameters. Unvalidated organs are marked 'not_parameterized_future_extension'."
        ),
    }
