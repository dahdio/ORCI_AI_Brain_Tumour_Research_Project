"""Unit tests for Phase 5 supervised segmentation pipelines (E01 nnU-Net V2 & E02 SegResNet)."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np
import pytest

from ailats_core.geometry.image_geometry import GeometryMismatchError
from ml.segmentation.dataset501_builder import (
    build_dataset501_glioma,
    remap_nnunet_to_ucsf_labels,
    remap_ucsf_to_nnunet_labels,
)
from ml.segmentation.metrics import (
    evaluate_cfb_gbm_gtv_domain_shift,
    evaluate_segmentation_nifti,
)
from ml.segmentation.splits import assert_zero_subject_leakage
from ml.segmentation.tar_packager import (
    extract_and_verify_tar_shards,
    package_directory_to_tar_shards,
)


def _save_nii(path: Path, arr: np.ndarray, affine: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(arr, affine), str(path))
    return path


def test_zero_subject_leakage_guard() -> None:
    assert_zero_subject_leakage({"S1", "S2"}, {"S3"}, {"S4", "S5"})
    with pytest.raises(ValueError, match="DATA LEAKAGE"):
        assert_zero_subject_leakage({"S1", "S2"}, {"S3"}, {"S2", "S5"})
    with pytest.raises(ValueError, match="DATA LEAKAGE"):
        assert_zero_subject_leakage({"S1", "S2"}, {"S2"}, {"S5"})


def test_dataset501_blocks_adc_channel_per_adr004(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ADR-004"):
        build_dataset501_glioma(
            raw_ucsf_root=tmp_path,
            output_root=tmp_path / "out",
            train_case_codes=[],
            test_case_codes=[],
            channels=("T1", "T1ce", "T2", "ADC"),
        )


def test_label_remapping_roundtrip_and_affine_guard(tmp_path: Path) -> None:
    affine = np.diag([1.0, 1.0, 1.0, 1.0])
    ref_img = _save_nii(tmp_path / "ref_t1.nii.gz", np.ones((16, 16, 16), dtype=np.float32), affine)
    ucsf_mask = np.zeros((16, 16, 16), dtype=np.uint8)
    ucsf_mask[3:12, 3:12, 3:12] = 2
    ucsf_mask[5:10, 5:10, 5:10] = 4
    ucsf_mask[6:8, 6:8, 6:8] = 1
    src_mask = _save_nii(tmp_path / "ucsf_mask.nii.gz", ucsf_mask, affine)

    nnunet_mask = tmp_path / "nnunet_mask.nii.gz"
    mapped_labels = remap_ucsf_to_nnunet_labels(src_mask, nnunet_mask)
    assert mapped_labels == [0, 1, 2, 3]

    restored_path = tmp_path / "restored_pred.nii.gz"
    res = remap_nnunet_to_ucsf_labels(nnunet_mask, ref_img, restored_path)
    assert res["labels_found"] == [0, 1, 2, 4]
    assert res["affine_verified_against_reference"] is True
    assert np.array_equal(np.asarray(nib.load(str(restored_path)).dataobj), ucsf_mask)

    # Shifted affine MUST be rejected before postprocessing succeeds
    bad_affine = affine.copy()
    bad_affine[0, 3] = 4.0
    shifted_pred = _save_nii(tmp_path / "shifted_pred.nii.gz", np.asarray(nib.load(str(nnunet_mask)).dataobj), bad_affine)
    with pytest.raises(GeometryMismatchError):
        remap_nnunet_to_ucsf_labels(shifted_pred, ref_img, tmp_path / "should_fail.nii.gz")


def test_tar_shard_packager_and_sha256_tamper_detection(tmp_path: Path) -> None:
    src = tmp_path / "Dataset501_Glioma"
    (src / "imagesTr").mkdir(parents=True)
    for i in range(4):
        (src / "imagesTr" / f"case_{i}.nii.gz").write_bytes(bytes([i + 1]) * 4000)

    tar_out = tmp_path / "shards"
    manifest = package_directory_to_tar_shards(
        src, tar_out, archive_prefix="DS501_test", max_shard_bytes=9000
    )
    assert manifest["total_shard_count"] == 2
    assert manifest["total_files"] == 4

    manifest_path = tar_out / "DS501_test_tar_manifest.json"
    extracted = extract_and_verify_tar_shards(manifest_path, tmp_path / "extracted")
    assert (extracted / "imagesTr" / "case_3.nii.gz").read_bytes() == bytes([4]) * 4000

    # Tamper with shard 1 -> SHA-256 mismatch must fail extraction
    shard1 = tar_out / manifest["shards"][0]["shard_name"]
    shard1.write_bytes(shard1.read_bytes() + b"corrupt")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        extract_and_verify_tar_shards(manifest_path, tmp_path / "extracted_bad")


def test_physical_spacing_3d_metrics_and_cfb_domain_shift(tmp_path: Path) -> None:
    # Anisotropic 1.0 x 1.0 x 2.0 mm spacing so physical HD95 in mm differs from voxel shift!
    affine = np.diag([1.0, 1.0, 2.0, 1.0])
    ref = np.zeros((24, 24, 20), dtype=np.uint8)
    ref[4:16, 4:16, 4:14] = 2  # ED
    ref[6:14, 6:14, 6:12] = 4  # ET
    ref[8:11, 8:11, 7:10] = 1  # NCR

    # Shift prediction by 1 voxel along Z (= 2.0 mm physical spacing!)
    pred = np.roll(ref, shift=1, axis=2)
    ref_p = _save_nii(tmp_path / "ref.nii.gz", ref, affine)
    pred_p = _save_nii(tmp_path / "pred.nii.gz", pred, affine)

    res = evaluate_segmentation_nifti(pred_p, ref_p)
    assert res["geometry_verified"] is True
    assert res["spacing_mm"] == [1.0, 1.0, 2.0]
    for comp in ("WT", "TC", "ET", "NCR_NET", "ED"):
        m = res["compartments"][comp]
        assert 0.5 < m["dice"] < 1.0
        assert 0.3 < m["iou"] < 1.0
        # 1 voxel along Z = 2.0 mm physical distance -> HD95 must be ~2.0 mm
        assert m["hd95_mm"] == pytest.approx(2.0, abs=0.05)
        assert m["surface_dice_2mm"] == pytest.approx(1.0, abs=0.05)

    # CFB-GBM GTV domain-shift check (binary GTV vs predicted TC)
    gtv = ((ref == 1) | (ref == 4)).astype(np.uint8)
    gtv_p = _save_nii(tmp_path / "cfb_gtv.nii.gz", gtv, affine)
    ds_eval = evaluate_cfb_gbm_gtv_domain_shift(pred_p, gtv_p, compare_compartment="TC")
    assert ds_eval["evaluation_type"] == "cfb_gbm_domain_shift"
    assert ds_eval["metrics"]["dice"] == res["compartments"]["TC"]["dice"]
