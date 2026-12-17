"""Physical-spacing 3D Segmentation Evaluation Metrics (MONAI 1.6.2-equivalent definitions).

Computes per-compartment metrics across GBM subregions (`WT`, `TC`, `ET`, `NCR_NET`, `ED`):
- Dice similarity coefficient
- IoU (Jaccard index)
- HD95 (95th-percentile Hausdorff distance in physical mm using 3D voxel spacing)
- Surface Dice at 1.0 mm and 2.0 mm physical tolerances
- Sensitivity (Recall) & Specificity
- Reference volume (cm^3), Predicted volume (cm^3), Absolute & Relative Volume Error (%)

Safety guarantee:
- Hard-asserts `assert_same_physical_space(ref_geom, pred_geom)` BEFORE computing any metric.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt

from ailats_core.geometry.image_geometry import assert_same_physical_space
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry


COMPARTMENT_MASKS = {
    "WT": lambda a: a > 0,
    "TC": lambda a: (a == 1) | (a == 4),
    "ET": lambda a: a == 4,
    "NCR_NET": lambda a: a == 1,
    "ED": lambda a: a == 2,
}


def _surface_voxels(mask: np.ndarray) -> np.ndarray:
    if not np.any(mask):
        return np.zeros_like(mask, dtype=bool)
    eroded = binary_erosion(mask, iterations=1, border_value=0)
    return mask & (~eroded)


def compute_binary_3d_metrics(
    pred: np.ndarray,
    ref: np.ndarray,
    spacing_mm: tuple[float, float, float],
) -> dict[str, Any]:
    """Compute physical-spacing 3D overlap, surface distance, and volumetric metrics."""
    pred_b = pred.astype(bool)
    ref_b = ref.astype(bool)

    tp = int(np.count_nonzero(pred_b & ref_b))
    fp = int(np.count_nonzero(pred_b & (~ref_b)))
    fn = int(np.count_nonzero((~pred_b) & ref_b))
    tn = int(np.count_nonzero((~pred_b) & (~ref_b)))

    voxel_vol_cc = float(spacing_mm[0] * spacing_mm[1] * spacing_mm[2]) / 1000.0
    ref_vol_cc = float((tp + fn) * voxel_vol_cc)
    pred_vol_cc = float((tp + fp) * voxel_vol_cc)
    vol_err_cc = pred_vol_cc - ref_vol_cc
    rel_vol_err_pct = (
        float((vol_err_cc / ref_vol_cc) * 100.0) if ref_vol_cc > 0 else (0.0 if pred_vol_cc == 0 else None)
    )

    # Overlap metrics
    if tp == 0 and fp == 0 and fn == 0:
        dice = 1.0
        iou = 1.0
        sensitivity = 1.0
    else:
        dice = float((2.0 * tp) / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else 0.0
        iou = float(tp / (tp + fp + fn)) if (tp + fp + fn) > 0 else 0.0
        sensitivity = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0

    specificity = float(tn / (tn + fp)) if (tn + fp) > 0 else 1.0

    # Physical surface distance metrics (HD95 mm & Surface Dice @ 1mm / 2mm)
    hd95_mm: float | None
    surf_dice_1mm: float | None
    surf_dice_2mm: float | None

    ref_has = (tp + fn) > 0
    pred_has = (tp + fp) > 0
    if not ref_has and not pred_has:
        hd95_mm = 0.0
        surf_dice_1mm = 1.0
        surf_dice_2mm = 1.0
    elif ref_has != pred_has:
        hd95_mm = None  # Undefined when one mask is empty and the other is non-empty
        surf_dice_1mm = 0.0
        surf_dice_2mm = 0.0
    else:
        s_pred = _surface_voxels(pred_b)
        s_ref = _surface_voxels(ref_b)
        dt_ref = distance_transform_edt(~s_ref, sampling=spacing_mm)
        dt_pred = distance_transform_edt(~s_pred, sampling=spacing_mm)

        d_pred_to_ref = dt_ref[s_pred]
        d_ref_to_pred = dt_pred[s_ref]
        all_dists = np.concatenate([d_pred_to_ref, d_ref_to_pred])

        hd95_mm = float(np.percentile(all_dists, 95))
        n_surf_total = int(d_pred_to_ref.size + d_ref_to_pred.size)
        surf_dice_1mm = float(
            (np.count_nonzero(d_pred_to_ref <= 1.0) + np.count_nonzero(d_ref_to_pred <= 1.0))
            / n_surf_total
        )
        surf_dice_2mm = float(
            (np.count_nonzero(d_pred_to_ref <= 2.0) + np.count_nonzero(d_ref_to_pred <= 2.0))
            / n_surf_total
        )

    return {
        "dice": round(dice, 5),
        "iou": round(iou, 5),
        "hd95_mm": round(hd95_mm, 3) if hd95_mm is not None else None,
        "surface_dice_1mm": round(surf_dice_1mm, 5) if surf_dice_1mm is not None else None,
        "surface_dice_2mm": round(surf_dice_2mm, 5) if surf_dice_2mm is not None else None,
        "sensitivity": round(sensitivity, 5),
        "specificity": round(specificity, 5),
        "ref_volume_cc": round(ref_vol_cc, 3),
        "pred_volume_cc": round(pred_vol_cc, 3),
        "volume_error_cc": round(vol_err_cc, 3),
        "rel_volume_error_pct": round(rel_vol_err_pct, 2) if rel_vol_err_pct is not None else None,
        "reference_present": ref_has,
        "prediction_present": pred_has,
    }


def evaluate_segmentation_nifti(
    pred_mask_path: Path,
    ref_mask_path: Path,
) -> dict[str, Any]:
    """Verify exact 3D physical space match and compute all 5 GBM compartment metrics."""
    ref_geom, _, _ = extract_nifti_geometry(ref_mask_path)
    pred_geom, _, _ = extract_nifti_geometry(pred_mask_path)
    assert_same_physical_space(ref_geom, pred_geom)

    ref_arr = np.rint(np.asanyarray(nib.load(str(ref_mask_path)).dataobj)).astype(np.int16)
    pred_arr = np.rint(np.asanyarray(nib.load(str(pred_mask_path)).dataobj)).astype(np.int16)

    compartments: dict[str, dict[str, Any]] = {}
    for comp_name, mask_fn in COMPARTMENT_MASKS.items():
        compartments[comp_name] = compute_binary_3d_metrics(
            mask_fn(pred_arr),
            mask_fn(ref_arr),
            ref_geom.spacing_mm,
        )

    return {
        "geometry_verified": True,
        "orientation_code": ref_geom.orientation_code,
        "spacing_mm": list(ref_geom.spacing_mm),
        "compartments": compartments,
    }


def evaluate_cfb_gbm_gtv_domain_shift(
    pred_mask_path: Path,
    cfb_gtv_mask_path: Path,
    *,
    compare_compartment: str = "TC",
) -> dict[str, Any]:
    """Domain-shift evaluation comparing UCSF-trained prediction against CFB-GBM GTV contour."""
    gtv_geom, _, _ = extract_nifti_geometry(cfb_gtv_mask_path)
    pred_geom, _, _ = extract_nifti_geometry(pred_mask_path)
    assert_same_physical_space(gtv_geom, pred_geom)

    gtv_arr = np.asanyarray(nib.load(str(cfb_gtv_mask_path)).dataobj) > 0
    pred_arr = np.rint(np.asanyarray(nib.load(str(pred_mask_path)).dataobj)).astype(np.int16)
    pred_bin = COMPARTMENT_MASKS[compare_compartment](pred_arr)

    return {
        "evaluation_type": "cfb_gbm_domain_shift",
        "compared_compartment": compare_compartment,
        "geometry_verified": True,
        "metrics": compute_binary_3d_metrics(pred_bin, gtv_arr, gtv_geom.spacing_mm),
    }
