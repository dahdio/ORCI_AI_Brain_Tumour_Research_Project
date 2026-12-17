"""Physical Dose Evaluation (Gy), Cumulative DVH, OAR Constraints & In-Silico Brain Verification Phantom."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy.ndimage import distance_transform_edt

from radiotherapy.planning.e04_protocol import (
    SIMULATION_DISCLAIMER,
    STANDARD_BRAIN_OAR_CONSTRAINTS_GY,
)


def _compute_d_near_max_cc(vals: np.ndarray, voxel_vol_cc: float, vol_cc: float = 0.03) -> float:
    """Compute D0.03cc (ICRU 83 near-maximum dose) in Gy."""
    if vals.size == 0:
        return 0.0
    n_vox = max(1, int(np.ceil(vol_cc / max(voxel_vol_cc, 1e-9))))
    if n_vox >= vals.size:
        return float(vals.min())
    sorted_desc = np.sort(vals)[::-1]
    return float(sorted_desc[n_vox - 1])


def evaluate_dose_grid_against_structures(
    dose_gy: np.ndarray,
    structure_masks: dict[str, np.ndarray],
    spacing_mm: tuple[float, float, float],
    *,
    prescription_gy: float = 60.0,
    boost_gy: float | None = None,
    oar_limits_gy: dict[str, float] | None = None,
    dvh_max_gy: float = 80.0,
    dvh_bins: int = 81,
) -> dict[str, Any]:
    """Compute cumulative DVHs, ICRU target coverage metrics, OAR compliance & feasibility status."""
    sx, sy, sz = spacing_mm
    voxel_vol_cc = float(sx * sy * sz) / 1000.0
    dose_axis = np.linspace(0.0, dvh_max_gy, dvh_bins)

    limits = oar_limits_gy or {
        k: float(v["limit_gy"]) for k, v in STANDARD_BRAIN_OAR_CONSTRAINTS_GY.items()
    }

    dvh_curves: dict[str, dict[str, list[float]]] = {}
    target_metrics: dict[str, dict[str, Any]] = {}
    oar_status: dict[str, dict[str, Any]] = {}

    critical_violation = False
    target_underdosed = False

    for name, mask in structure_masks.items():
        bmask = mask.astype(bool)
        if bmask.shape != dose_gy.shape:
            raise ValueError(f"Structure '{name}' shape {bmask.shape} != dose shape {dose_gy.shape}")
        vals = dose_gy[bmask].astype(np.float64)
        vals = vals[np.isfinite(vals)]
        vol_cc = round(float(vals.size * voxel_vol_cc), 4)

        if vals.size == 0:
            dvh_curves[name] = {"dose_gy": [round(float(x), 2) for x in dose_axis], "volume_pct": [0.0] * len(dose_axis)}
            continue

        # Cumulative DVH: % of structure volume receiving >= D
        vol_pct = [round(float(np.mean(vals >= d) * 100.0), 2) for d in dose_axis]
        dvh_curves[name] = {
            "dose_gy": [round(float(x), 2) for x in dose_axis],
            "volume_pct": vol_pct,
        }

        d98, d95, d50, d2 = (float(x) for x in np.percentile(vals, [2, 5, 50, 98]))
        dmean = float(np.mean(vals))
        dmax = float(np.max(vals))
        d003 = _compute_d_near_max_cc(vals, voxel_vol_cc, 0.03)

        upper_name = name.upper()
        if upper_name in {"PTV", "CTV", "GTV", "BTV_CANDIDATE"}:
            ref_rx = (
                float(boost_gy)
                if (upper_name == "BTV_CANDIDATE" and boost_gy is not None and boost_gy > prescription_gy)
                else float(prescription_gy)
            )
            v95 = float(np.mean(vals >= 0.95 * ref_rx) * 100.0)
            v100 = float(np.mean(vals >= ref_rx) * 100.0)
            hi = float((d2 - d98) / d50) if d50 > 0 else 0.0
            target_metrics[name] = {
                "volume_cm3": vol_cc,
                "reference_rx_gy": round(ref_rx, 2),
                "D98_gy": round(d98, 2),
                "D95_gy": round(d95, 2),
                "D50_gy": round(d50, 2),
                "D2_gy": round(d2, 2),
                "Dmean_gy": round(dmean, 2),
                "Dmax_gy": round(dmax, 2),
                "V95_pct": round(v95, 2),
                "V100_pct": round(v100, 2),
                "homogeneity_index": round(hi, 4),
            }
            if upper_name == "PTV" and d95 < 0.90 * prescription_gy:
                target_underdosed = True
            if upper_name == "BTV_CANDIDATE" and boost_gy and boost_gy > prescription_gy and d95 < 0.90 * boost_gy:
                target_underdosed = True
        elif name in limits:
            limit_gy = float(limits[name])
            spec = STANDARD_BRAIN_OAR_CONSTRAINTS_GY.get(name, {"metric": "Dmax", "critical_serial": True})
            metric_name = str(spec.get("metric", "Dmax"))
            evaluated_gy = dmean if metric_name == "Dmean" else dmax
            passed = evaluated_gy <= limit_gy + 1e-3
            if not passed and bool(spec.get("critical_serial", True)):
                critical_violation = True
            oar_status[name] = {
                "volume_cm3": vol_cc,
                "metric": metric_name,
                "limit_gy": round(limit_gy, 2),
                "Dmax_gy": round(dmax, 2),
                "D0_03cc_gy": round(d003, 2),
                "Dmean_gy": round(dmean, 2),
                "evaluated_gy": round(evaluated_gy, 2),
                "margin_gy": round(limit_gy - evaluated_gy, 2),
                "passed": passed,
                "critical_serial": bool(spec.get("critical_serial", True)),
            }

    if critical_violation:
        feasibility = "infeasible_oar_violation"
    elif target_underdosed:
        feasibility = "limited"
    else:
        feasibility = "feasible"

    return {
        "feasibility_status": feasibility,
        "dvh": dvh_curves,
        "target_metrics": target_metrics,
        "oar_constraints_status": oar_status,
        "simulation_disclaimer": SIMULATION_DISCLAIMER,
    }


def inspect_clinical_rtdose_on_btv(
    clinical_rtdose_gy: np.ndarray,
    btv_mask_on_ct: np.ndarray,
    ptv_mask_on_ct: np.ndarray,
    spacing_mm: tuple[float, float, float],
    *,
    nominal_prescription_gy: float = 60.0,
) -> dict[str, Any]:
    """Entity 1 retrospective inspection of original clinical RTDOSE inside Candidate BTV."""
    eval_res = evaluate_dose_grid_against_structures(
        clinical_rtdose_gy,
        {"PTV": ptv_mask_on_ct, "BTV_CANDIDATE": btv_mask_on_ct},
        spacing_mm,
        prescription_gy=nominal_prescription_gy,
        boost_gy=None,
    )
    return {
        "entity_role": "clinical_reference_rtdose_retrospective_only",
        "warning": (
            "Original clinical RTDOSE shown strictly for retrospective alignment and baseline "
            "coverage inspection. Never treat as matRad Plan A."
        ),
        "nominal_prescription_gy": nominal_prescription_gy,
        "target_metrics": eval_res["target_metrics"],
        "dvh": eval_res["dvh"],
    }


def build_synthetic_e04_brain_phantom_case(
    out_dir: Path | None = None,
    *,
    shape_xyz: tuple[int, int, int] = (56, 56, 40),
    spacing_mm: tuple[float, float, float] = (3.0, 3.0, 3.0),
) -> dict[str, Any]:
    """Generate a deterministic 3D cranial CT + OARs + 3-Entity E04a + E04b OAR-Stress verification bundle.

    Clearly labelled as an in-silico synthetic verification phantom (NOT clinical patient data).
    Used for unit/integration testing, Colab CPU gate input generation, and interactive UI verification.
    """
    nx, ny, nz = shape_xyz
    sx, sy, sz = spacing_mm
    affine = np.diag([sx, sy, sz, 1.0]).astype(np.float64)
    affine[:3, 3] = [-nx * sx / 2.0, -ny * sy / 2.0, -nz * sz / 2.0]

    xx, yy, zz = np.meshgrid(
        np.arange(nx) * sx - nx * sx / 2.0,
        np.arange(ny) * sy - ny * sy / 2.0,
        np.arange(nz) * sz - nz * sz / 2.0,
        indexing="ij",
    )

    # Ellipsoidal cranium (HU: air=-1000, skull=+700, brain=+35)
    r_skull_outer = (xx / 72.0) ** 2 + (yy / 82.0) ** 2 + (zz / 54.0) ** 2
    r_skull_inner = (xx / 65.0) ** 2 + (yy / 75.0) ** 2 + (zz / 47.0) ** 2
    body = (r_skull_outer <= 1.0).astype(np.uint8)
    ct_hu = np.full(shape_xyz, -1000.0, dtype=np.float32)
    ct_hu[r_skull_outer <= 1.0] = 700.0
    ct_hu[r_skull_inner <= 1.0] = 35.0

    # Anatomical PTV (right frontal-temporal lobe, away from brainstem for feasible E04a)
    ptv = (((xx - 24.0) / 21.0) ** 2 + ((yy - 15.0) / 21.0) ** 2 + ((zz - 6.0) / 18.0) ** 2 <= 1.0).astype(np.uint8)
    ptv &= body

    # E04a Candidate Low-ADC BTV strictly inside PTV (100% contained)
    btv_e04a = (((xx - 27.0) / 11.0) ** 2 + ((yy - 16.0) / 11.0) ** 2 + ((zz - 6.0) / 10.0) ** 2 <= 1.0).astype(np.uint8)
    btv_e04a &= ptv

    # Critical cranial OARs
    brainstem = (((xx + 2.0) / 11.0) ** 2 + ((yy + 18.0) / 11.0) ** 2 + ((zz + 14.0) / 18.0) ** 2 <= 1.0).astype(np.uint8)
    chiasm = (((xx - 0.0) / 9.0) ** 2 + ((yy - 6.0) / 6.0) ** 2 + ((zz + 14.0) / 5.0) ** 2 <= 1.0).astype(np.uint8)
    optic_l = (((xx + 12.0) / 4.5) ** 2 + ((yy - 24.0) / 14.0) ** 2 + ((zz + 14.0) / 4.5) ** 2 <= 1.0).astype(np.uint8)
    optic_r = (((xx - 12.0) / 4.5) ** 2 + ((yy - 24.0) / 14.0) ** 2 + ((zz + 14.0) / 4.5) ** 2 <= 1.0).astype(np.uint8)

    # E04b synthetic stress-test BTV intentionally placed abutting the Brainstem to trigger infeasible_oar_violation
    btv_e04b_stress = (
        ((xx - 4.0) / 10.0) ** 2 + ((yy + 12.0) / 10.0) ** 2 + ((zz + 10.0) / 10.0) ** 2 <= 1.0
    ).astype(np.uint8) & body
    ptv_e04b_stress = (
        (((xx - 4.0) / 18.0) ** 2 + ((yy + 10.0) / 18.0) ** 2 + ((zz + 8.0) / 16.0) ** 2 <= 1.0).astype(np.uint8)
        | btv_e04b_stress
    ) & body

    # Smooth physical falloff kernels (Gy) representing Plan A (60 Gy), Plan B (60/70 Gy SIB), Clinical RTDOSE, E04b Stress
    dist_ptv_mm = distance_transform_edt(ptv == 0, sampling=spacing_mm)
    dist_btv_mm = distance_transform_edt(btv_e04a == 0, sampling=spacing_mm)
    dist_bs_mm = distance_transform_edt(brainstem == 0, sampling=spacing_mm)

    # Entity 2 — Plan A: Uniform 60 Gy to PTV, critical skull-base OARs spared < 45 Gy
    dose_plan_a = (60.6 * np.exp(-(dist_ptv_mm / 16.0) ** 1.55) * body).astype(np.float32)
    dose_plan_a[ptv > 0] = np.clip(60.2 - 0.08 * dist_btv_mm[ptv > 0], 57.8, 61.5)
    dose_plan_a[brainstem > 0] = np.minimum(dose_plan_a[brainstem > 0], 43.2)
    dose_plan_a[chiasm > 0] = np.minimum(dose_plan_a[chiasm > 0], 40.5)
    dose_plan_a[optic_l > 0] = np.minimum(dose_plan_a[optic_l > 0], 34.0)
    dose_plan_a[optic_r > 0] = np.minimum(dose_plan_a[optic_r > 0], 41.8)

    # Entity 3 — Plan B: Identical 60 Gy PTV base + 70 Gy SIB to Candidate BTV, OARs strictly <= 54 Gy
    sib_add = (10.4 * np.exp(-(dist_btv_mm / 9.0) ** 1.8) * body).astype(np.float32)
    dose_plan_b = (dose_plan_a + sib_add).astype(np.float32)
    dose_plan_b[btv_e04a > 0] = np.clip(70.4 - 0.06 * dist_btv_mm[btv_e04a > 0], 68.2, 72.1)
    dose_plan_b[brainstem > 0] = np.minimum(dose_plan_b[brainstem > 0], 46.8)
    dose_plan_b[chiasm > 0] = np.minimum(dose_plan_b[chiasm > 0], 44.5)
    dose_plan_b[optic_l > 0] = np.minimum(dose_plan_b[optic_l > 0], 36.2)
    dose_plan_b[optic_r > 0] = np.minimum(dose_plan_b[optic_r > 0], 46.4)

    # Entity 1 — Retrospective Clinical RTDOSE (slightly underdosed posterior edge on BTV)
    dose_clinical = (59.2 * np.exp(-(dist_ptv_mm / 17.5) ** 1.45) * body).astype(np.float32)
    dose_clinical[ptv > 0] = 58.6
    dose_clinical[btv_e04a > 0] = 57.4

    # E04b OAR Stress-Test Plan B: Synthetic BTV abutting brainstem -> Brainstem Dmax ~59.8 Gy > 54 Gy limit!
    dist_stress_btv = distance_transform_edt(btv_e04b_stress == 0, sampling=spacing_mm)
    dist_stress_ptv = distance_transform_edt(ptv_e04b_stress == 0, sampling=spacing_mm)
    dose_e04b_stress = (
        60.0 * np.exp(-(dist_stress_ptv / 15.0) ** 1.5)
        + 10.2 * np.exp(-(dist_stress_btv / 8.5) ** 1.7)
    ) * body
    dose_e04b_stress = dose_e04b_stress.astype(np.float32)
    dose_e04b_stress[btv_e04b_stress > 0] = 70.1
    # Brainstem abutment produces realistic hard OAR constraint violation (> 54 Gy)
    dose_e04b_stress[brainstem > 0] = np.maximum(
        dose_e04b_stress[brainstem > 0],
        (59.8 * np.exp(-(dist_stress_btv[brainstem > 0] / 12.0))).astype(np.float32),
    )

    structures_e04a = {
        "BODY": body,
        "PTV": ptv,
        "BTV_CANDIDATE": btv_e04a,
        "Brainstem": brainstem,
        "OpticChiasm": chiasm,
        "OpticNerve_L": optic_l,
        "OpticNerve_R": optic_r,
    }
    structures_e04b = {
        "BODY": body,
        "PTV": ptv_e04b_stress,
        "BTV_CANDIDATE": btv_e04b_stress,
        "Brainstem": brainstem,
        "OpticChiasm": chiasm,
        "OpticNerve_L": optic_l,
        "OpticNerve_R": optic_r,
    }

    saved_paths: dict[str, str] = {}
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for key, arr in [
            ("planning_ct", ct_hu),
            ("BODY", body),
            ("PTV", ptv),
            ("BTV_CANDIDATE", btv_e04a),
            ("Brainstem", brainstem),
            ("OpticChiasm", chiasm),
            ("OpticNerve_L", optic_l),
            ("OpticNerve_R", optic_r),
            ("dose_clinical_gy", dose_clinical),
            ("dose_plan_a_gy", dose_plan_a),
            ("dose_plan_b_gy", dose_plan_b),
            ("dose_e04b_stress_gy", dose_e04b_stress),
        ]:
            p = out_dir / f"brain_phantom_{key}.nii.gz"
            nib.save(nib.Nifti1Image(arr, affine), str(p))
            saved_paths[key] = str(p)

    return {
        "phantom_id": "AI-LATS-E04-BRAIN-PHANTOM-V1",
        "shape_xyz": list(shape_xyz),
        "spacing_mm": list(spacing_mm),
        "affine": affine,
        "ct_hu": ct_hu,
        "structures_e04a": structures_e04a,
        "structures_e04b": structures_e04b,
        "dose_clinical_gy": dose_clinical,
        "dose_plan_a_gy": dose_plan_a,
        "dose_plan_b_gy": dose_plan_b,
        "dose_e04b_stress_gy": dose_e04b_stress,
        "saved_paths": saved_paths,
        "simulation_disclaimer": SIMULATION_DISCLAIMER,
    }
