"""Strict 3D physical geometry QC & structured exclusion routing (never zero-fill)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

from ailats_core.geometry.image_geometry import (
    GeometryMismatchError,
    ImageGeometry,
    assert_same_physical_space,
)
from pipelines.adapters.ucsf_pdgm_nifti import (
    REQUIRED_STRUCTURAL_CHANNELS,
    NiftiCaseBundle,
)


ALLOWED_UCSF_TUMOUR_LABELS: frozenset[int] = frozenset({0, 1, 2, 3, 4})


@dataclass(frozen=True)
class CaseQcReport:
    case_code: str
    passed: bool
    segmentation_ready: bool
    adc_geometry_ready: bool
    reference_modality: str | None
    reference_orientation: str | None
    exclusion_reason_code: str | None = None
    issues: list[str] = field(default_factory=list)
    mask_labels_found: list[int] = field(default_factory=list)
    channel_checks: dict[str, dict[str, Any]] = field(default_factory=dict)


def inspect_discrete_mask(
    mask_path: Path,
    *,
    allowed_labels: frozenset[int] | None = ALLOWED_UCSF_TUMOUR_LABELS,
) -> tuple[list[int], int, list[str]]:
    """Verify discrete integer mask integrity (no NaN/Inf, no fractional values, valid labels)."""
    img = nib.load(str(mask_path))
    data = np.asanyarray(img.dataobj)
    issues: list[str] = []

    if not np.all(np.isfinite(data)):
        issues.append("MASK_NON_FINITE: Reference mask contains NaN or Inf values")
        return [], 0, issues

    if np.issubdtype(data.dtype, np.floating):
        rounded = np.rint(data)
        if not np.allclose(data, rounded, atol=1e-5):
            issues.append(
                "MASK_LABEL_CORRUPTION: Mask contains non-integer fractional values (likely interpolated with linear/spline)"
            )
            return [], 0, issues
        int_data = rounded.astype(np.int32)
    else:
        int_data = data.astype(np.int32)

    unique_labels = sorted(int(v) for v in np.unique(int_data))
    foreground_voxels = int(np.count_nonzero(int_data > 0))

    if allowed_labels is not None:
        unexpected = [v for v in unique_labels if v not in allowed_labels]
        if unexpected:
            issues.append(
                f"MASK_LABEL_CORRUPTION: Unexpected discrete labels {unexpected} not in {sorted(allowed_labels)}"
            )
    if foreground_voxels == 0:
        issues.append("EMPTY_MASK: Tumour segmentation mask contains zero foreground voxels")

    return unique_labels, foreground_voxels, issues


def run_case_geometry_qc(
    bundle: NiftiCaseBundle,
    *,
    reference_modality: str = "T1ce",
    affine_atol: float = 1e-3,
    spacing_atol: float = 1e-3,
    require_adc: bool = True,
    require_mask: bool = True,
) -> CaseQcReport:
    """Validate channel completeness, physical alignment (RAS/LPS, spacing, 4x4 affine), and mask labels."""
    issues: list[str] = []
    channel_checks: dict[str, dict[str, Any]] = {}

    # 1. Never zero-fill missing required channels
    missing_structural = [ch for ch in REQUIRED_STRUCTURAL_CHANNELS if ch not in bundle.series]
    if missing_structural:
        issues.append(f"Missing required structural channels: {missing_structural}")
        return CaseQcReport(
            case_code=bundle.case_code,
            passed=False,
            segmentation_ready=False,
            adc_geometry_ready=False,
            reference_modality=None,
            reference_orientation=None,
            exclusion_reason_code="MISSING_REQUIRED_CHANNEL",
            issues=issues,
        )

    ref_key = reference_modality if reference_modality in bundle.series else "T1"
    ref_series = bundle.series[ref_key]
    ref_geom: ImageGeometry = ref_series.geometry

    affine_failed_structural = False
    adc_aligned = False

    for modality, rec in bundle.series.items():
        try:
            assert_same_physical_space(
                ref_geom,
                rec.geometry,
                affine_atol=affine_atol,
                spacing_atol=spacing_atol,
            )
            channel_checks[modality] = {
                "aligned": True,
                "orientation": rec.geometry.orientation_code,
                "shape": list(rec.geometry.shape),
                "spacing_mm": list(rec.geometry.spacing_mm),
            }
            if modality == "ADC":
                adc_aligned = True
        except GeometryMismatchError as exc:
            msg = f"{modality} vs {ref_key} geometry mismatch: {exc}"
            issues.append(msg)
            channel_checks[modality] = {
                "aligned": False,
                "error": str(exc),
                "orientation": rec.geometry.orientation_code,
                "shape": list(rec.geometry.shape),
                "spacing_mm": list(rec.geometry.spacing_mm),
            }
            if modality in REQUIRED_STRUCTURAL_CHANNELS or modality == "MASK":
                affine_failed_structural = True

    # 2. Check reference mask presence & discrete integer integrity
    mask_labels: list[int] = []
    mask_valid = False
    if "MASK" in bundle.series:
        mask_labels, fg_voxels, mask_issues = inspect_discrete_mask(bundle.series["MASK"].file_path)
        channel_checks["MASK"]["labels"] = mask_labels
        channel_checks["MASK"]["foreground_voxels"] = fg_voxels
        if mask_issues:
            issues.extend(mask_issues)
        else:
            mask_valid = channel_checks["MASK"]["aligned"]
    elif require_mask:
        issues.append("Missing reference tumour segmentation MASK")

    # 3. Check ADC presence
    if require_adc and "ADC" not in bundle.series:
        issues.append("Missing ADC volume required for E03 habitat pipeline")

    seg_ready = (not affine_failed_structural) and (mask_valid or not require_mask)
    adc_geom_ready = seg_ready and adc_aligned

    exclusion_code: str | None = None
    if affine_failed_structural or ("ADC" in bundle.series and not adc_aligned):
        exclusion_code = "AFFINE_MISMATCH"
    elif any("MASK_LABEL_CORRUPTION" in x or "MASK_NON_FINITE" in x for x in issues):
        exclusion_code = "MASK_LABEL_CORRUPTION"
    elif any("EMPTY_MASK" in x for x in issues):
        exclusion_code = "EMPTY_MASK"
    elif require_mask and "MASK" not in bundle.series:
        exclusion_code = "MISSING_REFERENCE_MASK"
    elif require_adc and "ADC" not in bundle.series:
        exclusion_code = "MISSING_ADC_CHANNEL"

    passed = exclusion_code is None
    return CaseQcReport(
        case_code=bundle.case_code,
        passed=passed,
        segmentation_ready=seg_ready,
        adc_geometry_ready=adc_geom_ready,
        reference_modality=ref_key,
        reference_orientation=ref_geom.orientation_code,
        exclusion_reason_code=exclusion_code,
        issues=issues,
        mask_labels_found=mask_labels,
        channel_checks=channel_checks,
    )
