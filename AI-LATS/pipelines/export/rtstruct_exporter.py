"""DICOM RTSTRUCT Exporter for Independent 3-Plane Verification in 3D Slicer + SlicerRT (Phase 7).

Coordinate System Contract:
- NIfTI 4x4 affine maps voxel indices (i, j, k) -> physical RAS (Right, Anterior, Superior) in mm.
- DICOM RTSTRUCT `ContourData` requires physical LPS (Left, Posterior, Superior) in mm:
      x_LPS = -x_RAS,  y_LPS = -y_RAS,  z_LPS = +z_RAS.
- Every contour is extracted slice-by-slice along the axial K axis via `skimage.measure.find_contours`
  and stored as a `CLOSED_PLANAR` polygon referencing the Frame of Reference UID so 3D Slicer +
  SlicerRT renders exact 3-plane overlays against the planning CT and matRad physical dose grid.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
import pydicom
from pydicom.dataset import Dataset as DicomDataset
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, PYDICOM_IMPLEMENTATION_UID, generate_uid
from skimage.measure import find_contours

from ailats_core.geometry.image_geometry import assert_same_physical_space
from ailats_core.storage.artifact_store import sha256_file
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry

RTSTRUCT_SOP_CLASS_UID = "1.2.840.10008.5.1.4.1.1.481.3"
CT_IMAGE_STORAGE_SOP_CLASS_UID = "1.2.840.10008.5.1.4.1.1.2"


@dataclass(frozen=True)
class RtStructureInput:
    name: str
    mask_path: Path | None = None
    mask_array: np.ndarray | None = None
    interpreted_type: str = "PTV"  # EXTERNAL | PTV | CTV | GTV | ORGAN
    rgb_color: tuple[int, int, int] = (234, 88, 12)


@dataclass(frozen=True)
class RtStructExportResult:
    rtstruct_path: str
    rtstruct_sha256: str
    sop_instance_uid: str
    frame_of_reference_uid: str
    study_instance_uid: str
    series_instance_uid: str
    structure_summaries: list[dict[str, Any]]
    slicerrt_verification_notes: str


def _ijk_to_dicom_lps(ijk_coords: np.ndarray, affine_ras: np.ndarray) -> np.ndarray:
    """Convert N x 3 fractional voxel coordinates (i, j, k) to N x 3 DICOM physical LPS (mm)."""
    ones = np.ones((ijk_coords.shape[0], 1), dtype=np.float64)
    hom = np.hstack([ijk_coords.astype(np.float64), ones])
    ras = (hom @ affine_ras.T)[:, :3]
    lps = ras.copy()
    lps[:, 0] = -ras[:, 0]
    lps[:, 1] = -ras[:, 1]
    return lps


def export_masks_to_dicom_rtstruct(
    planning_ct_nifti_path: Path,
    structures: list[RtStructureInput],
    out_rtstruct_path: Path,
    *,
    patient_id: str,
    patient_name: str | None = None,
    study_description: str = "AI-LATS In-Silico Radiotherapy Research Simulation",
    series_description: str = "AI-LATS Candidate BTV & OAR RTSTRUCT (Not for Clinical Use)",
    frame_of_reference_uid: str | None = None,
    study_instance_uid: str | None = None,
    out_manifest_json_path: Path | None = None,
) -> RtStructExportResult:
    """Build a standards-compliant DICOM RTSTRUCT (.dcm) from CT-aligned 3D binary masks."""
    ct_geom, _, _ = extract_nifti_geometry(planning_ct_nifti_path)
    affine_ras = ct_geom.affine_array()
    nx, ny, nz = ct_geom.shape
    sx, sy, sz = ct_geom.spacing_mm
    voxel_vol_cc = float(sx * sy * sz) / 1000.0

    for_uid = frame_of_reference_uid or generate_uid()
    study_uid = study_instance_uid or generate_uid()
    series_uid = generate_uid()
    sop_uid = generate_uid()
    ct_series_uid = generate_uid()
    slice_sop_uids = [generate_uid() for _ in range(nz)]

    now = dt.datetime.now(dt.timezone.utc)
    date_str = now.strftime("%Y%m%d")
    time_str = now.strftime("%H%M%S")

    file_meta = FileMetaDataset()
    file_meta.MediaStorageSOPClassUID = RTSTRUCT_SOP_CLASS_UID
    file_meta.MediaStorageSOPInstanceUID = sop_uid
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    file_meta.ImplementationClassUID = PYDICOM_IMPLEMENTATION_UID

    ds = FileDataset(str(out_rtstruct_path), {}, file_meta=file_meta, preamble=b"\0" * 128)
    ds.SOPClassUID = RTSTRUCT_SOP_CLASS_UID
    ds.SOPInstanceUID = sop_uid
    ds.Modality = "RTSTRUCT"
    ds.PatientID = patient_id
    ds.PatientName = patient_name or patient_id
    ds.PatientBirthDate = ""
    ds.PatientSex = ""
    ds.StudyInstanceUID = study_uid
    ds.SeriesInstanceUID = series_uid
    ds.StudyID = "AILATS01"
    ds.SeriesNumber = 1
    ds.InstanceNumber = 1
    ds.StudyDate = date_str
    ds.StudyTime = time_str
    ds.StudyDescription = study_description
    ds.SeriesDescription = series_description
    ds.Manufacturer = "AI-LATS Research Prototype (Not for Clinical Delivery)"
    ds.StructureSetLabel = "AILATS_E04_BTV"
    ds.StructureSetName = "AI-LATS Candidate Low-ADC BTV & Structures"
    ds.StructureSetDate = date_str
    ds.StructureSetTime = time_str

    # Referenced Frame of Reference Sequence (links slices for 3D Slicer / SlicerRT)
    ref_img_seq = Sequence()
    for k in range(nz):
        item = DicomDataset()
        item.ReferencedSOPClassUID = CT_IMAGE_STORAGE_SOP_CLASS_UID
        item.ReferencedSOPInstanceUID = slice_sop_uids[k]
        ref_img_seq.append(item)

    ref_series = DicomDataset()
    ref_series.SeriesInstanceUID = ct_series_uid
    ref_series.ContourImageSequence = ref_img_seq

    ref_study = DicomDataset()
    ref_study.ReferencedSOPClassUID = "1.2.840.10008.3.1.2.3.1"
    ref_study.ReferencedSOPInstanceUID = study_uid
    ref_study.RTReferencedSeriesSequence = Sequence([ref_series])

    ref_for = DicomDataset()
    ref_for.FrameOfReferenceUID = for_uid
    ref_for.RTReferencedStudySequence = Sequence([ref_study])
    ds.ReferencedFrameOfReferenceSequence = Sequence([ref_for])

    ss_roi_seq = Sequence()
    roi_contour_seq = Sequence()
    rt_obs_seq = Sequence()
    summaries: list[dict[str, Any]] = []

    for roi_num, spec in enumerate(structures, start=1):
        if spec.mask_array is not None:
            mask_arr = (spec.mask_array > 0).astype(np.uint8)
            if mask_arr.shape != ct_geom.shape:
                raise ValueError(
                    f"Structure '{spec.name}' shape {mask_arr.shape} != CT shape {ct_geom.shape}"
                )
        elif spec.mask_path is not None:
            m_geom, _, _ = extract_nifti_geometry(spec.mask_path)
            assert_same_physical_space(ct_geom, m_geom)
            mask_arr = (np.asanyarray(nib.load(str(spec.mask_path)).dataobj) > 0).astype(np.uint8)
        else:
            raise ValueError(f"Structure '{spec.name}' requires either mask_path or mask_array")

        voxels = int(np.count_nonzero(mask_arr))
        vol_cc = round(voxels * voxel_vol_cc, 4)

        ss_item = DicomDataset()
        ss_item.ROINumber = roi_num
        ss_item.ReferencedFrameOfReferenceUID = for_uid
        ss_item.ROIName = spec.name[:64]
        ss_item.ROIGenerationAlgorithm = "AUTOMATIC"
        ss_roi_seq.append(ss_item)

        contour_seq = Sequence()
        slices_with_contours = 0
        for k in range(nz):
            sl = mask_arr[:, :, k]
            if not np.any(sl):
                continue
            # Pad by 1 pixel so contours touching slice borders stay closed
            padded = np.pad(sl.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)
            contours = find_contours(padded, level=0.5)
            if not contours:
                continue
            slices_with_contours += 1
            for poly in contours:
                if poly.shape[0] < 3:
                    continue
                # poly columns are (i_padded, j_padded) -> subtract 1 for exact voxel coordinates
                ijk = np.column_stack(
                    [poly[:, 0] - 1.0, poly[:, 1] - 1.0, np.full(poly.shape[0], float(k))]
                )
                lps = _ijk_to_dicom_lps(ijk, affine_ras)
                flat = [round(float(v), 3) for v in lps.ravel().tolist()]

                c_item = DicomDataset()
                c_img = DicomDataset()
                c_img.ReferencedSOPClassUID = CT_IMAGE_STORAGE_SOP_CLASS_UID
                c_img.ReferencedSOPInstanceUID = slice_sop_uids[k]
                c_item.ContourImageSequence = Sequence([c_img])
                c_item.ContourGeometricType = "CLOSED_PLANAR"
                c_item.NumberOfContourPoints = int(lps.shape[0])
                c_item.ContourData = flat
                contour_seq.append(c_item)

        rc_item = DicomDataset()
        rc_item.ReferencedROINumber = roi_num
        rc_item.ROIDisplayColor = [int(c) for c in spec.rgb_color]
        rc_item.ContourSequence = contour_seq
        roi_contour_seq.append(rc_item)

        obs_item = DicomDataset()
        obs_item.ObservationNumber = roi_num
        obs_item.ReferencedROINumber = roi_num
        obs_item.ROIObservationLabel = spec.name[:16]
        obs_item.RTROIInterpretedType = spec.interpreted_type
        obs_item.ROIInterpreter = "AI-LATS"
        rt_obs_seq.append(obs_item)

        summaries.append(
            {
                "roi_number": roi_num,
                "name": spec.name,
                "interpreted_type": spec.interpreted_type,
                "voxel_count": voxels,
                "volume_cm3": vol_cc,
                "slices_with_contours": slices_with_contours,
                "polygon_count": len(contour_seq),
            }
        )

    ds.StructureSetROISequence = ss_roi_seq
    ds.ROIContourSequence = roi_contour_seq
    ds.RTROIObservationsSequence = rt_obs_seq

    out_rtstruct_path.parent.mkdir(parents=True, exist_ok=True)
    pydicom.dcmwrite(str(out_rtstruct_path), ds, enforce_file_format=True)

    result = RtStructExportResult(
        rtstruct_path=str(out_rtstruct_path),
        rtstruct_sha256=sha256_file(out_rtstruct_path),
        sop_instance_uid=str(sop_uid),
        frame_of_reference_uid=str(for_uid),
        study_instance_uid=str(study_uid),
        series_instance_uid=str(series_uid),
        structure_summaries=summaries,
        slicerrt_verification_notes=(
            "Load planning CT + exported RTSTRUCT + matRad physical dose grid (Gy) in "
            "3D Slicer + SlicerRT to independently verify 3-plane LPS alignment."
        ),
    )
    if out_manifest_json_path is not None:
        out_manifest_json_path.parent.mkdir(parents=True, exist_ok=True)
        out_manifest_json_path.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
    return result
