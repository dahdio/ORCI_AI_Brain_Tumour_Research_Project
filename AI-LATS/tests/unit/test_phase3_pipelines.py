"""Unit tests for Phase 3 pipelines: ID normalization, adapters, geometry QC, registration, dual-ADC & phantom."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np
import pydicom
from pydicom.dataset import Dataset as DcmDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid
import pytest

from pipelines.adapters.dicom_source import DicomSourceAdapter
from pipelines.adapters.ucsf_pdgm_nifti import UcsfPdgmNiftiAdapter
from pipelines.preprocessing.adc_calibration import (
    CALIBRATED_HEADER_MARKER,
    NORMALIZED_HEADER_MARKER,
    AdcCalibrationError,
    calibrate_adc_dual,
)
from pipelines.preprocessing.geometry_qc import inspect_discrete_mask, run_case_geometry_qc
from pipelines.preprocessing.phantom import generate_asymmetric_geometric_phantom
from pipelines.preprocessing.registration import (
    resample_discrete_mask_to_reference,
    resample_intensity_to_reference,
)
from pipelines.tcia.storage_sizing import CaseStorageMeasurement, compute_storage_forecast
from pipelines.tcia.ucsf_pdgm_cohort import normalize_ucsf_pdgm_id


def _write_nifti(path: Path, data: np.ndarray, affine: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(data, affine), str(path))
    return path


def test_ucsf_pdgm_id_normalization() -> None:
    assert normalize_ucsf_pdgm_id("UCSF-PDGM-004") == "UCSF-PDGM-0004"
    assert normalize_ucsf_pdgm_id("UCSF-PDGM-0004") == "UCSF-PDGM-0004"
    assert normalize_ucsf_pdgm_id("UCSF-PDGM-0429_FU003d") == "UCSF-PDGM-0429_FU003d"
    assert normalize_ucsf_pdgm_id("UCSF-PDGM-42") == "UCSF-PDGM-0042"


def test_asymmetric_phantom_generation_and_ras_orientation(tmp_path: Path) -> None:
    bundle = generate_asymmetric_geometric_phantom(tmp_path / "phantom")
    assert bundle.t1ce_path.is_file()
    assert bundle.flair_path.is_file()
    assert bundle.adc_raw_path.is_file()
    assert bundle.mask_path.is_file()
    assert bundle.metadata["orientation_code"] == "RAS"

    t1ce_img = nib.load(str(bundle.t1ce_path))
    arr = np.asarray(t1ce_img.dataobj)
    # Verify strict left-right asymmetry (left half != flipped right half)
    assert not np.allclose(arr[:64, :, :], arr[64:, :, :][::-1, :, :])

    labels, fg, issues = inspect_discrete_mask(bundle.mask_path)
    assert issues == []
    assert labels == [0, 1, 2, 4]
    assert fg > 1000


def test_dual_adc_calibration_applied_once_and_guards_double_scaling(tmp_path: Path) -> None:
    phantom = generate_asymmetric_geometric_phantom(tmp_path / "phantom")
    cal_path = tmp_path / "adc_cal.nii.gz"
    norm_path = tmp_path / "adc_norm.nii.gz"

    # Scale factor 1e-6 converts raw ~950 -> ~0.00095 mm^2/s
    res = calibrate_adc_dual(
        phantom.adc_raw_path,
        cal_path,
        scale_factor=1e-6,
        normalized_out_path=norm_path,
    )
    assert res.adc_unit == "mm2/s"
    assert res.finite_voxel_fraction == 1.0
    assert 0.0007 <= res.qc_summary["median_mm2s"] <= 0.0012
    assert cal_path.is_file() and norm_path.is_file()

    # Check distinct header markers
    cal_descrip = bytes(nib.load(str(cal_path)).header["descrip"]).decode("ascii", errors="ignore")
    norm_descrip = bytes(nib.load(str(norm_path)).header["descrip"]).decode("ascii", errors="ignore")
    assert CALIBRATED_HEADER_MARKER in cal_descrip
    assert NORMALIZED_HEADER_MARKER in norm_descrip

    # Guard 1: Refuses double calibration of an already-calibrated ADC volume
    with pytest.raises(AdcCalibrationError) as exc_double:
        calibrate_adc_dual(cal_path, tmp_path / "double.nii.gz", scale_factor=1e-6)
    assert exc_double.value.reason_code == "DOUBLE_CALIBRATION_BLOCKED"

    # Guard 2: Refuses using ML-normalized copy as calibration input
    with pytest.raises(AdcCalibrationError) as exc_norm:
        calibrate_adc_dual(norm_path, tmp_path / "from_norm.nii.gz", scale_factor=1.0)
    assert exc_norm.value.reason_code == "NORMALIZED_ADC_INPUT_BLOCKED"

    # Guard 3: Refuses wrong scale factor producing implausible physical range (1.0 on 10^-6 raw -> median 950 mm^2/s!)
    with pytest.raises(AdcCalibrationError) as exc_range:
        calibrate_adc_dual(phantom.adc_raw_path, tmp_path / "bad_range.nii.gz", scale_factor=1.0)
    assert exc_range.value.reason_code == "IMPLAUSIBLE_ADC_RANGE"

    # Guard 4: Missing scale factor rejected cleanly
    with pytest.raises(AdcCalibrationError) as exc_missing:
        calibrate_adc_dual(phantom.adc_raw_path, tmp_path / "missing_sf.nii.gz", scale_factor=None)
    assert exc_missing.value.reason_code == "MISSING_ADC_SCALE"


def test_geometry_qc_rejects_missing_channel_and_affine_mismatch_without_zero_fill(tmp_path: Path) -> None:
    case_dir = tmp_path / "UCSF-PDGM-9999"
    affine = np.eye(4, dtype=np.float64)
    vol = np.ones((16, 16, 16), dtype=np.float32) * 100.0
    mask = np.zeros((16, 16, 16), dtype=np.int16)
    mask[4:10, 4:10, 4:10] = 4

    # Missing FLAIR -> MISSING_REQUIRED_CHANNEL (never zero-fill)
    _write_nifti(case_dir / "UCSF-PDGM-9999_T1.nii.gz", vol, affine)
    _write_nifti(case_dir / "UCSF-PDGM-9999_T1c.nii.gz", vol, affine)
    _write_nifti(case_dir / "UCSF-PDGM-9999_T2.nii.gz", vol, affine)
    _write_nifti(case_dir / "UCSF-PDGM-9999_tumor_segmentation.nii.gz", mask, affine)

    adapter = UcsfPdgmNiftiAdapter()
    bundle_missing = adapter.inspect_case_directory("UCSF-PDGM-9999", case_dir, require_adc=False)
    qc_missing = run_case_geometry_qc(bundle_missing, require_adc=False)
    assert not qc_missing.passed
    assert qc_missing.exclusion_reason_code == "MISSING_REQUIRED_CHANNEL"

    # Add FLAIR with shifted affine -> AFFINE_MISMATCH
    bad_affine = affine.copy()
    bad_affine[0, 3] = 5.0
    _write_nifti(case_dir / "UCSF-PDGM-9999_FLAIR.nii.gz", vol, bad_affine)
    bundle_bad = adapter.inspect_case_directory("UCSF-PDGM-9999", case_dir, require_adc=False)
    qc_bad = run_case_geometry_qc(bundle_bad, require_adc=False)
    assert not qc_bad.passed
    assert qc_bad.exclusion_reason_code == "AFFINE_MISMATCH"


def test_simpleitk_resampling_preserves_discrete_mask_labels_strictly(tmp_path: Path) -> None:
    ref_affine = np.diag([1.0, 1.0, 1.0, 1.0])
    mov_affine = np.diag([2.0, 2.0, 2.0, 1.0])

    ref_vol = np.ones((32, 32, 32), dtype=np.float32)
    mov_vol = np.random.default_rng(42).uniform(50.0, 200.0, size=(16, 16, 16)).astype(np.float32)
    mov_mask = np.zeros((16, 16, 16), dtype=np.int16)
    mov_mask[3:12, 3:12, 3:12] = 2
    mov_mask[5:10, 5:10, 5:10] = 4  # Deliberately skip label 3 so linear interpolation would invent 3!

    ref_p = _write_nifti(tmp_path / "ref.nii.gz", ref_vol, ref_affine)
    mov_p = _write_nifti(tmp_path / "mov.nii.gz", mov_vol, mov_affine)
    mask_p = _write_nifti(tmp_path / "mask.nii.gz", mov_mask, mov_affine)

    out_img = tmp_path / "resampled_img.nii.gz"
    out_mask = tmp_path / "resampled_mask.nii.gz"

    img_meta = resample_intensity_to_reference(mov_p, ref_p, out_img, interpolator="linear")
    mask_meta = resample_discrete_mask_to_reference(mask_p, ref_p, out_mask)

    assert img_meta.interpolator == "linear"
    assert mask_meta.interpolator == "nearest_neighbor"
    assert mask_meta.is_discrete_mask is True

    # Crucial check: label 3 MUST NOT have been invented between 2 and 4
    resampled_labels = sorted(int(v) for v in np.unique(nib.load(str(out_mask)).dataobj))
    assert set(resampled_labels).issubset({0, 2, 4})
    assert 3 not in resampled_labels


def test_dicom_source_adapter_inspects_mr_and_rtstruct_metadata(tmp_path: Path) -> None:
    dcm_dir = tmp_path / "dicom_study"
    dcm_dir.mkdir()
    frame_uid = generate_uid()
    study_uid = generate_uid()

    # Create minimal valid DICOM MR slice
    mr_meta = FileMetaDataset()
    mr_meta.MediaStorageSOPClassUID = pydicom.uid.MRImageStorage
    mr_meta.MediaStorageSOPInstanceUID = generate_uid()
    mr_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    mr = DcmDataset()
    mr.file_meta = mr_meta
    mr.PatientID = "BURDENKO-TEST-01"
    mr.Modality = "MR"
    mr.StudyInstanceUID = study_uid
    mr.SeriesInstanceUID = generate_uid()
    mr.SeriesDescription = "AX T1+C"
    mr.FrameOfReferenceUID = frame_uid
    mr.PixelSpacing = [1.0, 1.0]
    mr.SliceThickness = 1.0
    mr.save_as(str(dcm_dir / "mr_001.dcm"), enforce_file_format=True)

    # Create minimal valid DICOM RTSTRUCT with OAR ROI names
    rt_meta = FileMetaDataset()
    rt_meta.MediaStorageSOPClassUID = pydicom.uid.RTStructureSetStorage
    rt_meta.MediaStorageSOPInstanceUID = generate_uid()
    rt_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    rt = DcmDataset()
    rt.file_meta = rt_meta
    rt.PatientID = "BURDENKO-TEST-01"
    rt.Modality = "RTSTRUCT"
    rt.StudyInstanceUID = study_uid
    rt.SeriesInstanceUID = generate_uid()
    rt.SeriesDescription = "Brain OARs + GTV"
    rt.FrameOfReferenceUID = frame_uid
    roi1 = DcmDataset()
    roi1.ROIName = "Brainstem"
    roi2 = DcmDataset()
    roi2.ROIName = "OpticChiasm"
    rt.StructureSetROISequence = [roi1, roi2]
    rt.save_as(str(dcm_dir / "rtstruct.dcm"), enforce_file_format=True)

    adapter = DicomSourceAdapter()
    summaries = adapter.inspect_directory(dcm_dir)
    assert len(summaries) == 2
    by_mod = {s.modality: s for s in summaries.values()}
    assert "MR" in by_mod and "RTSTRUCT" in by_mod
    assert by_mod["RTSTRUCT"].extra_metadata["roi_names"] == ["Brainstem", "OpticChiasm"]
    assert by_mod["MR"].frame_of_reference_uid == frame_uid


def test_empirical_storage_forecast_math() -> None:
    samples = [
        CaseStorageMeasurement(
            case_code=f"CASE-{i}",
            raw_bytes=12 * 1024 * 1024,
            processed_bytes=12 * 1024 * 1024,
            calibrated_adc_bytes=3 * 1024 * 1024,
            normalized_adc_bytes=3 * 1024 * 1024,
            n_voxels=240 * 240 * 155,
        )
        for i in range(10)
    ]
    forecast = compute_storage_forecast(samples, full_gbm_cohort_size=368, e04a_cfb_cohort_size=93)
    assert forecast["pilot_case_count"] == 10
    assert forecast["full_cohort_drive_forecast_gb"]["total_projected_google_drive_gb"] > 10.0
    assert forecast["full_cohort_drive_forecast_gb"]["google_drive_5tb_utilization_pct"] < 5.0
