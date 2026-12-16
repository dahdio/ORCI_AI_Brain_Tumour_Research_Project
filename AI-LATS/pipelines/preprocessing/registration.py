"""Intra-subject SimpleITK co-registration & resampling with strict mask interpolation guard.

Scientific safety rules (Phase 3):
- Intensity volumes (T1, T1ce, T2, FLAIR, ADC, CT) MUST use continuous interpolation
  (`linear` or `bspline`).
- Discrete labelmaps (tumour mask, brain mask, BTV, OAR masks) MUST use
  **nearest-neighbour interpolation ONLY (`sitk.sitkNearestNeighbor`)**.
- Any attempt to call `resample_discrete_mask` verifies that the output label set is
  strictly a subset of the input integer label set.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import SimpleITK as sitk


IntensityInterpolator = Literal["linear", "bspline"]


@dataclass(frozen=True)
class RegistrationArtifactMetadata:
    fixed_path: str
    moving_path: str
    output_path: str
    interpolator: str
    is_discrete_mask: bool
    simpleitk_version: str
    rigid_transform_performed: bool
    final_metric_value: float | None = None


def resample_intensity_to_reference(
    moving_path: Path,
    reference_path: Path,
    output_path: Path,
    *,
    interpolator: IntensityInterpolator = "linear",
    transform: sitk.Transform | None = None,
    default_value: float = 0.0,
) -> RegistrationArtifactMetadata:
    """Resample a continuous intensity volume onto the reference physical grid."""
    fixed_img = sitk.ReadImage(str(reference_path), sitk.sitkFloat32)
    moving_img = sitk.ReadImage(str(moving_path), sitk.sitkFloat32)
    sitk_interp = sitk.sitkBSpline if interpolator == "bspline" else sitk.sitkLinear
    tx = transform if transform is not None else sitk.Transform()

    resampled = sitk.Resample(
        moving_img,
        fixed_img,
        tx,
        sitk_interp,
        float(default_value),
        sitk.sitkFloat32,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(resampled, str(output_path), useCompression=True)
    return RegistrationArtifactMetadata(
        fixed_path=str(reference_path),
        moving_path=str(moving_path),
        output_path=str(output_path),
        interpolator=interpolator,
        is_discrete_mask=False,
        simpleitk_version=sitk.Version_VersionString(),
        rigid_transform_performed=transform is not None,
    )


def resample_discrete_mask_to_reference(
    moving_mask_path: Path,
    reference_path: Path,
    output_path: Path,
    *,
    transform: sitk.Transform | None = None,
) -> RegistrationArtifactMetadata:
    """Resample a discrete labelmap strictly using Nearest-Neighbour interpolation ONLY."""
    fixed_img = sitk.ReadImage(str(reference_path))
    moving_mask = sitk.ReadImage(str(moving_mask_path), sitk.sitkInt16)
    in_labels = set(int(v) for v in np.unique(sitk.GetArrayViewFromImage(moving_mask)))
    tx = transform if transform is not None else sitk.Transform()

    resampled = sitk.Resample(
        moving_mask,
        fixed_img,
        tx,
        sitk.sitkNearestNeighbor,
        0,
        sitk.sitkInt16,
    )
    out_labels = set(int(v) for v in np.unique(sitk.GetArrayViewFromImage(resampled)))
    if not out_labels.issubset(in_labels | {0}):
        raise ValueError(
            f"Discrete mask integrity failure: output labels {sorted(out_labels)} "
            f"exceed input labels {sorted(in_labels)}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(resampled, str(output_path), useCompression=True)
    return RegistrationArtifactMetadata(
        fixed_path=str(reference_path),
        moving_path=str(moving_mask_path),
        output_path=str(output_path),
        interpolator="nearest_neighbor",
        is_discrete_mask=True,
        simpleitk_version=sitk.Version_VersionString(),
        rigid_transform_performed=transform is not None,
    )


def register_intra_subject_rigid(
    fixed_path: Path,
    moving_path: Path,
    output_path: Path,
    *,
    interpolator: IntensityInterpolator = "linear",
    moving_mask_path: Path | None = None,
    output_mask_path: Path | None = None,
    iterations: int = 80,
) -> tuple[sitk.Transform, RegistrationArtifactMetadata, RegistrationArtifactMetadata | None]:
    """Perform rigid 3D Mattes Mutual Information intra-subject registration via SimpleITK.

    Applies continuous interpolation to the moving MRI volume and nearest-neighbour ONLY
    to any accompanying discrete labelmap using the exact same physical rigid transform.
    """
    fixed_img = sitk.ReadImage(str(fixed_path), sitk.sitkFloat32)
    moving_img = sitk.ReadImage(str(moving_path), sitk.sitkFloat32)

    initial_tx = sitk.CenteredTransformInitializer(
        fixed_img,
        moving_img,
        sitk.Euler3DTransform(),
        sitk.CenteredTransformInitializerFilter.GEOMETRY,
    )

    reg = sitk.ImageRegistrationMethod()
    reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=32)
    reg.SetMetricSamplingStrategy(reg.RANDOM)
    reg.SetMetricSamplingPercentage(0.05, seed=42)
    reg.SetInterpolator(sitk.sitkLinear)
    reg.SetOptimizerAsGradientDescent(
        learningRate=1.0,
        numberOfIterations=iterations,
        convergenceMinimumValue=1e-6,
        convergenceWindowSize=10,
    )
    reg.SetOptimizerScalesFromPhysicalShift()
    reg.SetInitialTransform(initial_tx, inPlace=False)

    final_tx = reg.Execute(fixed_img, moving_img)
    metric_val = float(reg.GetMetricValue())

    img_meta = resample_intensity_to_reference(
        moving_path,
        fixed_path,
        output_path,
        interpolator=interpolator,
        transform=final_tx,
    )
    img_meta = RegistrationArtifactMetadata(
        fixed_path=img_meta.fixed_path,
        moving_path=img_meta.moving_path,
        output_path=img_meta.output_path,
        interpolator=img_meta.interpolator,
        is_discrete_mask=False,
        simpleitk_version=img_meta.simpleitk_version,
        rigid_transform_performed=True,
        final_metric_value=metric_val,
    )

    mask_meta: RegistrationArtifactMetadata | None = None
    if moving_mask_path is not None and output_mask_path is not None:
        mask_meta = resample_discrete_mask_to_reference(
            moving_mask_path,
            fixed_path,
            output_mask_path,
            transform=final_tx,
        )
    return final_tx, img_meta, mask_meta
