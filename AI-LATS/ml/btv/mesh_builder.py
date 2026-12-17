"""Lightweight 3D Display Surface Mesh Generator (Marching Cubes) for VTK.js Visualization.

Architectural separation rule (Blueprint Section 7.3 / Phase 6):
- Scientific NIfTI masks (`purpose='derived_output'`) remain the authoritative voxel truth.
- Precomputed JSON triangle meshes (`purpose='display_derivative'`) are strictly visualization
  artifacts for smooth VTK.js browser rendering on 16 GB Windows laptops — never used for
  volume or radiotherapy dose calculations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from skimage.measure import marching_cubes

from ailats_core.geometry.image_geometry import ImageGeometry


def extract_surface_mesh_world_mm(
    binary_mask: np.ndarray,
    geometry: ImageGeometry,
    *,
    name: str,
    step_size: int = 2,
) -> dict[str, Any]:
    """Extract a lightweight marching-cubes surface mesh in physical world RAS mm coordinates."""
    bmask = binary_mask.astype(bool)
    if np.count_nonzero(bmask) < 8:
        return {
            "name": name,
            "purpose": "display_derivative_only_not_scientific_truth",
            "vertex_count": 0,
            "triangle_count": 0,
            "points": [],
            "polys": [],
        }

    # Pad by 1 voxel so meshes touching volume boundaries remain watertight
    padded = np.pad(bmask.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)
    try:
        verts_ijk, faces, _, _ = marching_cubes(padded, level=0.5, step_size=max(1, step_size))
    except ValueError:
        verts_ijk, faces, _, _ = marching_cubes(padded, level=0.5, step_size=1)

    # Remove pad offset and transform voxel IJK -> physical world mm using exact 4x4 affine
    verts_ijk = verts_ijk - 1.0
    ones = np.ones((verts_ijk.shape[0], 1), dtype=np.float64)
    verts_h = np.hstack([verts_ijk.astype(np.float64), ones])
    verts_world = (verts_h @ geometry.affine_array().T)[:, :3]

    # VTK.js PolyData format: flat points [x0,y0,z0,...] & polys [3, i0, i1, i2, 3, ...]
    points_flat = [round(float(v), 2) for v in verts_world.ravel().tolist()]
    polys_flat: list[int] = []
    for tri in faces.tolist():
        polys_flat.extend([3, int(tri[0]), int(tri[1]), int(tri[2])])

    return {
        "name": name,
        "purpose": "display_derivative_only_not_scientific_truth",
        "step_size": step_size,
        "vertex_count": int(verts_world.shape[0]),
        "triangle_count": int(faces.shape[0]),
        "bounds_world_mm": [
            round(float(verts_world[:, 0].min()), 2),
            round(float(verts_world[:, 0].max()), 2),
            round(float(verts_world[:, 1].min()), 2),
            round(float(verts_world[:, 1].max()), 2),
            round(float(verts_world[:, 2].min()), 2),
            round(float(verts_world[:, 2].max()), 2),
        ],
        "points": points_flat,
        "polys": polys_flat,
    }


def save_surface_mesh_json(mesh: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(mesh, separators=(",", ":")), encoding="utf-8")
    return out_path
