"""AI-LATS Phase 7 (E04a) — Strict Real-Patient CT / OAR / FOV / ADC Eligibility Gate.

Scientific & clinical physics safety rules (ADR-005 / Protocol v1.0):
- Never promote any CFB-GBM candidate to `rt_reopt_ready = True` on tabular metadata alone.
- Every candidate volume set must pass six independent physical & structural gates:
  1. CT Hounsfield-Unit (HU) calibration & cranial bone integrity (rejects normalized or
     skull-stripped CT volumes that invalidate photon attenuation / HLUT mapping).
  2. Cranial FOV & beam-entrance completeness (checks whether external BODY contour is
     truncated at axial image borders across PTV +/- 15 mm, critical because CFB-GBM
     resampled CT onto T1Gd MRI FOV with DefaultPixelValue = -1000 HU).
  3. Complete required target + cranial OAR contours (GTV/PTV, BODY, Brain, Brainstem,
     OpticChiasm, OpticNerve_L, OpticNerve_R) with exact 4x4 physical-space alignment to CT.
  4. Verified physical ADC units (mm^2/s) with plausible brain/tumour median [0.0002, 0.0040].
  5. Explicit fractionation track lock (Stupp 60 Gy / 30 fx primary vs 40.05 Gy / 15 fx
     secondary; never pool incompatible regimens in LQ/TCP).
  6. Strict separation of `clinical_plan_reconstruction_ready` (requires DICOM RTPLAN;
     always False when only resampled `rtdose.nii.gz` is present).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy.ndimage import binary_fill_holes, label as cc_label

from ailats_core.geometry.image_geometry import GeometryMismatchError, assert_same_physical_space
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry
from pipelines.preprocessing.adc_calibration import (
    NORMALIZED_HEADER_MARKER,
    PLAUSIBLE_ADC_MEDIAN_MAX_MM2S,
    PLAUSIBLE_ADC_MEDIAN_MIN_MM2S,
)


REQUIRED_TARGET_STRUCTURES = ("GTV",)
REQUIRED_EXTERNAL_STRUCTURES = ("BODY",)
REQUIRED_OAR_STRUCTURES = (
    "Brain",
    "Brainstem",
    "OpticChiasm",
    "OpticNerve_L",
    "OpticNerve_R",
)
ALL_REQUIRED_STRUCTURES = (
    REQUIRED_TARGET_STRUCTURES + REQUIRED_EXTERNAL_STRUCTURES + REQUIRED_OAR_STRUCTURES
)  # 7 total structures: 1 Target + 1 External BODY + 5 Cranial OARs


@dataclass(frozen=True)
class E04aEligibilityResult:
    case_code: str
    dose_inspection_ready: bool
    rt_reopt_ready: bool
    clinical_plan_reconstruction_ready: bool
    regimen_track: str
    blocking_reasons: list[str]
    warnings: list[str]
    ct_qc: dict[str, Any]
    fov_qc: dict[str, Any]
    oar_qc: dict[str, Any]
    adc_qc: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_regimen_track(dose_gy: float | None, fractions: int | None) -> str:
    if dose_gy is None or fractions is None or fractions <= 0:
        return "missing_prescription"
    if abs(dose_gy - 60.0) <= 0.2 and fractions == 30:
        return "stupp_primary_60gy_30fx"
    if abs(dose_gy - 40.05) <= 0.2 and fractions == 15:
        return "hypo_secondary_40gy_15fx"
    return f"non_standard_{dose_gy:g}gy_{fractions}fx"


def evaluate_ct_hu_and_fov(
    ct_path: Path,
    target_mask_arr: np.ndarray | None = None,
    *,
    body_hu_threshold: float = -350.0,
    bone_hu_threshold: float = 400.0,
    min_bone_voxels: int = 200,
    beam_margin_mm: float = 15.0,
) -> tuple[dict[str, Any], dict[str, Any], list[str], list[str]]:
    """Verify CT Hounsfield-unit integrity and check cranial axial FOV truncation."""
    blockers: list[str] = []
    warnings: list[str] = []

    ct_img = nib.load(str(ct_path))
    ct_arr = np.asarray(ct_img.get_fdata(dtype=np.float32), dtype=np.float32)
    zooms = tuple(float(z) for z in ct_img.header.get_zooms()[:3])
    total_voxels = int(ct_arr.size)

    finite_mask = np.isfinite(ct_arr)
    finite_frac = float(np.count_nonzero(finite_mask) / total_voxels) if total_voxels > 0 else 0.0
    if finite_frac < 0.999:
        blockers.append(f"CT_NON_FINITE_VOXELS: finite_fraction={finite_frac:.5f} < 0.999")

    vals = ct_arr[finite_mask]
    hu_min = float(np.min(vals)) if vals.size else float("nan")
    hu_max = float(np.max(vals)) if vals.size else float("nan")
    hu_p05, hu_p50, hu_p99 = (
        (float(x) for x in np.percentile(vals, [5, 50, 99]))
        if vals.size
        else (float("nan"), float("nan"), float("nan"))
    )

    air_voxels = int(np.count_nonzero(vals <= -800.0))
    soft_tissue_voxels = int(np.count_nonzero((vals >= -100.0) & (vals <= 150.0)))
    bone_voxels = int(np.count_nonzero(vals >= bone_hu_threshold))

    if not (-1200.0 <= hu_min <= -700.0):
        blockers.append(
            f"CT_HU_AIR_INVALID: min={hu_min:.1f} HU (expected air background ~ -1000 HU; possible normalized or masked CT)"
        )
    if hu_max > 5000.0 or hu_max < 250.0:
        blockers.append(
            f"CT_HU_MAX_IMPLAUSIBLE: max={hu_max:.1f} HU (expected cranial bone ~ +400..+3071 HU)"
        )
    if soft_tissue_voxels < 500:
        blockers.append(f"CT_MISSING_SOFT_TISSUE: count={soft_tissue_voxels} (< 500 voxels in [-100, +150] HU)")
    if bone_voxels < min_bone_voxels:
        blockers.append(
            f"CT_MISSING_CRANIAL_BONE: count={bone_voxels} (< {min_bone_voxels} voxels >= +{bone_hu_threshold:.0f} HU; possible skull-stripped CT)"
        )

    ct_qc = {
        "shape": list(ct_arr.shape),
        "spacing_mm": [round(z, 4) for z in zooms],
        "finite_fraction": round(finite_frac, 6),
        "hu_min": round(hu_min, 2),
        "hu_p05": round(hu_p05, 2),
        "hu_median": round(hu_p50, 2),
        "hu_p99": round(hu_p99, 2),
        "hu_max": round(hu_max, 2),
        "air_voxels": air_voxels,
        "soft_tissue_voxels": soft_tissue_voxels,
        "bone_voxels": bone_voxels,
    }

    # Derive external BODY mask (>= -350 HU, largest 3D component) to detect MRI-FOV axial truncation
    raw_body = finite_mask & (ct_arr >= body_hu_threshold)
    labeled, n_cc = cc_label(raw_body)
    if n_cc > 0:
        counts = np.bincount(labeled.ravel())[1:]
        largest_id = int(np.argmax(counts)) + 1
        body_mask = binary_fill_holes(labeled == largest_id)
    else:
        body_mask = np.zeros_like(raw_body, dtype=bool)
        blockers.append("CT_NO_EXTERNAL_BODY_CONTOUR: zero voxels >= -350 HU")

    # Determine axial Z-slice range spanning target +/- beam_margin_mm (or central 60% if no target)
    nz = ct_arr.shape[2]
    margin_slices = int(np.ceil(beam_margin_mm / max(zooms[2], 0.1)))
    if target_mask_arr is not None and np.any(target_mask_arr > 0):
        z_indices = np.where(np.any(target_mask_arr > 0, axis=(0, 1)))[0]
        z_lo = max(0, int(z_indices.min()) - margin_slices)
        z_hi = min(nz - 1, int(z_indices.max()) + margin_slices)
    else:
        z_lo = int(0.2 * nz)
        z_hi = max(z_lo, int(0.8 * nz) - 1)

    sub_body = body_mask[:, :, z_lo : z_hi + 1]
    touch_x0 = int(np.count_nonzero(sub_body[0, :, :]))
    touch_x1 = int(np.count_nonzero(sub_body[-1, :, :]))
    touch_y0 = int(np.count_nonzero(sub_body[:, 0, :]))
    touch_y1 = int(np.count_nonzero(sub_body[:, -1, :]))
    total_border_touch = touch_x0 + touch_x1 + touch_y0 + touch_y1

    # Small incidental noise (< 25 voxels) gets warning; substantial head truncation blocks matRad
    if total_border_touch >= 25:
        blockers.append(
            f"CT_FOV_TRUNCATED_IN_BEAM_PLANE: external BODY touches axial FOV borders "
            f"(x0={touch_x0}, x1={touch_x1}, y0={touch_y0}, y1={touch_y1} voxels across z=[{z_lo},{z_hi}])"
        )
    elif total_border_touch > 0:
        warnings.append(
            f"Minor axial border contact ({total_border_touch} voxels) in z=[{z_lo},{z_hi}]; verify visually in 3D Slicer."
        )

    vox_cc = float(zooms[0] * zooms[1] * zooms[2]) / 1000.0
    fov_qc = {
        "checked_z_slice_range": [z_lo, z_hi],
        "derived_body_volume_cm3": round(int(np.count_nonzero(body_mask)) * vox_cc, 2),
        "border_touch_voxels": {
            "x_min": touch_x0,
            "x_max": touch_x1,
            "y_min": touch_y0,
            "y_max": touch_y1,
        },
        "axial_beam_fov_complete": total_border_touch < 25,
    }
    return ct_qc, fov_qc, blockers, warnings


def evaluate_e04a_case_eligibility(
    case_code: str,
    *,
    ct_path: Path | None,
    rtdose_path: Path | None = None,
    rtplan_path: Path | None = None,
    adc_path: Path | None = None,
    structure_paths: dict[str, Path] | None = None,
    dose_gy: float | None = None,
    fractions: int | None = None,
) -> E04aEligibilityResult:
    """Evaluate all 6 mandatory gates before promoting a case to `rt_reopt_ready = True`."""
    blockers: list[str] = []
    warnings: list[str] = []
    struct_map = structure_paths or {}

    regimen_track = classify_regimen_track(dose_gy, fractions)
    if regimen_track not in ("stupp_primary_60gy_30fx", "hypo_secondary_40gy_15fx"):
        blockers.append(f"REGIMEN_NOT_ELIGIBLE_FOR_STANDARD_E04A: track={regimen_track}")

    has_ct = ct_path is not None and ct_path.is_file()
    has_rtdose = rtdose_path is not None and rtdose_path.is_file()
    has_rtplan = rtplan_path is not None and rtplan_path.is_file()
    has_gtv = "GTV" in struct_map and struct_map["GTV"].is_file()

    dose_inspection_ready = bool(has_ct and has_gtv and has_rtdose)
    clinical_plan_reconstruction_ready = bool(has_ct and has_gtv and has_rtplan)
    if not has_rtplan:
        warnings.append("No DICOM RTPLAN present; clinical_plan_reconstruction_ready=False (expected for CFB-GBM v4).")

    if not has_ct:
        blockers.append("MISSING_PLANNING_CT")
        return E04aEligibilityResult(
            case_code=case_code,
            dose_inspection_ready=dose_inspection_ready,
            rt_reopt_ready=False,
            clinical_plan_reconstruction_ready=False,
            regimen_track=regimen_track,
            blocking_reasons=blockers,
            warnings=warnings,
            ct_qc={},
            fov_qc={},
            oar_qc={"missing_required": list(ALL_REQUIRED_STRUCTURES)},
            adc_qc={},
        )

    assert ct_path is not None
    ct_geom, _, _ = extract_nifti_geometry(ct_path)

    # Check target + OAR contours & exact 4x4 physical-space alignment to CT
    gtv_arr: np.ndarray | None = None
    present_structs: dict[str, dict[str, Any]] = {}
    missing_structs: list[str] = []
    affine_failures: list[str] = []

    for name in ALL_REQUIRED_STRUCTURES:
        p = struct_map.get(name)
        if p is None or not p.is_file():
            missing_structs.append(name)
            continue
        try:
            s_geom, _, _ = extract_nifti_geometry(p)
            assert_same_physical_space(ct_geom, s_geom)
        except GeometryMismatchError as exc:
            affine_failures.append(f"{name}: {exc}")
            continue
        arr = np.rint(np.asanyarray(nib.load(str(p)).dataobj)).astype(np.int16)
        vox = int(np.count_nonzero(arr > 0))
        if vox == 0:
            missing_structs.append(f"{name}(empty)")
            continue
        present_structs[name] = {"voxels": vox}
        if name == "GTV":
            gtv_arr = arr

    if missing_structs:
        blockers.append(f"MISSING_REQUIRED_OARS_OR_TARGETS: {', '.join(missing_structs)}")
    if affine_failures:
        blockers.append(f"STRUCTURE_AFFINE_MISMATCH: {'; '.join(affine_failures)}")

    oar_qc = {
        "required_structures": list(ALL_REQUIRED_STRUCTURES),
        "structure_contract_breakdown": {
            "targets": list(REQUIRED_TARGET_STRUCTURES),
            "external": list(REQUIRED_EXTERNAL_STRUCTURES),
            "cranial_oars": list(REQUIRED_OAR_STRUCTURES),
            "total_required": len(ALL_REQUIRED_STRUCTURES),
        },
        "present": present_structs,
        "missing": missing_structs,
        "affine_failures": affine_failures,
        "complete_and_aligned": len(missing_structs) == 0 and len(affine_failures) == 0,
    }

    # Evaluate CT HU integrity and cranial FOV completeness
    ct_qc, fov_qc, ct_blockers, ct_warnings = evaluate_ct_hu_and_fov(ct_path, gtv_arr)
    blockers.extend(ct_blockers)
    warnings.extend(ct_warnings)

    # Evaluate calibrated physical ADC units (mm^2/s)
    adc_qc: dict[str, Any] = {}
    if adc_path is None or not adc_path.is_file():
        blockers.append("MISSING_CALIBRATED_ADC")
    else:
        adc_img = nib.load(str(adc_path))
        descrip = bytes(adc_img.header["descrip"]).decode("ascii", errors="ignore")
        if NORMALIZED_HEADER_MARKER in descrip:
            blockers.append("ADC_IS_ML_NORMALIZED_NOT_PHYSICAL_MM2S")
        adc_arr = np.asarray(adc_img.get_fdata(dtype=np.float32), dtype=np.float32)
        pos = adc_arr[np.isfinite(adc_arr) & (adc_arr > 0)]
        if pos.size < 100:
            blockers.append(f"ADC_INSUFFICIENT_POSITIVE_VOXELS: count={pos.size}")
            adc_qc = {"positive_voxels": int(pos.size)}
        else:
            med = float(np.median(pos))
            adc_qc = {
                "positive_voxels": int(pos.size),
                "median_mm2s": round(med, 7),
                "plausible_mm2s": bool(PLAUSIBLE_ADC_MEDIAN_MIN_MM2S <= med <= PLAUSIBLE_ADC_MEDIAN_MAX_MM2S),
            }
            if not adc_qc["plausible_mm2s"]:
                blockers.append(
                    f"ADC_UNITS_NOT_PHYSICAL_MM2S: median={med:.6g} outside "
                    f"[{PLAUSIBLE_ADC_MEDIAN_MIN_MM2S}, {PLAUSIBLE_ADC_MEDIAN_MAX_MM2S}] mm^2/s"
                )

    rt_reopt_ready = len(blockers) == 0
    return E04aEligibilityResult(
        case_code=case_code,
        dose_inspection_ready=dose_inspection_ready,
        rt_reopt_ready=rt_reopt_ready,
        clinical_plan_reconstruction_ready=clinical_plan_reconstruction_ready,
        regimen_track=regimen_track,
        blocking_reasons=blockers,
        warnings=warnings,
        ct_qc=ct_qc,
        fov_qc=fov_qc,
        oar_qc=oar_qc,
        adc_qc=adc_qc,
    )
