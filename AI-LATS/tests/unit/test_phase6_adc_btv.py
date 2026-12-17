"""Phase 6 Analytical Unit Tests — Calibrated ADC Habitat Analysis (E03), Candidate BTV & VTK Meshes."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np
import pytest

from ailats_core.geometry.image_geometry import GeometryMismatchError, ImageGeometry
from ml.adc_analysis.domains import (
    DomainPolicyError,
    extract_tumour_domain_mask,
    has_distinct_necrosis_label,
)
from ml.adc_analysis.habitats import (
    AdcCalibrationGateError,
    compute_adc_repeatability_metrics,
    run_dual_adc_habitat_analysis_arrays,
    run_dual_adc_habitat_analysis_nifti,
)
from ml.btv.generator import (
    DISPLAY_LABEL_BTV,
    EVIDENCE_LABEL_BTV,
    assert_btv_containment,
    generate_candidate_btv,
)
from ml.btv.mesh_builder import extract_surface_mesh_world_mm
from pipelines.preprocessing.adc_calibration import NORMALIZED_HEADER_MARKER


def _make_iso_geometry(shape: tuple[int, int, int] = (24, 24, 24)) -> ImageGeometry:
    affine = np.eye(4, dtype=np.float64)
    affine[:3, 3] = [-12.0, -12.0, -12.0]
    return ImageGeometry(
        shape=shape,
        spacing_mm=(1.0, 1.0, 1.0),
        orientation_code="RAS",
        affine_4x4=affine.tolist(),
    )


def _make_synthetic_trimodal_tumour() -> tuple[np.ndarray, np.ndarray, ImageGeometry]:
    """Build a synthetic 3D volume with 3 cleanly separated physical ADC compartments (mm^2/s).

    Tumour cube: [4:20, 4:20, 4:20] = 16x16x16 = 4096 voxels = 4.096 cm^3.
      - ET (label 4):  x in [4:8]   -> 1024 voxels (25%), low ADC  ~0.00055 mm^2/s (550e-6)
      - ED (label 2):  x in [8:14]  -> 1536 voxels (37.5%), mid ADC ~0.00125 mm^2/s (1250e-6)
      - NCR (label 1): x in [14:20] -> 1536 voxels (37.5%), high ADC ~0.00210 mm^2/s (2100e-6)
    """
    rng = np.random.default_rng(12345)
    shape = (24, 24, 24)
    geom = _make_iso_geometry(shape)

    mask = np.zeros(shape, dtype=np.int16)
    adc = np.full(shape, 0.00095, dtype=np.float32)

    mask[4:8, 4:20, 4:20] = 4  # ET
    mask[8:14, 4:20, 4:20] = 2  # ED
    mask[14:20, 4:20, 4:20] = 1  # NCR/NET

    adc[4:8, 4:20, 4:20] = rng.normal(0.00055, 0.00003, size=(4, 16, 16)).astype(np.float32)
    adc[8:14, 4:20, 4:20] = rng.normal(0.00125, 0.00003, size=(6, 16, 16)).astype(np.float32)
    adc[14:20, 4:20, 4:20] = rng.normal(0.00210, 0.00003, size=(6, 16, 16)).astype(np.float32)
    return adc, mask, geom


def test_tumour_domain_extraction_and_necrosis_policy_guard() -> None:
    _, mask, _ = _make_synthetic_trimodal_tumour()

    wt = extract_tumour_domain_mask(mask, "whole_tumour")
    tc = extract_tumour_domain_mask(mask, "tumour_core")
    et = extract_tumour_domain_mask(mask, "enhancing_tumour")

    assert int(wt.sum()) == 4096
    assert int(tc.sum()) == 1024 + 1536  # ET (4) + NCR/NET (1)
    assert int(et.sum()) == 1024

    # UCSF-PDGM / BraTS combined label 1 (NCR/NET) MUST block necrosis_excluded_core
    ucsf_dict = {"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"}
    assert has_distinct_necrosis_label(ucsf_dict) is False
    with pytest.raises(DomainPolicyError, match="necrosis_excluded_core is prohibited"):
        extract_tumour_domain_mask(
            mask,
            "necrosis_excluded_core",
            label_dictionary=ucsf_dict,
            necrosis_label_value=1,
        )

    # Explicit separate necrosis vs non-enhancing tumour labels MUST be permitted
    split_dict = {
        "0": "background",
        "1": "necrosis",
        "2": "edema",
        "3": "non_enhancing_tumour",
        "4": "enhancing_tumour",
    }
    assert has_distinct_necrosis_label(split_dict) is True
    split_mask = mask.copy()
    split_mask[14:16, 4:20, 4:20] = 3  # separate NET (512 voxels)
    nec_excl = extract_tumour_domain_mask(
        split_mask,
        "necrosis_excluded_core",
        label_dictionary=split_dict,
        necrosis_label_value=1,
    )
    assert int(nec_excl.sum()) == 1024 + 512


def test_dual_adc_habitats_q25_and_deterministic_kmeans_ordering() -> None:
    adc, mask, geom = _make_synthetic_trimodal_tumour()

    res1 = run_dual_adc_habitat_analysis_arrays(adc, mask, geom, domain="whole_tumour", random_seed=42)
    res2 = run_dual_adc_habitat_analysis_arrays(adc, mask, geom, domain="whole_tumour", random_seed=42)

    # Exact determinism across repeated runs with identical seed
    assert np.array_equal(res1.kmeans_label_map, res2.kmeans_label_map)
    assert res1.kmeans_centroids_mm2s == res2.kmeans_centroids_mm2s

    # Strictly ascending centroid ordering: H1 < H2 < H3
    c1, c2, c3 = res1.kmeans_centroids_mm2s
    assert c1 < c2 < c3
    assert abs(c1 - 0.00055) < 0.00005
    assert abs(c2 - 0.00125) < 0.00005
    assert abs(c3 - 0.00210) < 0.00005

    # Exact 25% / 20% / 10% percentile monotonicity
    assert res1.percentiles_mm2s["Q10"] < res1.percentiles_mm2s["Q20"] < res1.percentiles_mm2s["Q25"]
    assert res1.q10_stats.voxel_count < res1.q20_stats.voxel_count < res1.q25_stats.voxel_count
    assert abs(res1.q25_stats.fraction_of_domain_pct - 25.0) <= 0.25

    # On this cleanly separated trimodal phantom where low-ADC is exactly 25%, Q25 & K-means H1 converge
    agr = res1.inter_method_agreement["q25_vs_kmeans_h1"]
    assert agr["dice"] > 0.98
    assert agr["iou"] > 0.96
    assert agr["centroid_shift_mm"] is not None and agr["centroid_shift_mm"] < 0.5
    assert agr["evidence_interpretation"] == "inter_method_agreement_not_histological_validation"


def test_nifti_calibration_gate_blocks_unverified_normalized_and_mismatched_affine(tmp_path: Path) -> None:
    adc, mask, geom = _make_synthetic_trimodal_tumour()
    affine = geom.affine_array()

    cal_path = tmp_path / "adc_cal.nii.gz"
    norm_path = tmp_path / "adc_norm.nii.gz"
    mask_path = tmp_path / "mask.nii.gz"
    bad_mask_path = tmp_path / "mask_shifted.nii.gz"

    nib.save(nib.Nifti1Image(adc, affine), str(cal_path))
    norm_img = nib.Nifti1Image(adc, affine)
    norm_img.header["descrip"] = f"AI-LATS {NORMALIZED_HEADER_MARKER}".encode("ascii")
    nib.save(norm_img, str(norm_path))
    nib.save(nib.Nifti1Image(mask, affine), str(mask_path))

    shifted_affine = affine.copy()
    shifted_affine[0, 3] += 5.0
    nib.save(nib.Nifti1Image(mask, shifted_affine), str(bad_mask_path))

    # 1. Block unverified calibration_status
    with pytest.raises(AdcCalibrationGateError, match="calibration_status='pending'"):
        run_dual_adc_habitat_analysis_nifti(cal_path, mask_path, calibration_status="pending")

    # 2. Block ML-normalized ADC copies even if caller claims verified
    with pytest.raises(AdcCalibrationGateError, match="ML-normalized copy"):
        run_dual_adc_habitat_analysis_nifti(norm_path, mask_path, calibration_status="verified")

    # 3. Block affine mismatch between calibrated ADC and tumour mask
    with pytest.raises(GeometryMismatchError):
        run_dual_adc_habitat_analysis_nifti(cal_path, bad_mask_path, calibration_status="verified")


def test_candidate_btv_prefilter_postfilter_containment_and_mesh() -> None:
    _, mask, geom = _make_synthetic_trimodal_tumour()
    domain_mask = extract_tumour_domain_mask(mask, "whole_tumour")

    # Build a synthetic low-ADC mask with:
    # - 1 main core inside tumour (6x6x6 = 216 voxels = 0.216 cm^3)
    # - 1 tiny speck inside tumour (2x2x2 = 8 voxels = 0.008 cm^3 -> filtered out at min=0.05 cm^3)
    # - 1 spurious outside blob at [0:2, 0:2, 0:2] -> MUST be clipped by BTV = Tumour ∩ LowADC
    low_adc = np.zeros_like(domain_mask, dtype=np.uint8)
    low_adc[5:11, 5:11, 5:11] = 1
    low_adc[16:18, 16:18, 16:18] = 1
    low_adc[0:2, 0:2, 0:2] = 1  # outside tumour

    btv = generate_candidate_btv(
        domain_mask,
        low_adc,
        geom,
        method_label="Q25",
        min_component_cm3=0.05,
    )

    assert btv.containment_passed is True
    assert btv.outside_voxel_count == 0
    assert btv.evidence_label == EVIDENCE_LABEL_BTV
    assert btv.display_label == DISPLAY_LABEL_BTV

    # Pre-filter preserves BOTH interior components (216 + 8 = 224 voxels = 0.224 cm^3)
    assert btv.pre_filter_voxel_count == 224
    assert btv.pre_filter_components == 2
    assert abs(btv.pre_filter_volume_cm3 - 0.224) < 1e-4

    # Post-filter removes the tiny 0.008 cm^3 speck while keeping the 0.216 cm^3 core
    assert btv.post_filter_voxel_count == 216
    assert btv.post_filter_components == 1
    assert btv.removed_components_count == 1
    assert abs(btv.post_filter_volume_cm3 - 0.216) < 1e-4

    # Containment helper detects a forced outside violation
    bad_btv = btv.post_filter_mask.copy()
    bad_btv[0, 0, 0] = 1
    ok, outside_n = assert_btv_containment(bad_btv, domain_mask)
    assert ok is False and outside_n == 1

    # Lightweight VTK.js display mesh extracts valid watertight world-mm PolyData
    mesh = extract_surface_mesh_world_mm(btv.post_filter_mask, geom, name="test_btv", step_size=1)
    assert mesh["purpose"] == "display_derivative_only_not_scientific_truth"
    assert mesh["vertex_count"] > 0
    assert mesh["triangle_count"] > 0
    assert len(mesh["points"]) == mesh["vertex_count"] * 3
    assert len(mesh["polys"]) == mesh["triangle_count"] * 4


def test_qin_gbm_repeatability_metrics() -> None:
    geom = _make_iso_geometry((20, 20, 20))
    m1 = np.zeros((20, 20, 20), dtype=np.uint8)
    m2 = np.zeros((20, 20, 20), dtype=np.uint8)
    m1[5:11, 5:11, 5:11] = 1
    m2[5:11, 5:11, 6:12] = 1  # 1-voxel shift along Z (1 mm)

    rep = compute_adc_repeatability_metrics(m1, m2, geom.affine_array(), geom.spacing_mm)
    assert rep["evaluation_type"] == "test_retest_repeatability"
    assert abs(rep["centroid_shift_mm"] - 1.0) < 1e-3
    assert 0.80 < rep["dice"] < 0.85
    assert rep["volume_relative_difference_pct"] == 0.0
