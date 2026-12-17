"""Dataset501_Glioma Builder for nnU-Net V2 & MONAI SegResNet.

Strict scientific & nnU-Net V2 rules:
- Exact 4-channel anatomical MRI contract:
    0000 = T1
    0001 = T1ce
    0002 = T2
    0003 = FLAIR
- ADC is HARD-BLOCKED from baseline supervised segmentation channels (ADR-004).
- Remaps UCSF-PDGM / BraTS discrete mask labels `{0, 1, 2, 4}` -> contiguous `{0, 1, 2, 3}`
  required by nnU-Net V2 `dataset.json`, and provides reversible `remap_nnunet_to_ucsf_labels`
  (`3 -> 4`) with strict 3D physical affine verification on inference outputs.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

from ailats_core.geometry.image_geometry import assert_same_physical_space
from ailats_core.provenance.checksums import sha256_file
from pipelines.adapters.ucsf_pdgm_nifti import UcsfPdgmNiftiAdapter, extract_nifti_geometry
from pipelines.preprocessing.geometry_qc import run_case_geometry_qc


DATASET_ID = 501
DATASET_NAME = "Dataset501_Glioma"

CHANNEL_CONTRACT: dict[str, str] = {
    "0": "T1",
    "1": "T1ce",
    "2": "T2",
    "3": "FLAIR",
}

NNUNET_LABELS: dict[str, int] = {
    "background": 0,
    "NCR_NET": 1,
    "ED": 2,
    "ET": 3,
}


@dataclass(frozen=True)
class Dataset501BuildSummary:
    dataset_dir: Path
    dataset_json_path: Path
    train_cases: list[str]
    test_cases: list[str]
    skipped_cases: dict[str, str]
    total_files: int
    total_bytes: int


def remap_ucsf_to_nnunet_labels(src_mask_path: Path, dst_mask_path: Path) -> list[int]:
    """Convert UCSF-PDGM discrete labels {0, 1, 2, 4} -> contiguous nnU-Net {0, 1, 2, 3}."""
    img = nib.load(str(src_mask_path))
    arr = np.rint(np.asanyarray(img.dataobj)).astype(np.uint8)
    unique_in = set(int(v) for v in np.unique(arr))
    if not unique_in.issubset({0, 1, 2, 3, 4}):
        raise ValueError(f"Unexpected input labels in {src_mask_path.name}: {sorted(unique_in)}")

    out = np.zeros_like(arr, dtype=np.uint8)
    out[arr == 1] = 1
    out[arr == 2] = 2
    out[arr == 4] = 3
    if 3 in unique_in and 4 not in unique_in:
        # Already contiguous {0,1,2,3}
        out[arr == 3] = 3

    hdr = img.header.copy()
    hdr.set_data_dtype(np.uint8)
    hdr["scl_slope"] = 1.0
    hdr["scl_inter"] = 0.0
    dst_mask_path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(out, img.affine, header=hdr), str(dst_mask_path))
    return sorted(int(v) for v in np.unique(out))


def remap_nnunet_to_ucsf_labels(
    pred_nnunet_path: Path,
    reference_image_path: Path,
    dst_ucsf_pred_path: Path,
) -> dict[str, Any]:
    """Postprocess nnU-Net prediction ({0,1,2,3} -> {0,1,2,4}) & assert exact source affine."""
    ref_geom, _, _ = extract_nifti_geometry(reference_image_path)
    pred_geom, _, _ = extract_nifti_geometry(pred_nnunet_path)
    assert_same_physical_space(ref_geom, pred_geom)

    pred_img = nib.load(str(pred_nnunet_path))
    arr = np.rint(np.asanyarray(pred_img.dataobj)).astype(np.uint8)
    out = np.zeros_like(arr, dtype=np.uint8)
    out[arr == 1] = 1
    out[arr == 2] = 2
    out[arr == 3] = 4
    out[arr == 4] = 4

    hdr = pred_img.header.copy()
    hdr.set_data_dtype(np.uint8)
    hdr["scl_slope"] = 1.0
    hdr["scl_inter"] = 0.0
    dst_ucsf_pred_path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(out, pred_img.affine, header=hdr), str(dst_ucsf_pred_path))

    return {
        "output_path": str(dst_ucsf_pred_path),
        "sha256": sha256_file(dst_ucsf_pred_path),
        "size_bytes": dst_ucsf_pred_path.stat().st_size,
        "labels_found": sorted(int(v) for v in np.unique(out)),
        "affine_verified_against_reference": True,
        "orientation_code": ref_geom.orientation_code,
    }


def build_dataset501_glioma(
    *,
    raw_ucsf_root: Path,
    output_root: Path,
    train_case_codes: list[str],
    test_case_codes: list[str],
    channels: tuple[str, ...] = ("T1", "T1ce", "T2", "FLAIR"),
) -> Dataset501BuildSummary:
    """Export geometry-verified UCSF-PDGM cases into nnU-Net V2 Dataset501_Glioma structure."""
    if any(ch.upper() == "ADC" for ch in channels):
        raise ValueError(
            "PROTOCOL VIOLATION (ADR-004): ADC must NEVER be included in baseline supervised segmentation channels"
        )
    if list(channels) != ["T1", "T1ce", "T2", "FLAIR"]:
        raise ValueError(f"Expected exact 4-channel contract ['T1','T1ce','T2','FLAIR'], got {channels}")

    ds_dir = output_root / DATASET_NAME
    images_tr = ds_dir / "imagesTr"
    labels_tr = ds_dir / "labelsTr"
    images_ts = ds_dir / "imagesTs"
    labels_ts = ds_dir / "labelsTs"
    for d in (images_tr, labels_tr, images_ts, labels_ts):
        d.mkdir(parents=True, exist_ok=True)

    adapter = UcsfPdgmNiftiAdapter()
    exported_train: list[str] = []
    exported_test: list[str] = []
    skipped: dict[str, str] = {}

    def _export_group(codes: list[str], img_dir: Path, lbl_dir: Path, target_list: list[str]) -> None:
        for cid in codes:
            case_dir = raw_ucsf_root / cid
            if not case_dir.is_dir():
                skipped[cid] = "RAW_DIRECTORY_MISSING"
                continue
            bundle = adapter.inspect_case_directory(cid, case_dir, require_adc=False, require_mask=True)
            qc = run_case_geometry_qc(bundle, require_adc=False, require_mask=True)
            if not qc.passed:
                skipped[cid] = qc.exclusion_reason_code or "QC_FAILED"
                continue

            for idx, mod in enumerate(channels):
                src = bundle.series[mod].file_path
                dst = img_dir / f"{cid}_{idx:04d}.nii.gz"
                shutil.copy2(src, dst)

            remap_ucsf_to_nnunet_labels(bundle.series["MASK"].file_path, lbl_dir / f"{cid}.nii.gz")
            target_list.append(cid)

    _export_group(train_case_codes, images_tr, labels_tr, exported_train)
    _export_group(test_case_codes, images_ts, labels_ts, exported_test)

    dataset_json = {
        "name": DATASET_NAME,
        "description": (
            "AI-LATS UCSF-PDGM v5 Adult IDH-wildtype Glioblastoma 4-channel anatomical MRI "
            "(T1, T1ce, T2, FLAIR; ADC strictly excluded). Labels remapped 4->3 for nnU-Net V2."
        ),
        "channel_names": CHANNEL_CONTRACT,
        "labels": NNUNET_LABELS,
        "numTraining": len(exported_train),
        "file_ending": ".nii.gz",
        "overwrite_image_reader_writer": "NibabelIOWithReorient",
        "ailats_provenance": {
            "adc_excluded": True,
            "source_label_mapping": {"0": 0, "1": 1, "2": 2, "4": 3},
            "inverse_label_mapping": {"0": 0, "1": 1, "2": 2, "3": 4},
            "train_cases": exported_train,
            "test_cases": exported_test,
        },
    }
    dataset_json_path = ds_dir / "dataset.json"
    dataset_json_path.write_text(json.dumps(dataset_json, indent=2), encoding="utf-8")

    all_files = [p for p in ds_dir.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in all_files)

    return Dataset501BuildSummary(
        dataset_dir=ds_dir,
        dataset_json_path=dataset_json_path,
        train_cases=exported_train,
        test_cases=exported_test,
        skipped_cases=skipped,
        total_files=len(all_files),
        total_bytes=total_bytes,
    )
