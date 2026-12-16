"""UCSF-PDGM NIfTI-Direct Source Adapter.

Design rules (Phase 3 / ADR-004):
- UCSF-PDGM is officially distributed by TCIA as preprocessed NIfTI volumes, NEVER raw DICOM.
- Reads supplied `.nii.gz` / `.nii` files directly via `nibabel` without running `dcm2niix`.
- Maps canonical channels: `T1`, `T1ce`, `T2`, `FLAIR`, `ADC`, `MASK` (tumour reference mask),
  and optional `BRAIN_MASK`.
- NEVER fabricates or zero-fills a missing required channel; instead reports structured
  missing-channel diagnostics for the QC Gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

from ailats_core.geometry.image_geometry import ImageGeometry, make_geometry
from ailats_core.provenance.checksums import sha256_file


# Ordered filename candidate suffixes per canonical modality (prefers standard non-bias or bias consistently)
UCSF_MODALITY_PATTERNS: dict[str, tuple[str, ...]] = {
    "T1": ("_T1.nii.gz", "_T1_bias.nii.gz", "_t1.nii.gz"),
    "T1ce": ("_T1c.nii.gz", "_T1c_bias.nii.gz", "_T1ce.nii.gz", "_t1ce.nii.gz", "_T1Gd.nii.gz"),
    "T2": ("_T2.nii.gz", "_T2_bias.nii.gz", "_t2.nii.gz"),
    "FLAIR": ("_FLAIR.nii.gz", "_FLAIR_bias.nii.gz", "_flair.nii.gz"),
    "ADC": ("_ADC.nii.gz", "_adc.nii.gz"),
    "MASK": ("_tumor_segmentation.nii.gz", "_tumour_segmentation.nii.gz", "_seg.nii.gz"),
    "BRAIN_MASK": ("_brain_segmentation.nii.gz", "_brain_mask.nii.gz"),
}

REQUIRED_STRUCTURAL_CHANNELS: tuple[str, ...] = ("T1", "T1ce", "T2", "FLAIR")


@dataclass(frozen=True)
class NiftiSeriesRecord:
    modality: str
    file_path: Path
    sha256: str
    size_bytes: int
    dtype: str
    geometry: ImageGeometry
    header_metadata: dict[str, Any]


@dataclass(frozen=True)
class NiftiCaseBundle:
    case_code: str
    case_dir: Path
    source_format: str = "nifti"
    series: dict[str, NiftiSeriesRecord] = field(default_factory=dict)
    missing_required_channels: tuple[str, ...] = ()
    has_adc: bool = False
    has_reference_mask: bool = False


def extract_nifti_geometry(nifti_path: Path) -> tuple[ImageGeometry, str, dict[str, Any]]:
    """Read physical 3D geometry (shape, mm spacing, RAS/LPS axcodes, 4x4 affine) from NIfTI."""
    img = nib.load(str(nifti_path))
    shape = img.shape
    if len(shape) != 3:
        raise ValueError(f"Expected 3D NIfTI volume at {nifti_path}, got shape {shape}")

    affine = np.asarray(img.affine, dtype=np.float64)
    zooms = tuple(float(z) for z in img.header.get_zooms()[:3])
    axcodes = "".join(nib.orientations.aff2axcodes(affine))
    dtype_str = str(img.get_data_dtype())
    xyzt_units = img.header.get_xyzt_units()

    geom = make_geometry(
        shape=shape,
        spacing_mm=zooms,
        orientation_code=axcodes,
        affine_4x4=affine.tolist(),
        physical_units=str(xyzt_units[0]) if xyzt_units else None,
    )
    raw_slope = img.header["scl_slope"]
    raw_inter = img.header["scl_inter"]
    scl_slope = (
        float(raw_slope)
        if raw_slope is not None and np.isfinite(float(raw_slope))
        else None
    )
    scl_inter = (
        float(raw_inter)
        if raw_inter is not None and np.isfinite(float(raw_inter))
        else None
    )
    meta = {
        "nibabel_version": nib.__version__,
        "scl_slope": scl_slope,
        "scl_inter": scl_inter,
        "qform_code": int(img.header["qform_code"]),
        "sform_code": int(img.header["sform_code"]),
        "xyzt_units": list(xyzt_units),
    }
    return geom, dtype_str, meta


def _find_modality_file(case_dir: Path, case_code: str, suffixes: tuple[str, ...]) -> Path | None:
    # Exact prefix match first (e.g., UCSF-PDGM-0004_T1.nii.gz)
    for suf in suffixes:
        candidate = case_dir / f"{case_code}{suf}"
        if candidate.is_file():
            return candidate
    # Fallback case-insensitive suffix search inside case_dir
    files = sorted(p for p in case_dir.iterdir() if p.is_file())
    for suf in suffixes:
        low_suf = suf.lower()
        for p in files:
            if p.name.lower().endswith(low_suf):
                return p
    return None


class UcsfPdgmNiftiAdapter:
    """Direct NIfTI reader for UCSF-PDGM (and NIfTI-distributed neuro-oncology cases)."""

    source_format = "nifti"

    def inspect_case_directory(
        self,
        case_code: str,
        case_dir: Path,
        *,
        require_adc: bool = True,
        require_mask: bool = True,
    ) -> NiftiCaseBundle:
        if not case_dir.is_dir():
            raise FileNotFoundError(f"Case directory does not exist: {case_dir}")

        discovered: dict[str, NiftiSeriesRecord] = {}
        for modality, suffixes in UCSF_MODALITY_PATTERNS.items():
            fpath = _find_modality_file(case_dir, case_code, suffixes)
            if fpath is None:
                continue
            geom, dtype_str, header_meta = extract_nifti_geometry(fpath)
            discovered[modality] = NiftiSeriesRecord(
                modality=modality,
                file_path=fpath,
                sha256=sha256_file(fpath),
                size_bytes=fpath.stat().st_size,
                dtype=dtype_str,
                geometry=geom,
                header_metadata=header_meta,
            )

        required = list(REQUIRED_STRUCTURAL_CHANNELS)
        if require_adc:
            required.append("ADC")
        if require_mask:
            required.append("MASK")

        missing = tuple(ch for ch in required if ch not in discovered)
        return NiftiCaseBundle(
            case_code=case_code,
            case_dir=case_dir,
            source_format=self.source_format,
            series=discovered,
            missing_required_channels=missing,
            has_adc="ADC" in discovered,
            has_reference_mask="MASK" in discovered,
        )
