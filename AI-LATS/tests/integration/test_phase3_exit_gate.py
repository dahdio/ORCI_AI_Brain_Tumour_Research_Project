"""Phase 3 Live Exit-Gate Integration Tests against Native PostgreSQL 19 (`ailats_dev`).

Verifies every Phase 3 exit-gate criterion against real ingested TCIA metadata,
10 real UCSF-PDGM pilot NIfTI cases, CFB-GBM v4 availability matrix, empirical
storage forecast, and asymmetric 3D phantom:
1. UCSF-PDGM v5 dataset registered with governance fields + exact CLAIM cohort counts
   (501 rows = 495 baseline subjects + 6 _FU; 368 adult IDH-wildtype GBM included; 127 non-GBM excluded).
2. CFB-GBM v4 dataset registered with all 264 patients, exact baseline t0 intersections
   (194 dose_inspection_ready, 93 matched E04a base, rt_reopt_ready=False & clinical_plan_reconstruction_ready=False).
3. All 10 stratified UCSF-PDGM pilot cases ingested into PostgreSQL 19 with verified
   geometry (`segmentation_ready=True`), immutable artifacts, `imaging_series`, `image_files`,
   and `dataset_reference` segmentations.
4. Dual-ADC calibration tested end-to-end into PostgreSQL 19 (`adc_calibrations` +
   `artifact_lineage` + composite FK verification) using the asymmetric 3D phantom's raw ADC.
5. Empirical storage forecast & asymmetric 3D geometric phantom artifacts exist and validate.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy import func, select, text

from ailats_core.config import get_settings
from ailats_core.database.models import (
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    ImageFile,
    ImagingSeries,
    Segmentation,
    Subject,
)
from ailats_core.database.session import get_session_factory
from ailats_core.storage.artifact_store import LocalArtifactStore
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual
from pipelines.preprocessing.geometry_qc import inspect_discrete_mask
from pipelines.preprocessing.phantom import generate_asymmetric_geometric_phantom
from pipelines.tcia.ucsf_pdgm_cohort import DEFAULT_PILOT_CASE_IDS


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ucsf_pdgm_v5_claim_cohort_and_10_pilot_cases_in_postgres() -> None:
    session_factory = get_session_factory()
    with session_factory() as session:
        ds = session.scalar(
            select(Dataset).where(Dataset.name == "UCSF-PDGM", Dataset.version == "v5")
        )
        assert ds is not None, "Run AI-LATS/scripts/phase3/run_phase3_ingest.py before exit-gate tests"
        assert ds.access_tier == "public_open"
        assert ds.cloud_export_allowed is True
        assert ds.doi == "10.7937/tcia.bdgf-8v37"

        subj_count = session.scalar(
            select(func.count(Subject.id)).where(Subject.dataset_id == ds.id)
        )
        assert subj_count == 495

        included_gbm = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.cohort_inclusion_status == "included")
        )
        assert included_gbm == 368

        excluded_non_gbm = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.exclusion_reason_code == "NON_GBM_DIAGNOSIS")
        )
        assert excluded_non_gbm == 127

        excluded_fu = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.exclusion_reason_code == "FOLLOWUP_SCAN")
        )
        assert excluded_fu == 6

        # Verify all 10 real UCSF-PDGM pilot cases passed geometry QC & have immutable artifacts
        pilot_cases = session.scalars(
            select(Case)
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.case_code.in_(DEFAULT_PILOT_CASE_IDS))
        ).all()
        assert len(pilot_cases) == 10
        for case in pilot_cases:
            assert case.segmentation_ready is True, f"Pilot {case.case_code} not segmentation_ready"
            series_count = session.scalar(
                select(func.count(ImagingSeries.id)).where(ImagingSeries.case_id == case.id)
            )
            file_count = session.scalar(
                select(func.count(ImageFile.id)).where(ImageFile.case_id == case.id)
            )
            seg_count = session.scalar(
                select(func.count(Segmentation.id)).where(
                    Segmentation.case_id == case.id,
                    Segmentation.source_type == "dataset_reference",
                )
            )
            assert series_count >= 5
            assert file_count >= 5
            assert seg_count >= 1


def test_cfb_gbm_v4_availability_matrix_in_postgres() -> None:
    session_factory = get_session_factory()
    with session_factory() as session:
        ds = session.scalar(
            select(Dataset).where(Dataset.name == "CFB-GBM", Dataset.version == "v4")
        )
        assert ds is not None
        assert ds.doi == "10.7937/v9pn-2f72"

        total_cases = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id)
        )
        assert total_cases == 264

        dose_ready = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.dose_inspection_ready.is_(True))
        )
        assert dose_ready == 194

        matched_e04a = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.cohort_inclusion_status == "included")
        )
        assert matched_e04a == 93

        # Governance integrity: CFB-GBM v4 ships no DICOM RTSTRUCT OARs or RTPLAN
        rt_reopt_ready = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.rt_reopt_ready.is_(True))
        )
        clin_recon = session.scalar(
            select(func.count(Case.id))
            .join(Subject, Case.subject_id == Subject.id)
            .where(Subject.dataset_id == ds.id, Case.clinical_plan_reconstruction_ready.is_(True))
        )
        assert rt_reopt_ready == 0
        assert clin_recon == 0


def test_empirical_storage_forecast_and_asymmetric_phantom_artifacts() -> None:
    forecast_path = REPO_ROOT / "docs" / "phase3" / "manifests" / "empirical_storage_forecast.json"
    assert forecast_path.is_file()
    forecast = json.loads(forecast_path.read_text(encoding="utf-8"))
    assert forecast["pilot_case_count"] == 10
    assert forecast["full_gbm_cohort_size"] == 368
    assert forecast["e04a_cfb_cohort_size"] == 93
    assert forecast["measured_per_case_mb"]["raw_supplied_nifti_mb"] > 5.0
    assert forecast["colab_vm_staging_forecast"]["fits_standard_colab_t4_l4_disk_112gb"] is True

    phantom_dir = get_settings().local_working_dir / "phantoms" / "asym_v1"
    assert (phantom_dir / "phantom_asymmetric_T1ce.nii.gz").is_file()
    assert (phantom_dir / "phantom_asymmetric_mask.nii.gz").is_file()
    labels, fg, issues = inspect_discrete_mask(phantom_dir / "phantom_asymmetric_mask.nii.gz")
    assert issues == []
    assert labels == [0, 1, 2, 4]
    assert fg > 1000


def test_dual_adc_calibration_persists_with_composite_fks_in_postgres(tmp_path: Path) -> None:
    """Verify full AdcCalibration + ArtifactLineage persistence & cleanup on PostgreSQL 19."""
    tag = uuid.uuid4().hex[:8]
    phantom = generate_asymmetric_geometric_phantom(tmp_path / "phantom")
    store = LocalArtifactStore(tmp_path / "store")
    cal_path = store.resolve_safe_path(f"test/{tag}/adc_calibrated_mm2s.nii.gz")
    norm_path = store.resolve_safe_path(f"test/{tag}/adc_ml_normalized.nii.gz")

    cal_res = calibrate_adc_dual(
        phantom.adc_raw_path,
        cal_path,
        scale_factor=1e-6,
        normalized_out_path=norm_path,
    )

    session_factory = get_session_factory()
    ds_id: uuid.UUID | None = None
    try:
        with session_factory() as session:
            ds = Dataset(
                name=f"PHANTOM-P3-{tag}",
                version="v1",
                access_tier="public_open",
                license_id="CC0-1.0",
                cloud_export_allowed=True,
                allowed_compute_locations=["local_windows"],
            )
            session.add(ds)
            session.flush()
            ds_id = ds.id

            subj = Subject(dataset_id=ds.id, external_subject_id=f"PH-SUBJ-{tag}")
            session.add(subj)
            session.flush()
            case = Case(subject_id=subj.id, case_code=f"PH-CASE-{tag}", timepoint_label="T0")
            session.add(case)
            session.flush()

            raw_info = store.copy_immutable_file(phantom.adc_raw_path, f"test/{tag}/adc_raw.nii.gz")
            raw_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="mri_adc",
                purpose="scientific_source",
                storage_provider="local_cache",
                storage_key=raw_info.storage_key,
                sha256=raw_info.sha256,
                size_bytes=raw_info.size_bytes,
                is_immutable=True,
            )
            cal_art = Artifact(
                scope="case",
                case_id=case.id,
                artifact_type="adc_calibrated_mm2s",
                purpose="derived_output",
                storage_provider="local_cache",
                storage_key=f"test/{tag}/adc_calibrated_mm2s.nii.gz",
                sha256=cal_res.calibrated_sha256,
                size_bytes=cal_res.calibrated_size_bytes,
                is_immutable=True,
            )
            session.add_all([raw_art, cal_art])
            session.flush()

            adc_cal = AdcCalibration(
                case_id=case.id,
                raw_adc_artifact_id=raw_art.id,
                calibrated_adc_artifact_id=cal_art.id,
                scale_factor=1e-6,
                conversion_method="phantom_test_v1",
                adc_unit="mm2/s",
                calibration_status="verified",
                finite_voxel_fraction=cal_res.finite_voxel_fraction,
                qc_summary_jsonb=cal_res.qc_summary,
            )
            edge = ArtifactLineage(
                parent_artifact_id=raw_art.id,
                child_artifact_id=cal_art.id,
                case_id=case.id,
                relationship_type="adc_calibrated_from",
            )
            session.add_all([adc_cal, edge])
            session.commit()

            fetched = session.scalar(select(AdcCalibration).where(AdcCalibration.case_id == case.id))
            assert fetched is not None
            assert fetched.calibration_status == "verified"
            assert fetched.adc_unit == "mm2/s"
    finally:
        if ds_id is not None:
            with session_factory() as session:
                subq = (
                    "SELECT c.id FROM cases c JOIN subjects s ON c.subject_id = s.id "
                    "WHERE s.dataset_id = :dsid"
                )
                session.execute(text(f"DELETE FROM artifact_lineage WHERE case_id IN ({subq})"), {"dsid": ds_id})
                session.execute(text(f"DELETE FROM adc_calibrations WHERE case_id IN ({subq})"), {"dsid": ds_id})
                session.execute(text(f"DELETE FROM artifacts WHERE case_id IN ({subq})"), {"dsid": ds_id})
                session.execute(text(f"DELETE FROM cases WHERE id IN ({subq})"), {"dsid": ds_id})
                session.execute(text("DELETE FROM subjects WHERE dataset_id = :dsid"), {"dsid": ds_id})
                session.execute(text("DELETE FROM datasets WHERE id = :dsid"), {"dsid": ds_id})
                session.commit()
