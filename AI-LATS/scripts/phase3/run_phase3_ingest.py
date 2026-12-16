"""Phase 3 Local Orchestrator: TCIA Metadata -> Cohort Filter -> CFB Matrix -> Phantom -> Pilot QC -> Sizing."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Ensure local packages resolve cleanly when invoked directly
REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (
    REPO_ROOT / "packages" / "python",
    REPO_ROOT / "services" / "api",
    REPO_ROOT / "services" / "worker",
    REPO_ROOT,
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from sqlalchemy import select

from ailats_core.config import get_settings
from ailats_core.database.models import Artifact, Case, Dataset, Subject
from ailats_core.database.session import get_session_factory
from ailats_core.storage.artifact_store import LocalArtifactStore
from pipelines.preprocessing.phantom import generate_asymmetric_geometric_phantom
from pipelines.preprocessing.pilot_ingest import ingest_nifti_case_into_postgres
from pipelines.tcia.cfb_gbm_matrix import ingest_cfb_gbm_matrix_to_postgres
from pipelines.tcia.manifest_fetcher import fetch_official_tcia_manifests
from pipelines.tcia.storage_sizing import compute_storage_forecast, save_storage_forecast
from pipelines.tcia.ucsf_pdgm_cohort import (
    DEFAULT_PILOT_CASE_IDS,
    ingest_ucsf_pdgm_metadata_to_postgres,
)


def main() -> None:
    settings = get_settings()
    data_root = settings.local_working_dir
    manifests_dir = data_root / "manifests" / "tcia_official"
    exports_dir = REPO_ROOT / "docs" / "phase3" / "manifests"
    exports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Fetch & checksum official TCIA UCSF-PDGM v5 & CFB-GBM v4 manifests
    fetched = fetch_official_tcia_manifests(manifests_dir, overwrite=False)
    print(f"[1/6] Official TCIA manifests verified ({len(fetched)} files in {manifests_dir})")

    session_factory = get_session_factory()
    local_store = LocalArtifactStore(data_root)

    # Optional Drive file ID map from staging step
    drive_index_path = data_root / "manifests" / "gdrive_stage_index.json"
    drive_case_ids: dict[str, dict[str, str]] = {}
    if drive_index_path.is_file():
        drive_case_ids = json.loads(drive_index_path.read_text(encoding="utf-8")).get(
            "drive_case_file_ids", {}
        )

    with session_factory() as session:
        # 2. Ingest UCSF-PDGM v5 Adult GBM cohort filter & CLAIM audit into PostgreSQL 19
        ucsf_res = ingest_ucsf_pdgm_metadata_to_postgres(
            session,
            manifests_dir / "UCSF-PDGM-metadata_v5.csv",
            manifests_dir / "UCSF-PDGM_ADC_scale_factors.csv",
            export_dir=exports_dir,
        )
        print(
            "[2/6] UCSF-PDGM v5 ingested into PostgreSQL 19:",
            json.dumps(ucsf_res["claim_flow"]["counts"]),
        )

        # 3. Ingest CFB-GBM v4 patient-level availability matrix into PostgreSQL 19
        cfb_res = ingest_cfb_gbm_matrix_to_postgres(
            session,
            clinical_tsv=manifests_dir / "CFB-GBM_clinical_data_v03_20260619.tsv",
            treatment_tsv=manifests_dir / "CFB-GBM_treatment_data_v02_20260129.tsv",
            mri_avail_tsv=manifests_dir / "CFB-GBM_mri_availability_v02_20260129.tsv",
            ct_avail_tsv=manifests_dir / "CFB-GBM_ct_availability_v02_20260129.tsv",
            tx_img_avail_tsv=manifests_dir / "CFB-GBM_treatment_imaging_availability_v03_20260619.tsv",
            export_dir=exports_dir,
        )
        print(
            "[3/6] CFB-GBM v4 availability matrix ingested into PostgreSQL 19:",
            json.dumps(cfb_res["summary"]["counts"]),
        )

        # 4. Generate Asymmetric 3D Geometric NIfTI Phantom for Phase 4 Cornerstone3D orientation QC
        phantom_dir = data_root / "phantoms" / "asym_v1"
        phantom = generate_asymmetric_geometric_phantom(phantom_dir)
        print(
            f"[4/6] Asymmetric 3D phantom generated at {phantom.output_dir} "
            f"(orientation={phantom.metadata['orientation_code']}, shape={phantom.metadata['shape']})"
        )

        # 5. Ingest 10-case UCSF-PDGM pilot NIfTI volumes (Geometry QC + Dual-ADC when ADC present)
        scale_art = session.scalar(
            select(Artifact).where(
                Artifact.scope == "global",
                Artifact.artifact_type == "tcia_adc_scale_factors_csv",
            )
        )
        ucsf_ds = session.scalar(
            select(Dataset).where(Dataset.name == "UCSF-PDGM", Dataset.version == "v5")
        )
        assert ucsf_ds is not None

        raw_ucsf_root = data_root / "raw" / "UCSF-PDGM"
        measurements = []
        pilot_outcomes: list[dict[str, Any]] = []

        for pid in DEFAULT_PILOT_CASE_IDS:
            case_dir = raw_ucsf_root / pid
            if not case_dir.is_dir():
                print(f"  [WARN] Pilot directory missing locally: {case_dir}")
                continue
            case = session.scalar(
                select(Case)
                .join(Subject, Case.subject_id == Subject.id)
                .where(Subject.dataset_id == ucsf_ds.id, Case.case_code == pid)
            )
            if case is None:
                print(f"  [WARN] Case {pid} not found in PostgreSQL")
                continue

            has_adc_file = any(
                (case_dir / f"{pid}{suf}").is_file() for suf in ("_ADC.nii.gz", "_adc.nii.gz")
            )
            scale_factor = case.metadata_jsonb.get("adc_scale_factor")
            case_drive_map = drive_case_ids.get(pid, {})
            provider = "google_drive" if case_drive_map else "local_cache"

            outcome = ingest_nifti_case_into_postgres(
                session,
                case=case,
                case_dir=case_dir,
                local_store=local_store,
                adc_scale_factor=float(scale_factor) if scale_factor is not None else None,
                adc_scale_source_artifact_id=scale_art.id if scale_art else None,
                require_adc=has_adc_file,
                require_mask=True,
                storage_provider=provider,
                drive_file_id_map=case_drive_map,
            )
            if outcome.storage_measurement is not None:
                measurements.append(outcome.storage_measurement)
            pilot_outcomes.append(
                {
                    "case_code": outcome.case_code,
                    "qc_passed": outcome.qc_passed,
                    "segmentation_ready": outcome.segmentation_ready,
                    "adc_ready": outcome.adc_ready,
                    "has_adc_file": has_adc_file,
                    "adc_scale_factor": scale_factor,
                    "reference_orientation": outcome.qc_report.reference_orientation,
                    "mask_labels_found": outcome.qc_report.mask_labels_found,
                    "exclusion_reason_code": outcome.exclusion_reason_code,
                    "adc_qc_summary": outcome.adc_qc_summary,
                }
            )
            print(
                f"  [PILOT] {pid}: qc_passed={outcome.qc_passed} seg_ready={outcome.segmentation_ready} "
                f"adc_ready={outcome.adc_ready} orient={outcome.qc_report.reference_orientation} "
                f"labels={outcome.qc_report.mask_labels_found}"
            )

        # 6. Compute & persist empirical storage forecast
        if measurements:
            forecast = compute_storage_forecast(
                measurements,
                full_gbm_cohort_size=ucsf_res["claim_flow"]["counts"]["included_adult_gbm_t0"],
                e04a_cfb_cohort_size=cfb_res["summary"]["counts"]["matched_e04a_base_with_flair"],
            )
            save_storage_forecast(forecast, exports_dir / "empirical_storage_forecast.json")
            (exports_dir / "pilot_10_case_outcomes.json").write_text(
                json.dumps(pilot_outcomes, indent=2), encoding="utf-8"
            )
            print(
                "[6/6] Empirical storage forecast saved:",
                json.dumps(forecast["full_cohort_drive_forecast_gb"]),
            )


if __name__ == "__main__":
    main()
