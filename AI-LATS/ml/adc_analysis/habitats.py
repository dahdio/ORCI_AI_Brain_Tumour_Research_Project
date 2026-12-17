"""Experiment E03 — Calibrated Intratumoral ADC Habitat Analysis (Q25/Q20/Q10 vs 3-Cluster K-means).

Scientific integrity guarantees (ADR-004 / Protocol v1.0):
- Operates ONLY on physically calibrated ADC (`adc_calibrated_mm2s.nii.gz`, `mm^2/s`) with
  `calibration_status == 'verified'` and exact 3D physical space alignment to the tumour mask.
- Never accepts ML-normalized (`adc_ml_normalized_zscore`) volumes.
- Method A: Relative percentile thresholding (`Q25` primary + `Q10` & `Q20` sensitivity sweep).
- Method B: Deterministic 3-cluster K-means (`random_state=seed`) sorted strictly by ascending
  centroid mean ADC -> `H1` (low_adc), `H2` (intermediate_adc), `H3` (high_adc).
- Reports Q25 vs K-means H1 overlap strictly as **inter-method agreement**, never histological validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy.ndimage import label as cc_label
from sklearn.cluster import KMeans

from ailats_core.geometry.image_geometry import ImageGeometry, assert_same_physical_space
from ml.adc_analysis.domains import AnalysisDomain, extract_tumour_domain_mask
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry
from pipelines.preprocessing.adc_calibration import NORMALIZED_HEADER_MARKER


class AdcCalibrationGateError(PermissionError):
    """Raised when ADC habitat analysis is attempted without verified physical calibration."""


@dataclass(frozen=True)
class HabitatStats:
    habitat_class: str
    voxel_count: int
    volume_cm3: float
    fraction_of_domain_pct: float
    mean_adc_mm2s: float | None
    median_adc_mm2s: float | None
    iqr_adc_mm2s: float | None
    connected_components: int
    largest_component_fraction_pct: float
    centroid_world_mm: list[float] | None


@dataclass(frozen=True)
class DualHabitatAnalysisOutput:
    domain: AnalysisDomain
    geometry: ImageGeometry
    domain_voxel_count: int
    domain_volume_cm3: float
    histogram: dict[str, Any]
    distribution_stats: dict[str, float]
    percentiles_mm2s: dict[str, float]
    q25_mask: np.ndarray
    q20_mask: np.ndarray
    q10_mask: np.ndarray
    kmeans_label_map: np.ndarray  # 0=outside, 1=H1(low), 2=H2(mid), 3=H3(high)
    kmeans_centroids_mm2s: list[float]
    q25_stats: HabitatStats
    q20_stats: HabitatStats
    q10_stats: HabitatStats
    kmeans_h1_stats: HabitatStats
    kmeans_h2_stats: HabitatStats
    kmeans_h3_stats: HabitatStats
    inter_method_agreement: dict[str, Any]
    random_seed: int


def _mask_centroid_world_mm(mask: np.ndarray, affine: np.ndarray) -> list[float] | None:
    coords = np.argwhere(mask)
    if coords.size == 0:
        return None
    mean_ijk = np.array([coords[:, 0].mean(), coords[:, 1].mean(), coords[:, 2].mean(), 1.0])
    world = (affine @ mean_ijk)[:3]
    return [round(float(v), 3) for v in world]


def _compute_habitat_stats(
    habitat_class: str,
    mask: np.ndarray,
    adc_arr: np.ndarray,
    affine: np.ndarray,
    voxel_vol_cc: float,
    domain_voxels: int,
) -> HabitatStats:
    bmask = mask.astype(bool)
    voxels = int(np.count_nonzero(bmask))
    vol_cc = float(voxels * voxel_vol_cc)
    frac_pct = float((voxels / domain_voxels) * 100.0) if domain_voxels > 0 else 0.0

    if voxels == 0:
        return HabitatStats(
            habitat_class=habitat_class,
            voxel_count=0,
            volume_cm3=0.0,
            fraction_of_domain_pct=0.0,
            mean_adc_mm2s=None,
            median_adc_mm2s=None,
            iqr_adc_mm2s=None,
            connected_components=0,
            largest_component_fraction_pct=0.0,
            centroid_world_mm=None,
        )

    vals = adc_arr[bmask]
    vals = vals[np.isfinite(vals)]
    p25, p50, p75 = (float(x) for x in np.percentile(vals, [25, 50, 75]))
    labeled, n_cc = cc_label(bmask, structure=np.ones((3, 3, 3), dtype=np.int8))
    if n_cc > 0:
        counts = np.bincount(labeled.ravel())[1:]
        largest_frac = float((counts.max() / voxels) * 100.0)
    else:
        largest_frac = 0.0

    return HabitatStats(
        habitat_class=habitat_class,
        voxel_count=voxels,
        volume_cm3=round(vol_cc, 4),
        fraction_of_domain_pct=round(frac_pct, 2),
        mean_adc_mm2s=round(float(np.mean(vals)), 7),
        median_adc_mm2s=round(p50, 7),
        iqr_adc_mm2s=round(p75 - p25, 7),
        connected_components=int(n_cc),
        largest_component_fraction_pct=round(largest_frac, 2),
        centroid_world_mm=_mask_centroid_world_mm(bmask, affine),
    )


def compute_mask_agreement(
    mask_a: np.ndarray,
    mask_b: np.ndarray,
    affine: np.ndarray,
    voxel_vol_cc: float,
) -> dict[str, Any]:
    """Compute spatial overlap and centroid shift between two candidate masks."""
    a = mask_a.astype(bool)
    b = mask_b.astype(bool)
    inter = int(np.count_nonzero(a & b))
    union = int(np.count_nonzero(a | b))
    na = int(np.count_nonzero(a))
    nb = int(np.count_nonzero(b))

    dice = float((2.0 * inter) / (na + nb)) if (na + nb) > 0 else 1.0
    iou = float(inter / union) if union > 0 else 1.0
    vol_a = na * voxel_vol_cc
    vol_b = nb * voxel_vol_cc
    ca = _mask_centroid_world_mm(a, affine)
    cb = _mask_centroid_world_mm(b, affine)
    shift_mm = (
        round(float(np.linalg.norm(np.array(ca) - np.array(cb))), 3)
        if ca is not None and cb is not None
        else None
    )
    return {
        "dice": round(dice, 5),
        "iou": round(iou, 5),
        "volume_a_cm3": round(vol_a, 4),
        "volume_b_cm3": round(vol_b, 4),
        "volume_diff_cm3": round(vol_b - vol_a, 4),
        "centroid_shift_mm": shift_mm,
        "evidence_interpretation": "inter_method_agreement_not_histological_validation",
    }


def compute_adc_repeatability_metrics(
    mask_scan1: np.ndarray,
    mask_scan2: np.ndarray,
    affine: np.ndarray,
    spacing_mm: tuple[float, float, float],
) -> dict[str, Any]:
    """Evaluate test-retest repeatability of candidate low-ADC habitats (e.g., QIN-GBM pairs)."""
    voxel_vol_cc = float(spacing_mm[0] * spacing_mm[1] * spacing_mm[2]) / 1000.0
    base = compute_mask_agreement(mask_scan1, mask_scan2, affine, voxel_vol_cc)
    mean_v = (base["volume_a_cm3"] + base["volume_b_cm3"]) / 2.0
    vol_rel_diff_pct = (
        round(abs(base["volume_b_cm3"] - base["volume_a_cm3"]) / mean_v * 100.0, 2)
        if mean_v > 0
        else 0.0
    )
    return {
        **base,
        "volume_relative_difference_pct": vol_rel_diff_pct,
        "evaluation_type": "test_retest_repeatability",
    }


def run_dual_adc_habitat_analysis_arrays(
    adc_mm2s: np.ndarray,
    tumour_mask: np.ndarray,
    geometry: ImageGeometry,
    *,
    domain: AnalysisDomain = "whole_tumour",
    label_dictionary: dict[str, Any] | None = None,
    necrosis_label_value: int | None = None,
    random_seed: int = 42,
    histogram_bins: int = 40,
) -> DualHabitatAnalysisOutput:
    """Pure array engine for Q25/Q20/Q10 vs 3-cluster K-means (unit-testable on synthetic arrays)."""
    domain_mask = extract_tumour_domain_mask(
        tumour_mask,
        domain,
        label_dictionary=label_dictionary,
        necrosis_label_value=necrosis_label_value,
    )
    valid_domain = domain_mask & np.isfinite(adc_mm2s) & (adc_mm2s > 0)
    vals = adc_mm2s[valid_domain].astype(np.float64)
    if vals.size < 10:
        raise ValueError(
            f"Insufficient valid positive calibrated ADC voxels inside '{domain}' domain (found {vals.size}, need >= 10)"
        )

    affine = geometry.affine_array()
    sx, sy, sz = geometry.spacing_mm
    voxel_vol_cc = float(sx * sy * sz) / 1000.0
    dom_voxels = int(vals.size)
    dom_vol_cc = round(dom_voxels * voxel_vol_cc, 4)

    # Distribution & histogram (physical units: mm^2/s)
    p05, p10, p20, p25, p50, p75, p95 = (
        float(v) for v in np.percentile(vals, [5, 10, 20, 25, 50, 75, 95])
    )
    counts, edges = np.histogram(vals, bins=histogram_bins)
    histogram = {
        "unit": "mm2/s",
        "bin_edges_mm2s": [round(float(e), 7) for e in edges.tolist()],
        "bin_centers_mm2s": [
            round(float((edges[i] + edges[i + 1]) / 2.0), 7) for i in range(len(counts))
        ],
        "counts": [int(c) for c in counts.tolist()],
    }
    dist_stats = {
        "mean_mm2s": round(float(np.mean(vals)), 7),
        "std_mm2s": round(float(np.std(vals)), 7),
        "median_mm2s": round(p50, 7),
        "iqr_mm2s": round(p75 - p25, 7),
        "p05_mm2s": round(p05, 7),
        "p95_mm2s": round(p95, 7),
    }
    percentiles = {
        "Q10": round(p10, 7),
        "Q20": round(p20, 7),
        "Q25": round(p25, 7),
        "Q50": round(p50, 7),
        "Q75": round(p75, 7),
    }

    # Method A: Relative percentile thresholding (Q25 primary + Q20 / Q10 sensitivity)
    q25_mask = (valid_domain & (adc_mm2s <= p25)).astype(np.uint8)
    q20_mask = (valid_domain & (adc_mm2s <= p20)).astype(np.uint8)
    q10_mask = (valid_domain & (adc_mm2s <= p10)).astype(np.uint8)

    # Method B: 3-cluster K-means sorted strictly by ascending centroid mean ADC (H1 < H2 < H3)
    km = KMeans(n_clusters=3, random_state=random_seed, n_init=10)
    raw_labels = km.fit_predict(vals.reshape(-1, 1))
    raw_centers = km.cluster_centers_.ravel()
    order = np.argsort(raw_centers)  # ascending centroid mean ADC -> 0:H1(low), 1:H2(mid), 2:H3(high)
    remap = np.zeros(3, dtype=np.uint8)
    for new_idx, old_idx in enumerate(order):
        remap[old_idx] = new_idx + 1  # 1=H1, 2=H2, 3=H3

    sorted_centers = [round(float(raw_centers[i]), 7) for i in order]
    sorted_labels = remap[raw_labels]

    kmeans_map = np.zeros(adc_mm2s.shape, dtype=np.uint8)
    kmeans_map[valid_domain] = sorted_labels

    h1_mask = (kmeans_map == 1).astype(np.uint8)
    h2_mask = (kmeans_map == 2).astype(np.uint8)
    h3_mask = (kmeans_map == 3).astype(np.uint8)

    q25_stats = _compute_habitat_stats("low_adc", q25_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)
    q20_stats = _compute_habitat_stats("low_adc", q20_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)
    q10_stats = _compute_habitat_stats("low_adc", q10_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)
    h1_stats = _compute_habitat_stats("low_adc", h1_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)
    h2_stats = _compute_habitat_stats("intermediate_adc", h2_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)
    h3_stats = _compute_habitat_stats("high_adc", h3_mask, adc_mm2s, affine, voxel_vol_cc, dom_voxels)

    agreement = {
        "q25_vs_kmeans_h1": compute_mask_agreement(q25_mask, h1_mask, affine, voxel_vol_cc),
        "q20_vs_kmeans_h1": compute_mask_agreement(q20_mask, h1_mask, affine, voxel_vol_cc),
        "q10_vs_kmeans_h1": compute_mask_agreement(q10_mask, h1_mask, affine, voxel_vol_cc),
        "evidence_statement": (
            "Inter-method agreement between statistical ADC habitat definitions (Q25 vs 3-cluster "
            "K-means H1). This quantifies algorithmic concordance, NOT histological validation."
        ),
    }

    return DualHabitatAnalysisOutput(
        domain=domain,
        geometry=geometry,
        domain_voxel_count=dom_voxels,
        domain_volume_cm3=dom_vol_cc,
        histogram=histogram,
        distribution_stats=dist_stats,
        percentiles_mm2s=percentiles,
        q25_mask=q25_mask,
        q20_mask=q20_mask,
        q10_mask=q10_mask,
        kmeans_label_map=kmeans_map,
        kmeans_centroids_mm2s=sorted_centers,
        q25_stats=q25_stats,
        q20_stats=q20_stats,
        q10_stats=q10_stats,
        kmeans_h1_stats=h1_stats,
        kmeans_h2_stats=h2_stats,
        kmeans_h3_stats=h3_stats,
        inter_method_agreement=agreement,
        random_seed=random_seed,
    )


def run_dual_adc_habitat_analysis_nifti(
    calibrated_adc_path: Path,
    tumour_mask_path: Path,
    *,
    calibration_status: str,
    domain: AnalysisDomain = "whole_tumour",
    label_dictionary: dict[str, Any] | None = None,
    necrosis_label_value: int | None = None,
    random_seed: int = 42,
) -> DualHabitatAnalysisOutput:
    """Server-side gated NIfTI entry point: requires calibration_status=='verified' & affine match."""
    if calibration_status != "verified":
        raise AdcCalibrationGateError(
            f"ADC habitat analysis blocked: calibration_status='{calibration_status}' (must be 'verified')."
        )

    adc_img = nib.load(str(calibrated_adc_path))
    descrip = bytes(adc_img.header["descrip"]).decode("ascii", errors="ignore")
    if NORMALIZED_HEADER_MARKER in descrip:
        raise AdcCalibrationGateError(
            "ADC habitat analysis blocked: input is an ML-normalized copy, not physical adc_calibrated_mm2s."
        )

    adc_geom, _, _ = extract_nifti_geometry(calibrated_adc_path)
    mask_geom, _, _ = extract_nifti_geometry(tumour_mask_path)
    assert_same_physical_space(adc_geom, mask_geom)

    adc_arr = np.asarray(adc_img.get_fdata(dtype=np.float32), dtype=np.float32)
    mask_arr = np.rint(np.asanyarray(nib.load(str(tumour_mask_path)).dataobj)).astype(np.int16)

    return run_dual_adc_habitat_analysis_arrays(
        adc_arr,
        mask_arr,
        adc_geom,
        domain=domain,
        label_dictionary=label_dictionary,
        necrosis_label_value=necrosis_label_value,
        random_seed=random_seed,
    )
