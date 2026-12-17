"""Validated Python-to-matRad v3.2.3 (.mat) Builder, Brain CT Safe Cropper & Physical Dose Importer.

Engine Isolation Contract (ADR-005):
- Planning CT (`ct`) and structure cell array (`cst`) are built in Python and saved as standard
  MATLAB/Octave `.mat` files using exact `matRad v3.2.3` `[Y, X, Z]` cube ordering and 1-based
  Fortran linear voxel indices (`order='F'`).
- All physical dose grids imported from Octave (`physicalDose`) are converted back to NIfTI
  `[X, Y, Z]` on the exact planning CT affine and verified for finite Gy ranges (`0 <= D <= 150 Gy`).
- Includes explicit 32-bit GNU Octave indexing & Colab CPU RAM preflight gating before execution.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import nibabel as nib
import numpy as np
from scipy.io import loadmat, savemat

from ailats_core.geometry.image_geometry import ImageGeometry, assert_same_physical_space
from ailats_core.storage.artifact_store import sha256_file
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry

INT32_MAX = 2_147_483_647


@dataclass(frozen=True)
class OctavePreflightEstimate:
    ct_cube_dim_yxz: list[int]
    ct_voxel_count: int
    dose_grid_mm: list[float]
    dose_grid_dim_yxz: list[int]
    dose_voxel_count: int
    estimated_bixels: int
    estimated_dij_nnz: int
    estimated_peak_ram_gb: float
    octave_int32_index_safe: bool
    colab_cpu_ram_safe: bool
    recommendation: str


@dataclass(frozen=True)
class BrainCtCropResult:
    cropped_ct_path: str
    cropped_ct_sha256: str
    cropped_structure_paths: dict[str, str]
    original_shape_xyz: list[int]
    cropped_shape_xyz: list[int]
    crop_slices_xyz: list[list[int]]
    transport_margin_mm: float
    body_preserved_100pct: bool
    targets_oars_preserved_100pct: bool
    preflight_3mm: OctavePreflightEstimate


@dataclass(frozen=True)
class MatRadStructureSpec:
    name: str
    structure_type: Literal["TARGET", "OAR", "IGNORED"]
    mask_path: Path | None = None
    mask_array: np.ndarray | None = None
    priority: int = 2
    alpha_x: float = 0.1
    beta_x: float = 0.05


@dataclass(frozen=True)
class MatRadInputValidationResult:
    mat_path: str
    mat_sha256: str
    cube_dim_yxz: list[int]
    resolution_mm_xyz: list[float]
    structure_summaries: list[dict[str, Any]]
    preflight_3mm: OctavePreflightEstimate
    matrad_schema_version: str


@dataclass(frozen=True)
class MatRadDoseImportResult:
    dose_nifti_path: str
    dose_sha256: str
    shape_xyz: list[int]
    min_gy: float
    max_gy: float
    mean_gy: float
    unit: str


def estimate_octave_32bit_preflight(
    shape_xyz: tuple[int, int, int],
    spacing_mm_xyz: tuple[float, float, float],
    *,
    dose_grid_mm: tuple[float, float, float] = (3.0, 3.0, 3.0),
    num_beams: int = 9,
    bixel_width_mm: float = 5.0,
    colab_ram_budget_gb: float = 10.0,
) -> OctavePreflightEstimate:
    """Estimate 32-bit GNU Octave linear indexing safety and peak sparse Dij matrix RAM."""
    nx, ny, nz = shape_xyz
    sx, sy, sz = spacing_mm_xyz
    ct_voxels = int(nx * ny * nz)

    dx = max(1, int(np.ceil((nx * sx) / dose_grid_mm[0])))
    dy = max(1, int(np.ceil((ny * sy) / dose_grid_mm[1])))
    dz = max(1, int(np.ceil((nz * sz) / dose_grid_mm[2])))
    dose_voxels = int(dx * dy * dz)

    # Conservative upper bound for 9-beam cranial IMRT bixels and ~2.5% sparse Dij density
    field_span_mm = max(80.0, min(180.0, max(nx * sx, ny * sy) * 0.55))
    bixels_per_beam = int((field_span_mm / bixel_width_mm) ** 2)
    total_bixels = int(num_beams * bixels_per_beam)
    dij_nnz = int(dose_voxels * total_bixels * 0.025)

    # Sparse CSC double (8B val + 4B row idx) + Octave workspace overhead (~2.5x)
    dij_bytes = dij_nnz * 12 * 2.5 + ct_voxels * 16
    est_ram_gb = round(float(dij_bytes) / (1024.0**3), 3)

    int32_safe = (ct_voxels < INT32_MAX) and (dose_voxels < INT32_MAX) and (dij_nnz < INT32_MAX)
    ram_safe = est_ram_gb <= colab_ram_budget_gb
    rec = (
        "PASS: Safe for GNU Octave 8.4 (32-bit indexing) on Colab CPU."
        if (int32_safe and ram_safe)
        else "WARN: Exceeds 32-bit Octave index or Colab CPU RAM budget; crop CT or keep 3mm grid / MATLAB fallback."
    )
    return OctavePreflightEstimate(
        ct_cube_dim_yxz=[ny, nx, nz],
        ct_voxel_count=ct_voxels,
        dose_grid_mm=[float(d) for d in dose_grid_mm],
        dose_grid_dim_yxz=[dy, dx, dz],
        dose_voxel_count=dose_voxels,
        estimated_bixels=total_bixels,
        estimated_dij_nnz=dij_nnz,
        estimated_peak_ram_gb=est_ram_gb,
        octave_int32_index_safe=int32_safe,
        colab_cpu_ram_safe=ram_safe,
        recommendation=rec,
    )


def crop_brain_ct_for_matrad(
    ct_nifti_path: Path,
    structure_mask_paths: dict[str, Path],
    out_dir: Path,
    *,
    transport_margin_mm: float = 20.0,
    dose_grid_mm: tuple[float, float, float] = (3.0, 3.0, 3.0),
) -> BrainCtCropResult:
    """Crop brain CT & aligned structures safely while preserving 100% of BODY, targets, OARs & beam margins."""
    ct_geom, _, _ = extract_nifti_geometry(ct_nifti_path)
    ct_img = nib.load(str(ct_nifti_path))
    ct_arr = np.asarray(ct_img.get_fdata(dtype=np.float32), dtype=np.float32)
    affine = ct_geom.affine_array()
    nx, ny, nz = ct_geom.shape
    sx, sy, sz = ct_geom.spacing_mm

    union_mask = np.zeros((nx, ny, nz), dtype=bool)
    loaded_masks: dict[str, np.ndarray] = {}
    for name, mpath in structure_mask_paths.items():
        mgeom, _, _ = extract_nifti_geometry(mpath)
        assert_same_physical_space(ct_geom, mgeom)
        marr = (np.asanyarray(nib.load(str(mpath)).dataobj) > 0).astype(np.uint8)
        loaded_masks[name] = marr
        union_mask |= marr > 0

    if not np.any(union_mask):
        # Fallback to head tissue HU > -500 if no BODY mask provided
        union_mask = ct_arr > -500.0
    if not np.any(union_mask):
        raise ValueError("Cannot determine cranial bounding box: all CT voxels are air and masks are empty.")

    coords = np.argwhere(union_mask)
    mx = int(np.ceil(transport_margin_mm / sx))
    my = int(np.ceil(transport_margin_mm / sy))
    mz = int(np.ceil(transport_margin_mm / sz))

    x0 = max(0, int(coords[:, 0].min()) - mx)
    x1 = min(nx, int(coords[:, 0].max()) + 1 + mx)
    y0 = max(0, int(coords[:, 1].min()) - my)
    y1 = min(ny, int(coords[:, 1].max()) + 1 + my)
    z0 = max(0, int(coords[:, 2].min()) - mz)
    z1 = min(nz, int(coords[:, 2].max()) + 1 + mz)

    # Shift NIfTI affine origin accurately for the cropped subvolume
    new_affine = affine.copy()
    new_affine[:3, 3] = (affine @ np.array([x0, y0, z0, 1.0]))[:3]

    out_dir.mkdir(parents=True, exist_ok=True)
    cropped_ct = ct_arr[x0:x1, y0:y1, z0:z1]
    cropped_ct_path = out_dir / "planning_ct_cropped.nii.gz"
    nib.save(nib.Nifti1Image(cropped_ct, new_affine), str(cropped_ct_path))

    cropped_paths: dict[str, str] = {}
    body_preserved = True
    targets_oars_preserved = True
    for name, marr in loaded_masks.items():
        orig_cnt = int(np.count_nonzero(marr))
        sub = marr[x0:x1, y0:y1, z0:z1]
        sub_cnt = int(np.count_nonzero(sub))
        if sub_cnt != orig_cnt:
            if name.upper() == "BODY":
                body_preserved = False
            else:
                targets_oars_preserved = False
        sp = out_dir / f"mask_{name}_cropped.nii.gz"
        nib.save(nib.Nifti1Image(sub.astype(np.uint8), new_affine), str(sp))
        cropped_paths[name] = str(sp)

    if not body_preserved or not targets_oars_preserved:
        raise ValueError("Crop safety violation: BODY or target/OAR voxels were clipped!")

    preflight = estimate_octave_32bit_preflight(
        cropped_ct.shape,
        ct_geom.spacing_mm,
        dose_grid_mm=dose_grid_mm,
    )
    return BrainCtCropResult(
        cropped_ct_path=str(cropped_ct_path),
        cropped_ct_sha256=sha256_file(cropped_ct_path),
        cropped_structure_paths=cropped_paths,
        original_shape_xyz=[nx, ny, nz],
        cropped_shape_xyz=list(cropped_ct.shape),
        crop_slices_xyz=[[x0, x1], [y0, y1], [z0, z1]],
        transport_margin_mm=transport_margin_mm,
        body_preserved_100pct=body_preserved,
        targets_oars_preserved_100pct=targets_oars_preserved,
        preflight_3mm=preflight,
    )


def _nifti_xyz_to_matrad_yxz(arr_xyz: np.ndarray) -> np.ndarray:
    """Transpose NIfTI [X, Y, Z] array to matRad MATLAB/Octave [Y, X, Z] convention."""
    return np.ascontiguousarray(np.transpose(arr_xyz, (1, 0, 2)))


def _matrad_yxz_to_nifti_xyz(arr_yxz: np.ndarray) -> np.ndarray:
    """Transpose matRad MATLAB/Octave [Y, X, Z] array back to NIfTI [X, Y, Z] convention."""
    return np.ascontiguousarray(np.transpose(arr_yxz, (1, 0, 2)))


def build_matrad_input_mat(
    ct_nifti_path: Path,
    structures: list[MatRadStructureSpec],
    out_mat_path: Path,
    *,
    case_code: str,
    track: str = "e04a_matched",
    dose_grid_mm: tuple[float, float, float] = (3.0, 3.0, 3.0),
    prescription_gy: float = 60.0,
    boost_gy: float | None = 70.0,
    fractions: int = 30,
    gantry_angles: list[int] | None = None,
    bixel_width_mm: float = 5.0,
    oar_constraints_gy: dict[str, float] | None = None,
) -> MatRadInputValidationResult:
    """Construct a validated `matRad v3.2.3` `.mat` input bundle (`ct`, `cst`, `ailats_pln_cfg`)."""
    ct_geom, _, _ = extract_nifti_geometry(ct_nifti_path)
    ct_img = nib.load(str(ct_nifti_path))
    ct_xyz = np.asarray(ct_img.get_fdata(dtype=np.float32), dtype=np.float64)
    if not np.all(np.isfinite(ct_xyz)):
        raise ValueError("Planning CT contains non-finite (NaN/Inf) HU values.")

    ct_yxz = _nifti_xyz_to_matrad_yxz(ct_xyz)
    ny, nx, nz = ct_yxz.shape
    sx, sy, sz = ct_geom.spacing_mm
    total_voxels = int(ny * nx * nz)
    voxel_vol_cc = float(sx * sy * sz) / 1000.0

    preflight = estimate_octave_32bit_preflight(
        ct_geom.shape,
        ct_geom.spacing_mm,
        dose_grid_mm=dose_grid_mm,
    )
    if not preflight.octave_int32_index_safe:
        raise ValueError(
            f"CT grid exceeds 32-bit GNU Octave indexing limit ({total_voxels} voxels). Crop CT first."
        )

    # Physical axis coordinates (mm) consistent with matRad cubeDim [ny, nx, nz]
    affine = ct_geom.affine_array()
    origin_x, origin_y, origin_z = (float(affine[0, 3]), float(affine[1, 3]), float(affine[2, 3]))
    x_vec = origin_x + np.arange(nx, dtype=np.float64) * sx
    y_vec = origin_y + np.arange(ny, dtype=np.float64) * sy
    z_vec = origin_z + np.arange(nz, dtype=np.float64) * sz

    cube_hu_cell = np.empty((1, 1), dtype=object)
    cube_hu_cell[0, 0] = ct_yxz

    ct_struct: dict[str, Any] = {
        "cubeHU": cube_hu_cell,
        "cubeDim": np.array([[float(ny), float(nx), float(nz)]], dtype=np.float64),
        "resolution": {"x": float(sx), "y": float(sy), "z": float(sz)},
        "numOfCtScen": np.array([[1.0]], dtype=np.float64),
        "x": x_vec.reshape(1, -1),
        "y": y_vec.reshape(1, -1),
        "z": z_vec.reshape(1, -1),
        "ailats_nifti_affine": affine,
        "ailats_orientation": ct_geom.orientation_code,
    }

    if not structures:
        raise ValueError("At least one structure (e.g., BODY, PTV) is required for matRad cst.")

    cst = np.empty((len(structures), 6), dtype=object)
    summaries: list[dict[str, Any]] = []

    for idx, spec in enumerate(structures):
        if spec.mask_array is not None:
            m_xyz = (spec.mask_array > 0).astype(np.uint8)
            if m_xyz.shape != ct_geom.shape:
                raise ValueError(
                    f"Structure '{spec.name}' shape {m_xyz.shape} != CT shape {ct_geom.shape}"
                )
        elif spec.mask_path is not None:
            m_geom, _, _ = extract_nifti_geometry(spec.mask_path)
            assert_same_physical_space(ct_geom, m_geom)
            m_xyz = (np.asanyarray(nib.load(str(spec.mask_path)).dataobj) > 0).astype(np.uint8)
        else:
            raise ValueError(f"Structure '{spec.name}' missing mask_path and mask_array")

        m_yxz = _nifti_xyz_to_matrad_yxz(m_xyz)
        # MATLAB/Octave linear indexing is 1-based column-major (Fortran order)
        flat_f = np.ravel(m_yxz > 0, order="F")
        lin_idx_1based = (np.flatnonzero(flat_f) + 1).astype(np.uint32).reshape(-1, 1)
        if lin_idx_1based.size > 0:
            if int(lin_idx_1based.min()) < 1 or int(lin_idx_1based.max()) > total_voxels:
                raise ValueError(f"Structure '{spec.name}' linear indices out of bounds [1, {total_voxels}]")

        idx_cell = np.empty((1, 1), dtype=object)
        idx_cell[0, 0] = lin_idx_1based

        cst[idx, 0] = np.array([[float(idx)]], dtype=np.float64)
        cst[idx, 1] = spec.name
        cst[idx, 2] = spec.structure_type
        cst[idx, 3] = idx_cell
        cst[idx, 4] = {
            "Priority": np.array([[float(spec.priority)]], dtype=np.float64),
            "alphaX": np.array([[float(spec.alpha_x)]], dtype=np.float64),
            "betaX": np.array([[float(spec.beta_x)]], dtype=np.float64),
            "Visible": np.array([[1.0]], dtype=np.float64),
        }
        cst[idx, 5] = np.empty((0, 0), dtype=object)

        summaries.append(
            {
                "cst_index": idx,
                "name": spec.name,
                "type": spec.structure_type,
                "voxel_count": int(lin_idx_1based.size),
                "volume_cm3": round(float(lin_idx_1based.size * voxel_vol_cc), 4),
                "priority": spec.priority,
            }
        )

    angles = gantry_angles or [0, 40, 80, 120, 160, 200, 240, 280, 320]
    oar_limits = oar_constraints_gy or {
        "Brainstem": 54.0,
        "OpticChiasm": 54.0,
        "OpticNerve_L": 54.0,
        "OpticNerve_R": 54.0,
    }

    pln_cfg: dict[str, Any] = {
        "case_code": case_code,
        "track": track,
        "engine_name": "matRad",
        "engine_version": "v3.2.3",
        "radiationMode": "photons",
        "machine": "Generic",
        "numOfFractions": np.array([[float(fractions)]], dtype=np.float64),
        "prescription_gy": np.array([[float(prescription_gy)]], dtype=np.float64),
        "boost_gy": np.array([[float(boost_gy if boost_gy is not None else prescription_gy)]], dtype=np.float64),
        "dose_grid_mm": np.array([[float(d) for d in dose_grid_mm]], dtype=np.float64),
        "gantry_angles": np.array([angles], dtype=np.float64),
        "bixel_width_mm": np.array([[float(bixel_width_mm)]], dtype=np.float64),
        "oar_limits_gy": {k: np.array([[float(v)]], dtype=np.float64) for k, v in oar_limits.items()},
        "simulation_disclaimer": "IN_SILICO_RESEARCH_SIMULATION_NOT_FOR_CLINICAL_TREATMENT",
    }

    out_mat_path.parent.mkdir(parents=True, exist_ok=True)
    savemat(
        str(out_mat_path),
        {
            "ct": ct_struct,
            "cst": cst,
            "ailats_pln_cfg": pln_cfg,
        },
        do_compression=True,
        oned_as="column",
    )

    return MatRadInputValidationResult(
        mat_path=str(out_mat_path),
        mat_sha256=sha256_file(out_mat_path),
        cube_dim_yxz=[ny, nx, nz],
        resolution_mm_xyz=[float(sx), float(sy), float(sz)],
        structure_summaries=summaries,
        preflight_3mm=preflight,
        matrad_schema_version="matRad-v3.2.3-ailats-v1",
    )


def import_matrad_dose_mat_to_nifti(
    dose_mat_path: Path,
    reference_ct_nifti_path: Path,
    out_dose_nifti_path: Path,
    *,
    dose_field: str = "physicalDose",
) -> MatRadDoseImportResult:
    """Import an Octave/matRad physical dose `.mat` (Gy) to NIfTI aligned to the planning CT affine."""
    ct_geom, _, _ = extract_nifti_geometry(reference_ct_nifti_path)
    mat_data = loadmat(str(dose_mat_path), squeeze_me=False)

    if dose_field in mat_data:
        dose_yxz = np.asarray(mat_data[dose_field], dtype=np.float32)
    elif "resultGUI" in mat_data:
        rg = mat_data["resultGUI"]
        dose_yxz = np.asarray(rg[0, 0][dose_field], dtype=np.float32)
    else:
        raise ValueError(
            f"Dose matrix '{dose_field}' not found in {dose_mat_path.name} (keys={list(mat_data.keys())})"
        )

    dose_xyz = _matrad_yxz_to_nifti_xyz(dose_yxz)
    if dose_xyz.shape != ct_geom.shape:
        raise ValueError(
            f"Imported dose shape {dose_xyz.shape} does not match planning CT shape {ct_geom.shape}."
        )
    if not np.all(np.isfinite(dose_xyz)):
        raise ValueError("Imported physical dose grid contains non-finite (NaN/Inf) values.")

    min_gy = float(dose_xyz.min())
    max_gy = float(dose_xyz.max())
    if min_gy < -1e-4 or max_gy > 150.0:
        raise ValueError(
            f"Physical dose range [{min_gy:.4f}, {max_gy:.4f}] Gy outside plausible cranial RT bounds [0, 150] Gy."
        )

    dose_xyz = np.clip(dose_xyz, 0.0, None).astype(np.float32)
    out_dose_nifti_path.parent.mkdir(parents=True, exist_ok=True)
    img = nib.Nifti1Image(dose_xyz, ct_geom.affine_array())
    img.header["descrip"] = b"AI-LATS matRad physicalDose Gy (In-Silico Research Only)"
    nib.save(img, str(out_dose_nifti_path))

    return MatRadDoseImportResult(
        dose_nifti_path=str(out_dose_nifti_path),
        dose_sha256=sha256_file(out_dose_nifti_path),
        shape_xyz=list(dose_xyz.shape),
        min_gy=round(float(dose_xyz.min()), 4),
        max_gy=round(float(dose_xyz.max()), 4),
        mean_gy=round(float(dose_xyz.mean()), 4),
        unit="Gy",
    )
