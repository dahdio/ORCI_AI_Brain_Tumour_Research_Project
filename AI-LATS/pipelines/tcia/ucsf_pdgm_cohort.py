"""UCSF-PDGM v5 Adult GBM cohort filtering, CLAIM audit flow & PostgreSQL ingestion.

Scientific rules (PROTOCOL-AILATS-V1.0):
- Normalize 3-digit metadata IDs (`UCSF-PDGM-004`) to 4-digit canonical IDs (`UCSF-PDGM-0004`)
  matching `UCSF-PDGM_ADC_scale_factors.csv` and NIfTI directory names.
- Separate follow-up re-imaging rows (`_FU*`) from baseline subjects (`T0`).
- Filter strictly on `Final pathologic diagnosis (WHO 2021) == 'Glioblastoma, IDH-wildtype'`
  (never equate WHO Grade 4 alone with GBM — 28 Grade 4 subjects are IDH-mutant Astrocytoma).
- Require adult age (`Age at MRI >= 18`) and present per-exam `ADC_scale_factor`.
- Persist EVERY included and excluded case in PostgreSQL with structured `exclusion_reason_code`
  so the CLAIM cohort flow diagram is 100% reproducible.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import Artifact, Case, Dataset, Subject
from ailats_core.provenance.checksums import sha256_file


CANONICAL_GBM_DIAGNOSIS = "glioblastoma, idh-wildtype"

# Stratified 10-case UCSF-PDGM pilot spanning all 3 major ADC scale-factor regimes:
# - 4 cases with scale_factor = 1.0 (mm^2/s native)
# - 4 cases with scale_factor = 1e-6 (10^-6 mm^2/s vendor integer)
# - 2 cases with scale_factor = 1e6 (m^2/s)
DEFAULT_PILOT_CASE_IDS: tuple[str, ...] = (
    "UCSF-PDGM-0004",
    "UCSF-PDGM-0005",
    "UCSF-PDGM-0007",
    "UCSF-PDGM-0008",
    "UCSF-PDGM-0106",
    "UCSF-PDGM-0152",
    "UCSF-PDGM-0154",
    "UCSF-PDGM-0155",
    "UCSF-PDGM-0176",
    "UCSF-PDGM-0178",
)


def normalize_ucsf_pdgm_id(raw_id: str) -> str:
    """Convert 3-digit CSV IDs (`UCSF-PDGM-004`) to 4-digit canonical IDs (`UCSF-PDGM-0004`)."""
    cleaned = str(raw_id).strip()
    m = re.match(r"^(UCSF-PDGM-)(\d+)(.*)$", cleaned)
    if m:
        return f"{m.group(1)}{int(m.group(2)):04d}{m.group(3)}"
    return cleaned


@dataclass(frozen=True)
class UcsfCohortRecord:
    raw_id: str
    canonical_id: str
    subject_code: str
    timepoint_label: str
    is_followup: bool
    age_years: float | None
    sex: str | None
    who_grade: str | None
    diagnosis: str
    idh_status: str | None
    mgmt_status: str | None
    biopsy_prior: str | None
    treatment_status: str
    adc_scale_factor: float | None
    adc_pixel_units: str | None
    cohort_inclusion_status: str
    exclusion_reason_code: str | None
    metadata: dict[str, Any]


def parse_ucsf_pdgm_cohort(
    metadata_csv_path: Path,
    adc_scale_csv_path: Path,
) -> tuple[list[UcsfCohortRecord], dict[str, Any]]:
    """Parse UCSF-PDGM v5 metadata + ADC scale-factor table and produce CLAIM cohort flow."""
    meta_df = pd.read_csv(metadata_csv_path, encoding="utf-8-sig")
    adc_df = pd.read_csv(adc_scale_csv_path, encoding="utf-8-sig")

    # Handle BOM or slight column name variations cleanly
    adc_id_col = [c for c in adc_df.columns if "PDGM_ID" in c][0]
    adc_lookup: dict[str, tuple[float | None, str | None]] = {}
    for _, row in adc_df.iterrows():
        cid = normalize_ucsf_pdgm_id(row[adc_id_col])
        sf_val = pd.to_numeric(row["ADC_scale_factor"], errors="coerce")
        sf = float(sf_val) if pd.notna(sf_val) and float(sf_val) > 0 else None
        units = str(row.get("pixel_units", "")).strip() or None
        adc_lookup[cid] = (sf, units)

    records: list[UcsfCohortRecord] = []
    counts: dict[str, int] = {
        "total_metadata_rows": len(meta_df),
        "excluded_followup_scan": 0,
        "baseline_unique_subjects": 0,
        "excluded_non_gbm_diagnosis": 0,
        "excluded_pediatric_under_18": 0,
        "excluded_missing_adc_scale": 0,
        "included_adult_gbm_t0": 0,
        "included_treatment_naive": 0,
        "included_biopsy_prior": 0,
    }
    scale_regime_counts: dict[str, int] = {}

    for _, row in meta_df.iterrows():
        raw_id = str(row["ID"]).strip()
        canonical_id = normalize_ucsf_pdgm_id(raw_id)
        is_fu = "_FU" in canonical_id
        if is_fu:
            base_subj, fu_suffix = canonical_id.split("_", 1)
            timepoint = fu_suffix
        else:
            base_subj = canonical_id
            timepoint = "T0"

        age_val = pd.to_numeric(row.get("Age at MRI"), errors="coerce")
        age_years = float(age_val) if pd.notna(age_val) else None
        sex = str(row.get("Sex", "")).strip() or None
        who_grade = str(row.get("WHO CNS Grade", "")).strip() or None
        diagnosis = str(row.get("Final pathologic diagnosis (WHO 2021)", "")).strip()
        idh_status = str(row.get("IDH", "")).strip() or None
        mgmt_status = str(row.get("MGMT status", "")).strip() or None
        biopsy_prior = str(row.get("Biopsy prior to imaging", "")).strip() or None

        if biopsy_prior and biopsy_prior.lower() == "no":
            treatment_status = "treatment_naive"
        elif biopsy_prior and biopsy_prior.lower() == "yes":
            treatment_status = "post_op"
        else:
            treatment_status = "unknown"

        sf, units = adc_lookup.get(canonical_id, (None, None))

        # Apply explicit protocol inclusion/exclusion hierarchy
        exclusion: str | None = None
        if is_fu:
            exclusion = "FOLLOWUP_SCAN"
            counts["excluded_followup_scan"] += 1
        else:
            counts["baseline_unique_subjects"] += 1
            if diagnosis.lower() != CANONICAL_GBM_DIAGNOSIS:
                exclusion = "NON_GBM_DIAGNOSIS"
                counts["excluded_non_gbm_diagnosis"] += 1
            elif age_years is None or age_years < 18.0:
                exclusion = "PEDIATRIC_UNDER_18"
                counts["excluded_pediatric_under_18"] += 1
            elif sf is None:
                exclusion = "MISSING_ADC_SCALE"
                counts["excluded_missing_adc_scale"] += 1

        if exclusion is None:
            inclusion_status = "included"
            counts["included_adult_gbm_t0"] += 1
            if treatment_status == "treatment_naive":
                counts["included_treatment_naive"] += 1
            elif treatment_status == "post_op":
                counts["included_biopsy_prior"] += 1
            sf_key = f"{sf:g}"
            scale_regime_counts[sf_key] = scale_regime_counts.get(sf_key, 0) + 1
        else:
            inclusion_status = "excluded"

        records.append(
            UcsfCohortRecord(
                raw_id=raw_id,
                canonical_id=canonical_id,
                subject_code=base_subj,
                timepoint_label=timepoint,
                is_followup=is_fu,
                age_years=age_years,
                sex=sex,
                who_grade=who_grade,
                diagnosis=diagnosis,
                idh_status=idh_status,
                mgmt_status=mgmt_status,
                biopsy_prior=biopsy_prior,
                treatment_status=treatment_status,
                adc_scale_factor=sf,
                adc_pixel_units=units,
                cohort_inclusion_status=inclusion_status,
                exclusion_reason_code=exclusion,
                metadata={
                    "raw_csv_id": raw_id,
                    "mgmt_status": mgmt_status,
                    "biopsy_prior_to_imaging": biopsy_prior,
                    "eor": None if pd.isna(row.get("EOR")) else str(row.get("EOR")),
                    "brats21_id": (
                        None if pd.isna(row.get("BraTS21 ID")) else str(row.get("BraTS21 ID"))
                    ),
                    "adc_scale_factor": sf,
                    "adc_pixel_units": units,
                },
            )
        )

    claim_flow = {
        "dataset": "UCSF-PDGM",
        "version": "v5",
        "doi": "10.7937/tcia.bdgf-8v37",
        "metadata_sha256": sha256_file(metadata_csv_path),
        "adc_scale_table_sha256": sha256_file(adc_scale_csv_path),
        "counts": counts,
        "included_by_adc_scale_factor": scale_regime_counts,
        "pilot_case_ids": list(DEFAULT_PILOT_CASE_IDS),
    }
    return records, claim_flow


def ingest_ucsf_pdgm_metadata_to_postgres(
    session: Session,
    metadata_csv_path: Path,
    adc_scale_csv_path: Path,
    *,
    export_dir: Path | None = None,
) -> dict[str, Any]:
    """Upsert UCSF-PDGM dataset, global source CSV artifacts, all subjects & cases into Postgres."""
    records, claim_flow = parse_ucsf_pdgm_cohort(metadata_csv_path, adc_scale_csv_path)

    dataset = session.scalar(
        select(Dataset).where(Dataset.name == "UCSF-PDGM", Dataset.version == "v5")
    )
    if dataset is None:
        dataset = Dataset(
            name="UCSF-PDGM",
            version="v5",
            doi="10.7937/tcia.bdgf-8v37",
            access_tier="public_open",
            license_id="CC-BY-4.0",
            usage_policy_url="https://www.cancerimagingarchive.net/collection/ucsf-pdgm/",
            policy_version="TCIA-v5-2026-11-09",
            cloud_export_allowed=True,
            allowed_compute_locations=["local_windows", "colab_gpu", "colab_cpu"],
            redistribution_allowed=True,
            approval_reference="TCIA Public Open Access (CC-BY-4.0)",
            metadata_jsonb={
                "source_format": "nifti_direct",
                "claim_flow_summary": claim_flow["counts"],
                "adc_scale_regimes": claim_flow["included_by_adc_scale_factor"],
            },
        )
        session.add(dataset)
        session.flush()
    else:
        dataset.metadata_jsonb = {
            **dataset.metadata_jsonb,
            "source_format": "nifti_direct",
            "claim_flow_summary": claim_flow["counts"],
            "adc_scale_regimes": claim_flow["included_by_adc_scale_factor"],
        }

    # Register global provenance artifacts for the official metadata & ADC scale-factor CSVs
    for art_type, fpath in [
        ("tcia_pathology_metadata_csv", metadata_csv_path),
        ("tcia_adc_scale_factors_csv", adc_scale_csv_path),
    ]:
        skey = f"AI-LATS/datasets/UCSF-PDGM/manifests/{fpath.name}"
        existing_art = session.scalar(
            select(Artifact).where(Artifact.scope == "global", Artifact.storage_key == skey)
        )
        if existing_art is None:
            session.add(
                Artifact(
                    scope="global",
                    case_id=None,
                    artifact_type=art_type,
                    purpose="manifest",
                    storage_provider="local_cache",
                    storage_key=skey,
                    sha256=sha256_file(fpath),
                    size_bytes=fpath.stat().st_size,
                    mime_type="text/csv",
                    is_immutable=True,
                    metadata_jsonb={"dataset": "UCSF-PDGM", "version": "v5"},
                )
            )

    # Upsert subjects and cases (preserving every exclusion reason for CLAIM)
    subject_cache: dict[str, Subject] = {
        s.external_subject_id: s
        for s in session.scalars(select(Subject).where(Subject.dataset_id == dataset.id)).all()
    }
    case_cache: dict[tuple[Any, str], Case] = {
        (c.subject_id, c.timepoint_label): c
        for c in session.scalars(
            select(Case).join(Subject, Case.subject_id == Subject.id).where(Subject.dataset_id == dataset.id)
        ).all()
    }

    subjects_created = 0
    cases_created = 0
    for rec in records:
        subj = subject_cache.get(rec.subject_code)
        if subj is None:
            subj = Subject(
                dataset_id=dataset.id,
                external_subject_id=rec.subject_code,
                age_years=rec.age_years,
                sex=rec.sex,
                diagnosis=rec.diagnosis,
                who_grade=rec.who_grade,
                idh_status=rec.idh_status,
                metadata_jsonb={
                    "mgmt_status": rec.mgmt_status,
                    "raw_csv_id": rec.raw_id,
                },
            )
            session.add(subj)
            session.flush()
            subject_cache[rec.subject_code] = subj
            subjects_created += 1

        ckey = (subj.id, rec.timepoint_label)
        case = case_cache.get(ckey)
        if case is None:
            case = Case(
                subject_id=subj.id,
                case_code=rec.canonical_id,
                timepoint_label=rec.timepoint_label,
                treatment_status=rec.treatment_status,
                cohort_inclusion_status=rec.cohort_inclusion_status,
                exclusion_reason_code=rec.exclusion_reason_code,
                # Readiness remains False until actual NIfTI volumes pass Geometry QC & ADC calibration
                segmentation_ready=False,
                adc_ready=False,
                dose_inspection_ready=False,
                rt_reopt_ready=False,
                clinical_plan_reconstruction_ready=False,
                metadata_jsonb=rec.metadata,
            )
            session.add(case)
            case_cache[ckey] = case
            cases_created += 1

    session.commit()

    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        (export_dir / "ucsf_pdgm_v5_claim_flow.json").write_text(
            json.dumps(claim_flow, indent=2), encoding="utf-8"
        )
        pd.DataFrame(
            [
                {
                    "canonical_id": r.canonical_id,
                    "subject_code": r.subject_code,
                    "timepoint_label": r.timepoint_label,
                    "age_years": r.age_years,
                    "sex": r.sex,
                    "who_grade": r.who_grade,
                    "diagnosis": r.diagnosis,
                    "idh_status": r.idh_status,
                    "treatment_status": r.treatment_status,
                    "adc_scale_factor": r.adc_scale_factor,
                    "adc_pixel_units": r.adc_pixel_units,
                    "cohort_inclusion_status": r.cohort_inclusion_status,
                    "exclusion_reason_code": r.exclusion_reason_code,
                    "is_pilot_10": r.canonical_id in DEFAULT_PILOT_CASE_IDS,
                }
                for r in records
            ]
        ).to_csv(export_dir / "ucsf_pdgm_v5_cohort_audit.csv", index=False)

    return {
        "dataset_id": str(dataset.id),
        "subjects_created": subjects_created,
        "cases_created": cases_created,
        "claim_flow": claim_flow,
    }
