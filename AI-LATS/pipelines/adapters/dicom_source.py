"""DICOM and DICOM-RT Source Adapter (for Burdenko, DICOM cohorts & future Stage-2 ORCI).

Design rules (Phase 3):
- Kept strictly separate from the NIfTI-direct adapter (`ucsf_pdgm_nifti.py`).
- Inspects DICOM headers via `pydicom` to catalog MR, CT, RTSTRUCT (individual OAR ROI names),
  RTDOSE (`DoseGridScaling`, `DoseUnits`, `FrameOfReferenceUID`), and RTPLAN (beam/fraction info).
- Wraps optional `dcm2niix` conversion and records exact converter version & command arguments
  in provenance metadata so every DICOM-to-NIfTI transform is auditable.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pydicom
from pydicom.errors import InvalidDicomError


@dataclass(frozen=True)
class DicomSeriesSummary:
    series_instance_uid: str
    modality: str
    series_description: str
    frame_of_reference_uid: str | None
    study_instance_uid: str | None
    patient_id: str | None
    instance_count: int
    file_paths: tuple[Path, ...]
    extra_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DicomConversionResult:
    series_instance_uid: str
    modality: str
    converter_name: str
    converter_version: str
    command: list[str]
    output_nifti_paths: tuple[Path, ...]


def detect_dcm2niix_version(executable: str = "dcm2niix") -> tuple[str | None, str | None]:
    """Return (resolved_path, version_string) for dcm2niix if installed on PATH."""
    resolved = shutil.which(executable)
    if resolved is None:
        return None, None
    proc = subprocess.run(
        [resolved, "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    out = (proc.stdout or proc.stderr or "").strip().splitlines()
    return resolved, (out[0] if out else "unknown")


class DicomSourceAdapter:
    """Inspects DICOM + DICOM-RT directories and converts imaging series with provenance."""

    source_format = "dicom"

    def inspect_directory(self, dicom_root: Path) -> dict[str, DicomSeriesSummary]:
        """Recursively scan `dicom_root` and group DICOM instances by SeriesInstanceUID."""
        if not dicom_root.is_dir():
            raise FileNotFoundError(f"DICOM directory does not exist: {dicom_root}")

        grouped: dict[str, list[tuple[Path, pydicom.Dataset]]] = {}
        for path in sorted(dicom_root.rglob("*")):
            if not path.is_file():
                continue
            try:
                ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=False)
            except (InvalidDicomError, OSError):
                continue
            series_uid = str(getattr(ds, "SeriesInstanceUID", "")).strip()
            if not series_uid:
                continue
            grouped.setdefault(series_uid, []).append((path, ds))

        summaries: dict[str, DicomSeriesSummary] = {}
        for series_uid, items in grouped.items():
            paths = tuple(p for p, _ in items)
            ds0 = items[0][1]
            modality = str(getattr(ds0, "Modality", "UNKNOWN")).strip().upper()
            desc = str(getattr(ds0, "SeriesDescription", "")).strip()
            frame_uid = str(getattr(ds0, "FrameOfReferenceUID", "")).strip() or None
            study_uid = str(getattr(ds0, "StudyInstanceUID", "")).strip() or None
            patient_id = str(getattr(ds0, "PatientID", "")).strip() or None

            extra: dict[str, Any] = {
                "pydicom_version": pydicom.__version__,
                "sop_class_uid": str(getattr(ds0, "SOPClassUID", "")),
                "manufacturer": str(getattr(ds0, "Manufacturer", "")),
                "manufacturer_model": str(getattr(ds0, "ManufacturerModelName", "")),
            }

            if modality == "RTSTRUCT":
                roi_names: list[str] = []
                for roi in getattr(ds0, "StructureSetROISequence", []):
                    name = str(getattr(roi, "ROIName", "")).strip()
                    if name:
                        roi_names.append(name)
                extra["roi_names"] = roi_names
                extra["roi_count"] = len(roi_names)
            elif modality == "RTDOSE":
                extra["dose_units"] = str(getattr(ds0, "DoseUnits", ""))
                extra["dose_type"] = str(getattr(ds0, "DoseType", ""))
                scaling = getattr(ds0, "DoseGridScaling", None)
                extra["dose_grid_scaling"] = float(scaling) if scaling is not None else None
            elif modality == "RTPLAN":
                beams = list(getattr(ds0, "BeamSequence", []))
                extra["beam_count"] = len(beams)
                extra["rt_plan_label"] = str(getattr(ds0, "RTPlanLabel", ""))
            elif modality in ("MR", "CT"):
                spacing = getattr(ds0, "PixelSpacing", None)
                thickness = getattr(ds0, "SliceThickness", None)
                if spacing is not None:
                    extra["pixel_spacing_mm"] = [float(x) for x in spacing]
                if thickness is not None:
                    extra["slice_thickness_mm"] = float(thickness)

            summaries[series_uid] = DicomSeriesSummary(
                series_instance_uid=series_uid,
                modality=modality,
                series_description=desc,
                frame_of_reference_uid=frame_uid,
                study_instance_uid=study_uid,
                patient_id=patient_id,
                instance_count=len(paths),
                file_paths=paths,
                extra_metadata=extra,
            )
        return summaries

    def convert_series_with_dcm2niix(
        self,
        series_dir: Path,
        output_dir: Path,
        *,
        series_instance_uid: str,
        modality: str,
        filename_prefix: str = "%p_%s",
        executable: str = "dcm2niix",
    ) -> DicomConversionResult:
        """Invoke `dcm2niix` on a DICOM series folder and record exact converter provenance."""
        resolved, version = detect_dcm2niix_version(executable)
        if resolved is None:
            raise RuntimeError(
                "dcm2niix binary not found on PATH. Install dcm2niix before converting raw DICOM series."
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        cmd = [resolved, "-z", "y", "-b", "y", "-f", filename_prefix, "-o", str(output_dir), str(series_dir)]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"dcm2niix failed (exit {proc.returncode}): {proc.stderr or proc.stdout}")
        niftis = tuple(sorted(output_dir.glob("*.nii.gz")))
        return DicomConversionResult(
            series_instance_uid=series_instance_uid,
            modality=modality,
            converter_name="dcm2niix",
            converter_version=version or "unknown",
            command=cmd,
            output_nifti_paths=niftis,
        )
