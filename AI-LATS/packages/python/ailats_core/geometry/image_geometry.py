"""Physical image geometry contracts and assertions (never align by shape alone)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


class GeometryMismatchError(ValueError):
    """Raised when two medical volumes do not share compatible physical space."""


@dataclass(frozen=True)
class ImageGeometry:
    """Canonical physical geometry metadata preserved across all AI-LATS stages."""

    shape: tuple[int, int, int]
    spacing_mm: tuple[float, float, float]
    orientation_code: str
    affine_4x4: tuple[
        tuple[float, float, float, float],
        tuple[float, float, float, float],
        tuple[float, float, float, float],
        tuple[float, float, float, float],
    ]
    physical_units: str | None = None

    def affine_array(self) -> np.ndarray:
        arr = np.asarray(self.affine_4x4, dtype=np.float64)
        if arr.shape != (4, 4):
            raise GeometryMismatchError(f"Expected 4x4 affine matrix, got {arr.shape}")
        if not np.all(np.isfinite(arr)):
            raise GeometryMismatchError("Affine matrix contains non-finite values")
        return arr

    def assert_valid(self) -> None:
        if len(self.shape) != 3 or any(d <= 0 for d in self.shape):
            raise GeometryMismatchError(f"Invalid 3D shape: {self.shape}")
        if len(self.spacing_mm) != 3 or any((not np.isfinite(s) or s <= 0.0) for s in self.spacing_mm):
            raise GeometryMismatchError(f"Invalid voxel spacing (mm): {self.spacing_mm}")
        if len(self.orientation_code) != 3:
            raise GeometryMismatchError(f"Invalid 3-axis orientation code: {self.orientation_code}")
        self.affine_array()


def assert_same_physical_space(
    ref: ImageGeometry,
    other: ImageGeometry,
    *,
    affine_atol: float = 1e-3,
    spacing_atol: float = 1e-3,
) -> None:
    """Verify two volumes occupy the same voxel grid and world coordinate space."""
    ref.assert_valid()
    other.assert_valid()

    if ref.shape != other.shape:
        raise GeometryMismatchError(f"Shape mismatch: {ref.shape} != {other.shape}")
    if ref.orientation_code.upper() != other.orientation_code.upper():
        raise GeometryMismatchError(
            f"Orientation mismatch: {ref.orientation_code} != {other.orientation_code}"
        )
    if not np.allclose(ref.spacing_mm, other.spacing_mm, atol=spacing_atol, rtol=0.0):
        raise GeometryMismatchError(
            f"Spacing mismatch (mm): {ref.spacing_mm} != {other.spacing_mm}"
        )
    if not np.allclose(ref.affine_array(), other.affine_array(), atol=affine_atol, rtol=0.0):
        raise GeometryMismatchError("4x4 affine matrix mismatch beyond tolerance")


def make_geometry(
    shape: Sequence[int],
    spacing_mm: Sequence[float],
    orientation_code: str,
    affine_4x4: Sequence[Sequence[float]],
    physical_units: str | None = None,
) -> ImageGeometry:
    geom = ImageGeometry(
        shape=(int(shape[0]), int(shape[1]), int(shape[2])),
        spacing_mm=(float(spacing_mm[0]), float(spacing_mm[1]), float(spacing_mm[2])),
        orientation_code=orientation_code.upper(),
        affine_4x4=tuple(tuple(float(v) for v in row) for row in affine_4x4),  # type: ignore[arg-type]
        physical_units=physical_units,
    )
    geom.assert_valid()
    return geom
