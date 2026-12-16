"""End-to-end Phase 3 pilot case ingestion: Adapter -> Geometry QC -> Dual-ADC -> PostgreSQL 19."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import (
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    Case,
    ImageFile,
    ImagingSeries,
    Segmentation,
)
from ailats_core.storage.artifact_store import LocalArtifactStore
from pipelines.adapters.ucsf_pdgm_nifti import UcsfPdgmNiftiAdapter
from pipelines.preprocessing.adc_calibration import AdcCalibrationError, calibrate_adc_dual
from pipelines.preprocessing.geometry_qc import CaseQcReport, run_case_geometry_qc
from pipelines.tcia.storage_sizing import CaseStorageMeasurement


@dataclass(frozen=True)
class PilotCaseIngestOutcome:
    case_code: str
    qc_passed: bool
    segmentation_ready: bool
    adc_ready: bool
    exclusion_reason_code: str | None
    storage_measurement: CaseStorageMeasurement | None
    qc_report: CaseQcReport
    adc_qc_summary: dict[str, Any] | None = None


def ingest_nifti_case_into_postgres(
    session: Session,
    *,
    case: Case,
    case_dir: Path,
    local_store: LocalArtifactStore,
    adc_scale_factor: float | None,
    adc_scale_source_artifact_id: uuid.UUID | None = None,
    require_adc: bool = True,
    require_mask: bool = True,
    storage_provider: str = "local_cache",
    drive_file_id_map: dict[str, str] | None = None,
) -> PilotCaseIngestOutcome:
    """Ingest one NIfTI case: verify geometry, calibrate dual ADC, persist full lineage."""
    adapter = UcsfPdgmNiftiAdapter()
    bundle = adapter.inspect_case_directory(
        case.case_code,
        case_dir,
        require_adc=require_adc,
        require_mask=require_mask,
    )
    qc_report = run_case_geometry_qc(
        bundle,
        require_adc=require_adc,
        require_mask=require_mask,
    )

    # Register every discovered raw series & file in PostgreSQL even if QC fails (full auditability)
    raw_bytes_total = 0
    modality_artifacts: dict[str, Artifact] = {}
    drive_ids = drive_file_id_map or {}

    for modality, rec in bundle.series.items():
        raw_bytes_total += rec.size_bytes
        skey = f"AI-LATS/datasets/UCSF-PDGM/raw/{case.case_code}/{rec.file_path.name}"
        existing_art = session.scalar(
            select(Artifact).where(Artifact.case_id == case.id, Artifact.storage_key == skey)
        )
        if existing_art is None:
            # Stage immutable copy in local store if not already present
            dest_path = local_store.resolve_safe_path(skey)
            if not dest_path.exists():
                local_store.copy_immutable_file(rec.file_path, skey)
            existing_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type=f"mri_{modality.lower()}" if modality != "MASK" else "reference_tumour_mask",
                purpose="scientific_source",
                storage_provider=storage_provider,
                storage_key=skey,
                external_file_id=drive_ids.get(rec.file_path.name),
                sha256=rec.sha256,
                size_bytes=rec.size_bytes,
                mime_type="application/gzip",
                is_immutable=True,
                metadata_jsonb={
                    "modality": modality,
                    "source_filename": rec.file_path.name,
                    "header_metadata": rec.header_metadata,
                },
            )
            session.add(existing_art)
            session.flush()
        modality_artifacts[modality] = existing_art

        db_modality = modality if modality in ("T1", "T1ce", "T2", "FLAIR", "DWI", "ADC", "CT", "MASK") else "MASK"
        existing_series = session.scalar(
            select(ImagingSeries).where(
                ImagingSeries.case_id == case.id,
                ImagingSeries.modality == db_modality,
                ImagingSeries.series_description == rec.file_path.name,
            )
        )
        if existing_series is None:
            existing_series = ImagingSeries(
                case_id=case.id,
                modality=db_modality,
                series_description=rec.file_path.name,
                source_format="nifti",
                scanner_metadata_jsonb=rec.header_metadata,
                qc_status="passed" if qc_report.channel_checks.get(modality, {}).get("aligned") else "failed",
            )
            session.add(existing_series)
            session.flush()

            session.add(
                ImageFile(
                    case_id=case.id,
                    series_id=existing_series.id,
                    artifact_id=existing_art.id,
                    shape_jsonb=list(rec.geometry.shape),
                    spacing_mm_jsonb=list(rec.geometry.spacing_mm),
                    orientation_code=rec.geometry.orientation_code,
                    affine_4x4_jsonb=[list(row) for row in rec.geometry.affine_4x4],
                    physical_units=rec.geometry.physical_units,
                    dtype=rec.dtype,
                    qc_status=existing_series.qc_status,
                )
            )

    # Register dataset reference segmentation mask if valid
    if "MASK" in modality_artifacts and qc_report.segmentation_ready:
        mask_art = modality_artifacts["MASK"]
        existing_seg = session.scalar(
            select(Segmentation).where(
                Segmentation.case_id == case.id,
                Segmentation.artifact_id == mask_art.id,
            )
        )
        if existing_seg is None:
            session.add(
                Segmentation(
                    case_id=case.id,
                    artifact_id=mask_art.id,
                    source_type="dataset_reference",
                    label_dictionary_jsonb={
                        "0": "background",
                        "1": "NCR/NET",
                        "2": "ED",
                        "4": "ET",
                    },
                    review_status="approved",
                    version_number=1,
                )
            )

    # Route failed geometry QC cases to PostgreSQL QC exclusion logs (never zero-fill)
    if not qc_report.passed:
        case.segmentation_ready = qc_report.segmentation_ready
        case.adc_ready = False
        case.cohort_inclusion_status = "excluded"
        case.exclusion_reason_code = qc_report.exclusion_reason_code
        case.metadata_jsonb = {
            **case.metadata_jsonb,
            "phase3_qc": {
                "passed": False,
                "exclusion_reason_code": qc_report.exclusion_reason_code,
                "issues": qc_report.issues,
                "channel_checks": qc_report.channel_checks,
            },
        }
        session.commit()
        return PilotCaseIngestOutcome(
            case_code=case.case_code,
            qc_passed=False,
            segmentation_ready=qc_report.segmentation_ready,
            adc_ready=False,
            exclusion_reason_code=qc_report.exclusion_reason_code,
            storage_measurement=None,
            qc_report=qc_report,
        )

    # Dual-ADC Calibration (if ADC channel present)
    cal_bytes = 0
    norm_bytes = 0
    adc_ready = False
    adc_qc_summary: dict[str, Any] | None = None
    exclusion_code: str | None = None

    if "ADC" in bundle.series and "ADC" in modality_artifacts:
        cal_key = f"AI-LATS/processed/calibrated_adc/{case.case_code}/{case.case_code}_adc_calibrated_mm2s.nii.gz"
        norm_key = f"AI-LATS/processed/preprocessing/{case.case_code}/{case.case_code}_adc_ml_normalized.nii.gz"
        cal_path = local_store.resolve_safe_path(cal_key)
        norm_path = local_store.resolve_safe_path(norm_key)
        brain_mask_path = (
            bundle.series["BRAIN_MASK"].file_path if "BRAIN_MASK" in bundle.series else None
        )

        try:
            existing_cal = session.scalar(
                select(AdcCalibration).where(AdcCalibration.case_id == case.id)
            )
            if existing_cal is not None and cal_path.exists():
                cal_bytes = cal_path.stat().st_size
                norm_bytes = norm_path.stat().st_size if norm_path.exists() else 0
                adc_ready = existing_cal.calibration_status == "verified"
                adc_qc_summary = existing_cal.qc_summary_jsonb
            else:
                if cal_path.exists():
                    cal_path.unlink()
                if norm_path.exists():
                    norm_path.unlink()
                cal_res = calibrate_adc_dual(
                    bundle.series["ADC"].file_path,
                    cal_path,
                    scale_factor=adc_scale_factor,
                    normalized_out_path=norm_path,
                    brain_mask_path=brain_mask_path,
                    enforce_plausible_range=True,
                )
                cal_bytes = cal_res.calibrated_size_bytes
                norm_bytes = cal_res.normalized_size_bytes or 0
                adc_qc_summary = cal_res.qc_summary

                cal_art = Artifact(
                    scope="case",
                    case_id=case.id,
                    artifact_type="adc_calibrated_mm2s",
                    purpose="derived_output",
                    storage_provider=storage_provider,
                    storage_key=cal_key,
                    external_file_id=drive_ids.get(cal_path.name),
                    sha256=cal_res.calibrated_sha256,
                    size_bytes=cal_res.calibrated_size_bytes,
                    mime_type="application/gzip",
                    is_immutable=True,
                    metadata_jsonb=cal_res.qc_summary,
                )
                session.add(cal_art)
                session.flush()

                norm_art = Artifact(
                    scope="case",
                    case_id=case.id,
                    artifact_type="adc_ml_normalized",
                    purpose="derived_output",
                    storage_provider=storage_provider,
                    storage_key=norm_key,
                    external_file_id=drive_ids.get(norm_path.name),
                    sha256=cal_res.normalized_sha256 or "",
                    size_bytes=norm_bytes,
                    mime_type="application/gzip",
                    is_immutable=True,
                    metadata_jsonb={"purpose": "ml_input_only_never_for_quantitative_e03"},
                )
                session.add(norm_art)
                session.flush()

                raw_adc_art = modality_artifacts["ADC"]
                session.add(
                    AdcCalibration(
                        case_id=case.id,
                        raw_adc_artifact_id=raw_adc_art.id,
                        calibrated_adc_artifact_id=cal_art.id,
                        scale_factor=cal_res.scale_factor,
                        scale_source_artifact_id=adc_scale_source_artifact_id,
                        conversion_method="ucsf_pdgm_per_exam_linear_scale_v1",
                        adc_unit="mm2/s",
                        calibration_status="verified",
                        finite_voxel_fraction=cal_res.finite_voxel_fraction,
                        qc_summary_jsonb=cal_res.qc_summary,
                    )
                )
                session.add(
                    ArtifactLineage(
                        parent_artifact_id=raw_adc_art.id,
                        child_artifact_id=cal_art.id,
                        case_id=case.id,
                        relationship_type="adc_calibrated_from",
                        transform_metadata_jsonb={"scale_factor": cal_res.scale_factor, "unit": "mm2/s"},
                    )
                )
                session.add(
                    ArtifactLineage(
                        parent_artifact_id=cal_art.id,
                        child_artifact_id=norm_art.id,
                        case_id=case.id,
                        relationship_type="ml_zscore_normalized_from",
                        transform_metadata_jsonb={"scope": "ml_channel_only"},
                    )
                )
                adc_ready = True
        except AdcCalibrationError as exc:
            exclusion_code = exc.reason_code
            adc_ready = False
            case.metadata_jsonb = {
                **case.metadata_jsonb,
                "phase3_adc_error": {"reason_code": exc.reason_code, "detail": str(exc)},
            }

    case.segmentation_ready = qc_report.segmentation_ready
    case.adc_ready = adc_ready
    if exclusion_code is not None:
        case.exclusion_reason_code = exclusion_code
    case.metadata_jsonb = {
        **case.metadata_jsonb,
        "phase3_qc": {
            "passed": exclusion_code is None,
            "reference_orientation": qc_report.reference_orientation,
            "mask_labels_found": qc_report.mask_labels_found,
            "adc_calibration": adc_qc_summary,
            "channel_checks": qc_report.channel_checks,
        },
    }
    session.commit()

    ref_shape = bundle.series[qc_report.reference_modality or "T1ce"].geometry.shape
    n_voxels = int(ref_shape[0] * ref_shape[1] * ref_shape[2])
    structural_bytes = sum(
        bundle.series[m].size_bytes for m in ("T1", "T1ce", "T2", "FLAIR", "MASK") if m in bundle.series
    )
    measurement = CaseStorageMeasurement(
        case_code=case.case_code,
        raw_bytes=raw_bytes_total,
        processed_bytes=structural_bytes,
        calibrated_adc_bytes=cal_bytes,
        normalized_adc_bytes=norm_bytes,
        n_voxels=n_voxels,
    )

    return PilotCaseIngestOutcome(
        case_code=case.case_code,
        qc_passed=(exclusion_code is None),
        segmentation_ready=qc_report.segmentation_ready,
        adc_ready=adc_ready,
        exclusion_reason_code=exclusion_code,
        storage_measurement=measurement,
        qc_report=qc_report,
        adc_qc_summary=adc_qc_summary,
    )
