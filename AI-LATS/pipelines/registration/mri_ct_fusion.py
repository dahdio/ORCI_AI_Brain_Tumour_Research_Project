"""Rigid MRI-to-CT Fusion & Nearest-Neighbour Candidate BTV Transfer (Phase 7).

Scientific & Geometric Rules:
- Rigid 3D transformation (`SimpleITK.Euler3DTransform`) only for intra-subject cranial MRI->CT fusion;
  transform `.tfm` and JSON provenance are persisted immutably.
- Continuous MRI intensities use linear interpolation (`sitkLinear`).
- Discrete anatomical masks and Candidate BTV masks MUST use `sitkNearestNeighbor` strictly
  (never linear or B-spline) to guarantee exact discrete label preservation and zero fractional leakage.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
import SimpleITK as sitk

from ailats_core.geometry.image_geometry import assert_same_physical_space
from ailats_core.storage.artifact_store import sha256_file
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry


@dataclass(frozen=True)
class MriCtRegistrationResult:
    moving_mri_path: str
    fixed_ct_path: str
    transform_path: str
    registered_mri_path: str | None
    transform_sha256: str
    moving_sha256: str
    fixed_sha256: str
    transform_type: str
    rotation_rad: list[float]
    translation_mm: list[float]
    center_mm: list[float]
    metric_value: float
    stop_condition: str
    sitk_version: str


@dataclass(frozen=True)
class BtvTransferResult:
    source_btv_mri_path: str
    fixed_ct_path: str
    transform_path: str
    output_btv_ct_path: str
    output_sha256: str
    interpolator: str
    source_unique_labels: list[int]
    output_unique_labels: list[int]
    source_volume_cm3: float
    transferred_volume_cm3: float
    volume_delta_pct: float
    ct_grid_match_verified: bool


def register_mri_to_ct_rigid(
    moving_mri_path: Path,
    fixed_ct_path: Path,
    out_transform_path: Path,
    *,
    out_registered_mri_path: Path | None = None,
    out_provenance_json_path: Path | None = None,
    number_of_iterations: int = 120,
    histogram_bins: int = 32,
) -> MriCtRegistrationResult:
    """Compute rigid 3D MRI-to-CT transform (Mattes Mutual Information) and save immutable provenance."""
    fixed_img = sitk.ReadImage(str(fixed_ct_path), sitk.sitkFloat32)
    moving_img = sitk.ReadImage(str(moving_mri_path), sitk.sitkFloat32)

    initial_tx = sitk.CenteredTransformInitializer(
        fixed_img,
        moving_img,
        sitk.Euler3DTransform(),
        sitk.CenteredTransformInitializerFilter.GEOMETRY,
    )

    reg = sitk.ImageRegistrationMethod()
    reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=histogram_bins)
    reg.SetMetricSamplingStrategy(reg.REGULAR)
    reg.SetMetricSamplingPercentage(0.15, seed=42)
    reg.SetInterpolator(sitk.sitkLinear)
    reg.SetOptimizerAsRegularStepGradientDescent(
        learningRate=1.5,
        minStep=1e-4,
        numberOfIterations=number_of_iterations,
        relaxationFactor=0.5,
    )
    reg.SetOptimizerScalesFromPhysicalShift()
    reg.SetShrinkFactorsPerLevel(shrinkFactors=[4, 2, 1])
    reg.SetSmoothingSigmasPerLevel(smoothingSigmas=[2.0, 1.0, 0.0])
    reg.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
    reg.SetInitialTransform(initial_tx, inPlace=False)

    final_tx = reg.Execute(fixed_img, moving_img)

    out_transform_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteTransform(final_tx, str(out_transform_path))

    reg_mri_str: str | None = None
    if out_registered_mri_path is not None:
        out_registered_mri_path.parent.mkdir(parents=True, exist_ok=True)
        resampled = sitk.Resample(
            moving_img,
            fixed_img,
            final_tx,
            sitk.sitkLinear,
            0.0,
            sitk.sitkFloat32,
        )
        sitk.WriteImage(resampled, str(out_registered_mri_path))
        reg_mri_str = str(out_registered_mri_path)

    # Extract concrete Euler3D parameters (handles CompositeTransform wrapper cleanly)
    params = list(final_tx.GetParameters())
    fixed_params = list(final_tx.GetFixedParameters())
    rot = [round(float(v), 6) for v in params[:3]] if len(params) >= 6 else [0.0, 0.0, 0.0]
    trans = [round(float(v), 4) for v in params[3:6]] if len(params) >= 6 else [0.0, 0.0, 0.0]
    center = [round(float(v), 4) for v in fixed_params[:3]] if len(fixed_params) >= 3 else [0.0, 0.0, 0.0]

    result = MriCtRegistrationResult(
        moving_mri_path=str(moving_mri_path),
        fixed_ct_path=str(fixed_ct_path),
        transform_path=str(out_transform_path),
        registered_mri_path=reg_mri_str,
        transform_sha256=sha256_file(out_transform_path),
        moving_sha256=sha256_file(moving_mri_path),
        fixed_sha256=sha256_file(fixed_ct_path),
        transform_type="Euler3DTransform_Rigid_MattesMI",
        rotation_rad=rot,
        translation_mm=trans,
        center_mm=center,
        metric_value=round(float(reg.GetMetricValue()), 6),
        stop_condition=str(reg.GetOptimizerStopConditionDescription()),
        sitk_version=sitk.Version_VersionString(),
    )

    if out_provenance_json_path is not None:
        out_provenance_json_path.parent.mkdir(parents=True, exist_ok=True)
        out_provenance_json_path.write_text(
            json.dumps(asdict(result), indent=2), encoding="utf-8"
        )
    return result


def transfer_btv_to_ct_grid(
    source_btv_mri_path: Path,
    fixed_ct_path: Path,
    transform_path: Path,
    out_btv_ct_path: Path,
) -> BtvTransferResult:
    """Resample Candidate BTV (or discrete tumour/OAR mask) to planning CT grid via Nearest-Neighbour ONLY."""
    fixed_ct = sitk.ReadImage(str(fixed_ct_path), sitk.sitkFloat32)
    moving_mask = sitk.ReadImage(str(source_btv_mri_path), sitk.sitkUInt8)
    tx = sitk.ReadTransform(str(transform_path))

    src_arr = sitk.GetArrayFromImage(moving_mask)
    src_labels = sorted(int(v) for v in np.unique(src_arr))
    src_sp = moving_mask.GetSpacing()
    src_vol_cc = float(np.count_nonzero(src_arr > 0) * src_sp[0] * src_sp[1] * src_sp[2] / 1000.0)

    # STRICT NEAREST-NEIGHBOUR interpolation for discrete masks (never linear / B-spline)
    transferred = sitk.Resample(
        moving_mask,
        fixed_ct,
        tx,
        sitk.sitkNearestNeighbor,
        0,
        sitk.sitkUInt8,
    )
    out_btv_ct_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(transferred, str(out_btv_ct_path))

    # Hard physical-space geometry verification against planning CT
    ct_geom, _, _ = extract_nifti_geometry(fixed_ct_path)
    out_geom, _, _ = extract_nifti_geometry(out_btv_ct_path)
    assert_same_physical_space(ct_geom, out_geom)

    out_arr = np.rint(np.asanyarray(nib.load(str(out_btv_ct_path)).dataobj)).astype(np.uint8)
    out_labels = sorted(int(v) for v in np.unique(out_arr))
    if not set(out_labels).issubset(set(src_labels) | {0}):
        raise ValueError(
            f"Nearest-neighbour label integrity violated: source={src_labels}, output={out_labels}"
        )

    out_sp = ct_geom.spacing_mm
    out_vol_cc = float(np.count_nonzero(out_arr > 0) * out_sp[0] * out_sp[1] * out_sp[2] / 1000.0)
    vol_delta_pct = (
        round(((out_vol_cc - src_vol_cc) / src_vol_cc) * 100.0, 2) if src_vol_cc > 0 else 0.0
    )

    return BtvTransferResult(
        source_btv_mri_path=str(source_btv_mri_path),
        fixed_ct_path=str(fixed_ct_path),
        transform_path=str(transform_path),
        output_btv_ct_path=str(out_btv_ct_path),
        output_sha256=sha256_file(out_btv_ct_path),
        interpolator="sitkNearestNeighbor",
        source_unique_labels=src_labels,
        output_unique_labels=out_labels,
        source_volume_cm3=round(src_vol_cc, 4),
        transferred_volume_cm3=round(out_vol_cc, 4),
        volume_delta_pct=vol_delta_pct,
        ct_grid_match_verified=True,
    )
