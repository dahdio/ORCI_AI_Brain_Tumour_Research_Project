"""Dual-ADC Calibration Pipeline: Immutable physical `adc_calibrated_mm2s` vs. ML-normalized copy.

Scientific safety rules (PROTOCOL-AILATS-V1.0 / Phase 3):
- UCSF-PDGM raw ADC pixel intensities span 13 orders of magnitude across scanners
  (scale factors: 1e-7, 1e-6, 1.0, and 1e6).
- Apply the official per-exam `ADC_scale_factor` **EXACTLY ONCE** to produce immutable
  `adc_calibrated_mm2s.nii.gz` in physical units (`mm^2/s`).
- Guard against double-calibration via explicit NIfTI `descrip` header tag check.
- Verify finite-voxel fraction (`>= 0.99`) and physically plausible non-zero parenchyma
  median (`[0.0002, 0.0040] mm^2/s`, i.e., 200 to 4000 x 10^-6 mm^2/s).
- Keep any z-score normalized ML copy (`adc_ml_normalized.nii.gz`) strictly separate and
  NEVER pass it into E03 quantitative habitat analysis.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

from ailats_core.provenance.checksums import sha256_file


CALIBRATED_HEADER_MARKER = "AI-LATS:adc_calibrated_mm2s"
NORMALIZED_HEADER_MARKER = "AI-LATS:adc_ml_normalized_zscore"

# Physically plausible adult brain / GBM ADC median range in mm^2/s:
# Normal WM ~0.00075, GM ~0.00085, tumour ~0.0005-0.0015, CSF ~0.0030 mm^2/s
PLAUSIBLE_ADC_MEDIAN_MIN_MM2S = 0.00020
PLAUSIBLE_ADC_MEDIAN_MAX_MM2S = 0.00400
MIN_FINITE_VOXEL_FRACTION = 0.99


class AdcCalibrationError(ValueError):
    """Raised when ADC calibration fails scale, double-scaling, finiteness, or range checks."""

    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(f"{reason_code}: {message}")


@dataclass(frozen=True)
class DualAdcCalibrationResult:
    raw_adc_path: Path
    calibrated_adc_path: Path
    calibrated_sha256: str
    calibrated_size_bytes: int
    normalized_adc_path: Path | None
    normalized_sha256: str | None
    normalized_size_bytes: int | None
    scale_factor: float
    adc_unit: str
    finite_voxel_fraction: float
    qc_summary: dict[str, Any]


def calibrate_adc_dual(
    raw_adc_path: Path,
    calibrated_out_path: Path,
    *,
    scale_factor: float | None,
    normalized_out_path: Path | None = None,
    brain_mask_path: Path | None = None,
    enforce_plausible_range: bool = True,
) -> DualAdcCalibrationResult:
    """Apply per-exam ADC scale factor once -> immutable physical mm^2/s + optional ML copy."""
    if scale_factor is None or not np.isfinite(scale_factor) or scale_factor <= 0.0:
        raise AdcCalibrationError(
            "MISSING_ADC_SCALE",
            f"Invalid or missing per-exam ADC_scale_factor: {scale_factor}",
        )

    raw_img = nib.load(str(raw_adc_path))
    descrip_raw = bytes(raw_img.header["descrip"]).decode("ascii", errors="ignore").strip("\x00 ")
    if CALIBRATED_HEADER_MARKER in descrip_raw:
        raise AdcCalibrationError(
            "DOUBLE_CALIBRATION_BLOCKED",
            f"Input ADC at {raw_adc_path.name} is already marked '{CALIBRATED_HEADER_MARKER}'; "
            "refusing to apply scale_factor twice",
        )
    if NORMALIZED_HEADER_MARKER in descrip_raw:
        raise AdcCalibrationError(
            "NORMALIZED_ADC_INPUT_BLOCKED",
            f"Input ADC at {raw_adc_path.name} is an ML-normalized copy; physical calibration requires raw ADC",
        )

    raw_arr = np.asarray(raw_img.get_fdata(dtype=np.float64), dtype=np.float64)
    total_voxels = int(raw_arr.size)
    if total_voxels == 0:
        raise AdcCalibrationError("NON_FINITE_ADC", "ADC volume is empty")

    finite_mask = np.isfinite(raw_arr)
    finite_fraction = float(np.count_nonzero(finite_mask) / total_voxels)
    if finite_fraction < MIN_FINITE_VOXEL_FRACTION:
        raise AdcCalibrationError(
            "NON_FINITE_ADC",
            f"Finite voxel fraction {finite_fraction:.4f} below threshold {MIN_FINITE_VOXEL_FRACTION}",
        )

    # Apply official per-exam conversion scale factor ONCE -> mm^2/s
    calibrated = np.where(finite_mask, raw_arr * float(scale_factor), np.nan).astype(np.float32)

    # Evaluate physical distribution inside brain mask (if given) or positive voxels
    if brain_mask_path is not None and brain_mask_path.is_file():
        bmask = np.asarray(nib.load(str(brain_mask_path)).dataobj) > 0
        eval_vals = calibrated[bmask & np.isfinite(calibrated) & (calibrated > 0)]
    else:
        eval_vals = calibrated[np.isfinite(calibrated) & (calibrated > 0)]

    if eval_vals.size == 0:
        raise AdcCalibrationError(
            "NON_FINITE_ADC",
            "Calibrated ADC has zero positive finite voxels",
        )

    p05, p25, p50, p75, p95 = (float(v) for v in np.percentile(eval_vals, [5, 25, 50, 75, 95]))
    mean_val = float(np.mean(eval_vals))
    std_val = float(np.std(eval_vals))
    neg_voxels = int(np.count_nonzero(np.isfinite(calibrated) & (calibrated < 0)))

    if enforce_plausible_range and not (
        PLAUSIBLE_ADC_MEDIAN_MIN_MM2S <= p50 <= PLAUSIBLE_ADC_MEDIAN_MAX_MM2S
    ):
        raise AdcCalibrationError(
            "IMPLAUSIBLE_ADC_RANGE",
            f"Calibrated median ADC {p50:.6g} mm^2/s outside plausible brain parenchyma bounds "
            f"[{PLAUSIBLE_ADC_MEDIAN_MIN_MM2S}, {PLAUSIBLE_ADC_MEDIAN_MAX_MM2S}] mm^2/s "
            f"(applied scale_factor={scale_factor:g})",
        )

    # Write immutable calibrated ADC volume (`adc_calibrated_mm2s`)
    if calibrated_out_path.exists():
        raise FileExistsError(
            f"Immutable calibrated ADC already exists at {calibrated_out_path}; refusing overwrite"
        )
    calibrated_out_path.parent.mkdir(parents=True, exist_ok=True)
    cal_hdr = raw_img.header.copy()
    cal_hdr.set_data_dtype(np.float32)
    cal_hdr["scl_slope"] = 1.0
    cal_hdr["scl_inter"] = 0.0
    tag = f"{CALIBRATED_HEADER_MARKER};sf={scale_factor:g}"[:79]
    cal_hdr["descrip"] = tag.encode("ascii")
    cal_img = nib.Nifti1Image(calibrated, raw_img.affine, header=cal_hdr)
    nib.save(cal_img, str(calibrated_out_path))
    cal_sha = sha256_file(calibrated_out_path)
    cal_size = calibrated_out_path.stat().st_size

    # Optionally write strictly separate z-score normalized ML copy
    norm_sha: str | None = None
    norm_size: int | None = None
    if normalized_out_path is not None:
        if normalized_out_path.exists():
            raise FileExistsError(
                f"Immutable normalized ADC already exists at {normalized_out_path}; refusing overwrite"
            )
        normalized_out_path.parent.mkdir(parents=True, exist_ok=True)
        denom = std_val if std_val > 1e-12 else 1.0
        norm_arr = np.zeros_like(calibrated, dtype=np.float32)
        pos_mask = np.isfinite(calibrated) & (calibrated > 0)
        norm_arr[pos_mask] = ((calibrated[pos_mask] - mean_val) / denom).astype(np.float32)

        norm_hdr = raw_img.header.copy()
        norm_hdr.set_data_dtype(np.float32)
        norm_hdr["scl_slope"] = 1.0
        norm_hdr["scl_inter"] = 0.0
        norm_hdr["descrip"] = NORMALIZED_HEADER_MARKER.encode("ascii")
        nib.save(nib.Nifti1Image(norm_arr, raw_img.affine, header=norm_hdr), str(normalized_out_path))
        norm_sha = sha256_file(normalized_out_path)
        norm_size = normalized_out_path.stat().st_size

    qc_summary: dict[str, Any] = {
        "adc_unit": "mm2/s",
        "scale_factor_applied": float(scale_factor),
        "positive_voxel_count": int(eval_vals.size),
        "negative_voxel_count": neg_voxels,
        "finite_voxel_fraction": round(finite_fraction, 6),
        "p05_mm2s": round(p05, 7),
        "p25_mm2s": round(p25, 7),
        "median_mm2s": round(p50, 7),
        "p75_mm2s": round(p75, 7),
        "p95_mm2s": round(p95, 7),
        "mean_mm2s": round(mean_val, 7),
        "std_mm2s": round(std_val, 7),
        "plausible_range_checked": enforce_plausible_range,
        "header_marker": tag,
    }

    return DualAdcCalibrationResult(
        raw_adc_path=raw_adc_path,
        calibrated_adc_path=calibrated_out_path,
        calibrated_sha256=cal_sha,
        calibrated_size_bytes=cal_size,
        normalized_adc_path=normalized_out_path,
        normalized_sha256=norm_sha,
        normalized_size_bytes=norm_size,
        scale_factor=float(scale_factor),
        adc_unit="mm2/s",
        finite_voxel_fraction=finite_fraction,
        qc_summary=qc_summary,
    )
