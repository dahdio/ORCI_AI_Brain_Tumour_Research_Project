"""Asymmetric 3D Geometric NIfTI Phantom Generator for Phase 4 Cornerstone3D Orientation QC.

Produces a deterministic, unambiguously asymmetric 3D phantom (`128 x 128 x 96`, `1.0 mm`
isotropic, `RAS` orientation) with distinct Right/Left, Anterior/Posterior, and
Superior/Inferior landmarks so any axis swap or radiological/neurological L/R flip in
Cornerstone3D MPR viewports is immediately detectable:
- Ellipsoidal brain parenchyma background (`mean ~ 100.0`, raw ADC `~ 950` in `10^-6 mm^2/s`).
- Right-Anterior-Superior (`+X, +Y, +Z` in RAS) bright calibration marker sphere.
- Left-Posterior-Inferior (`-X, -Y, -Z` in RAS) distinct rectangular orientation bar.
- Asymmetric right-hemisphere synthetic tumour (`labels: 1=NCR/NET, 2=ED, 4=ET`) containing
  an embedded low-ADC subregion (`~ 550 x 10^-6 mm^2/s`) to test E03 habitat extraction and
  dual-ADC calibration (`scale_factor = 1e-6`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

from ailats_core.provenance.checksums import sha256_file


@dataclass(frozen=True)
class AsymmetricPhantomBundle:
    output_dir: Path
    t1ce_path: Path
    flair_path: Path
    adc_raw_path: Path
    mask_path: Path
    metadata_path: Path
    metadata: dict[str, Any]


def generate_asymmetric_geometric_phantom(
    output_dir: Path,
    *,
    shape: tuple[int, int, int] = (128, 128, 96),
    spacing_mm: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> AsymmetricPhantomBundle:
    """Create deterministic asymmetric RAS NIfTI volumes + multi-label mask + raw ADC."""
    output_dir.mkdir(parents=True, exist_ok=True)
    nx, ny, nz = shape
    sx, sy, sz = spacing_mm

    # Canonical RAS affine with explicit physical origin at (-64, -64, -48) mm
    affine = np.array(
        [
            [sx, 0.0, 0.0, -(nx * sx) / 2.0],
            [0.0, sy, 0.0, -(ny * sy) / 2.0],
            [0.0, 0.0, sz, -(nz * sz) / 2.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    axcodes = "".join(nib.orientations.aff2axcodes(affine))
    assert axcodes == "RAS", f"Expected RAS phantom affine, got {axcodes}"

    xx, yy, zz = np.meshgrid(
        np.arange(nx, dtype=np.float32),
        np.arange(ny, dtype=np.float32),
        np.arange(nz, dtype=np.float32),
        indexing="ij",
    )
    cx, cy, cz = nx / 2.0, ny / 2.0, nz / 2.0

    # Ellipsoidal brain envelope
    brain = (((xx - cx) / 46.0) ** 2 + ((yy - cy) / 52.0) ** 2 + ((zz - cz) / 36.0) ** 2) <= 1.0

    t1ce = np.zeros(shape, dtype=np.float32)
    flair = np.zeros(shape, dtype=np.float32)
    adc_raw = np.zeros(shape, dtype=np.float32)  # raw vendor integer convention (10^-6 mm^2/s)
    mask = np.zeros(shape, dtype=np.int16)

    t1ce[brain] = 100.0
    flair[brain] = 90.0
    adc_raw[brain] = 950.0  # -> 0.00095 mm^2/s after applying scale_factor = 1e-6

    # Landmark 1: Right-Anterior-Superior (+X, +Y, +Z in RAS) bright sphere
    ras_center = (int(cx + 26), int(cy + 24), int(cz + 18))
    ras_sphere = (
        ((xx - ras_center[0]) ** 2 + (yy - ras_center[1]) ** 2 + (zz - ras_center[2]) ** 2) <= 5.0**2
    )
    t1ce[ras_sphere] = 280.0
    flair[ras_sphere] = 240.0

    # Landmark 2: Left-Posterior-Inferior (-X, -Y, -Z in RAS) asymmetric bar
    lpi_bar = (
        (xx >= int(cx - 32))
        & (xx <= int(cx - 22))
        & (yy >= int(cy - 28))
        & (yy <= int(cy - 24))
        & (zz >= int(cz - 20))
        & (zz <= int(cz - 14))
    )
    t1ce[lpi_bar] = 220.0
    flair[lpi_bar] = 200.0

    # Asymmetric right-hemisphere tumour (X > cx): ED (label 2), ET (label 4), NCR (label 1)
    tc_center = (cx + 18.0, cy - 6.0, cz + 4.0)
    dist_t = np.sqrt((xx - tc_center[0]) ** 2 + (yy - tc_center[1]) ** 2 + (zz - tc_center[2]) ** 2)
    ed_region = (dist_t <= 16.0) & brain
    et_region = (dist_t <= 10.5) & brain
    ncr_region = (dist_t <= 4.5) & brain

    mask[ed_region] = 2
    mask[et_region] = 4
    mask[ncr_region] = 1

    # Realistic contrast & ADC signatures inside tumour compartments
    flair[ed_region] = 210.0
    t1ce[et_region] = 250.0
    t1ce[ncr_region] = 45.0
    adc_raw[ed_region] = 1350.0   # vasogenic edema: higher ADC (0.00135 mm^2/s)
    adc_raw[et_region] = 580.0    # candidate low-ADC subregion (0.00058 mm^2/s)
    adc_raw[ncr_region] = 1850.0  # necrotic core: elevated ADC (0.00185 mm^2/s)

    t1ce_path = output_dir / "phantom_asymmetric_T1ce.nii.gz"
    flair_path = output_dir / "phantom_asymmetric_FLAIR.nii.gz"
    adc_raw_path = output_dir / "phantom_asymmetric_ADC_raw.nii.gz"
    mask_path = output_dir / "phantom_asymmetric_mask.nii.gz"

    nib.save(nib.Nifti1Image(t1ce, affine), str(t1ce_path))
    nib.save(nib.Nifti1Image(flair, affine), str(flair_path))
    nib.save(nib.Nifti1Image(adc_raw, affine), str(adc_raw_path))
    nib.save(nib.Nifti1Image(mask, affine), str(mask_path))

    # Compute world RAS coordinates of the key asymmetric markers
    ras_world = (affine @ np.array([ras_center[0], ras_center[1], ras_center[2], 1.0]))[:3].tolist()
    tumour_world = (affine @ np.array([tc_center[0], tc_center[1], tc_center[2], 1.0]))[:3].tolist()

    metadata: dict[str, Any] = {
        "phantom_id": "AI-LATS-ASYM-PHANTOM-V1",
        "shape": list(shape),
        "spacing_mm": list(spacing_mm),
        "orientation_code": axcodes,
        "affine_4x4": affine.tolist(),
        "adc_raw_scale_factor": 1e-6,
        "adc_raw_pixel_units": "10^-6 mm^2/s (vendor integer convention)",
        "landmarks": {
            "ras_marker_sphere_voxel": list(ras_center),
            "ras_marker_sphere_world_mm": ras_world,
            "lpi_bar_hemisphere": "Left-Posterior-Inferior (-X, -Y, -Z)",
            "tumour_center_voxel": list(tc_center),
            "tumour_center_world_mm": tumour_world,
        },
        "mask_label_dictionary": {
            "0": "background",
            "1": "NCR/NET",
            "2": "ED",
            "4": "ET_low_ADC_ring",
        },
        "files": {
            "T1ce": {"path": t1ce_path.name, "sha256": sha256_file(t1ce_path)},
            "FLAIR": {"path": flair_path.name, "sha256": sha256_file(flair_path)},
            "ADC_raw": {"path": adc_raw_path.name, "sha256": sha256_file(adc_raw_path)},
            "MASK": {"path": mask_path.name, "sha256": sha256_file(mask_path)},
        },
    }
    metadata_path = output_dir / "phantom_asymmetric_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return AsymmetricPhantomBundle(
        output_dir=output_dir,
        t1ce_path=t1ce_path,
        flair_path=flair_path,
        adc_raw_path=adc_raw_path,
        mask_path=mask_path,
        metadata_path=metadata_path,
        metadata=metadata,
    )
