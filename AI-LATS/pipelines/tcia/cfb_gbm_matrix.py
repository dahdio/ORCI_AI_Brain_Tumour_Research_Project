"""CFB-GBM v4 patient-level availability matrix parser & PostgreSQL ingestion.

Parses official TCIA CFB-GBM v4 TSV availability tables BEFORE pulling bulk imaging
(208 GB archive) to compute the exact baseline (`t0`) patient-level intersection and
assign the 5 explicit case readiness flags in PostgreSQL:
- `segmentation_ready`: baseline T1Gd + FLAIR available (note: structural T1/T2 optional in CFB-GBM).
- `adc_ready`: baseline ADC available (still requires physical-unit verification on download).
- `dose_inspection_ready`: baseline CT + GTV + clinical RTDOSE present.
- `rt_reopt_ready`: False at tabular intake — CFB-GBM v4 NIfTI release does NOT ship
  clinical DICOM RTSTRUCT OAR contours (brainstem/chiasm/optic nerves); OAR contours
  and MRI-to-CT physical alignment must be verified before enabling E04a matRad re-opt.
- `clinical_plan_reconstruction_ready`: False — CFB-GBM v4 does NOT include DICOM RTPLAN.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import Artifact, Case, Dataset, Subject
from ailats_core.provenance.checksums import sha256_file


@dataclass(frozen=True)
class CfbPatientMatrixRow:
    patient_id: int
    subject_code: str
    case_code: str
    age_years: float | None
    sex: str | None
    who_guideline: str | None
    has_t1gd: bool
    has_t1eg: bool
    has_t1tse: bool
    has_t2star: bool
    has_t2tse: bool
    has_flair: bool
    has_adc: bool
    has_ct: bool
    has_gtv: bool
    gtv_type: str | None
    has_rtdose: bool
    has_rtstruct_oars: bool
    has_rtplan: bool
    prescription_dose_gy: float | None
    fractions_number: int | None
    mri_machine: str | None
    ct_machine: str | None
    treatment_machine: str | None
    tps: str | None
    segmentation_ready: bool
    adc_ready: bool
    dose_inspection_ready: bool
    rt_reopt_ready: bool
    clinical_plan_reconstruction_ready: bool
    matched_e04a_base_eligible: bool
    eligibility_class: str
    exclusion_reason_code: str | None


def _to_bool(val: Any) -> bool:
    num = pd.to_numeric(val, errors="coerce")
    return bool(pd.notna(num) and int(num) == 1)


def _to_opt_str(val: Any) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    return s if s and s.lower() != "nan" else None


def build_cfb_gbm_availability_matrix(
    *,
    clinical_tsv: Path,
    treatment_tsv: Path,
    mri_avail_tsv: Path,
    ct_avail_tsv: Path,
    tx_img_avail_tsv: Path,
) -> tuple[list[CfbPatientMatrixRow], dict[str, Any]]:
    """Compute exact baseline (`t0`) patient-level intersection across all 264 CFB-GBM patients."""
    clin = pd.read_csv(clinical_tsv, sep="\t")
    tx = pd.read_csv(treatment_tsv, sep="\t")
    mri = pd.read_csv(mri_avail_tsv, sep="\t")
    ct = pd.read_csv(ct_avail_tsv, sep="\t")
    txi = pd.read_csv(tx_img_avail_tsv, sep="\t")

    mri_t0 = mri[mri["temporality"].astype(str).str.lower() == "t0"].drop_duplicates("id_patient")
    ct_t0 = ct[ct["temporality"].astype(str).str.lower() == "t0"].drop_duplicates("id_patient")
    txi_t0 = txi[txi["temporality"].astype(str).str.lower() == "t0"].drop_duplicates("id_patient")

    merged = (
        clin.merge(tx, on="id_patient", how="left")
        .merge(mri_t0, on="id_patient", how="left", suffixes=("", "_mri"))
        .merge(ct_t0[["id_patient", "ct", "ct_machine"]], on="id_patient", how="left")
        .merge(
            txi_t0[["id_patient", "gtv", "gtv_type", "rtdose", "treatment_machine", "tps"]],
            on="id_patient",
            how="left",
        )
        .sort_values("id_patient")
    )

    rows: list[CfbPatientMatrixRow] = []
    summary_counts: dict[str, int] = {
        "total_patients": len(merged),
        "t0_t1gd": 0,
        "t0_flair": 0,
        "t0_adc": 0,
        "t0_ct": 0,
        "t0_gtv": 0,
        "t0_gtv_human": 0,
        "t0_gtv_generated": 0,
        "t0_rtdose": 0,
        "t0_rtstruct_oars": 0,
        "t0_rtplan": 0,
        "t0_mri_t1gd_flair_adc": 0,
        "dose_inspection_ready": 0,
        "matched_e04a_base_with_flair": 0,
        "matched_e04a_base_human_gtv": 0,
        "matched_e04a_base_no_flair_req": 0,
        "rt_reopt_ready_at_intake": 0,
        "clinical_plan_reconstruction_ready": 0,
        "ineligible_for_e04a": 0,
    }

    for _, r in merged.iterrows():
        pid = int(r["id_patient"])
        subj_code = f"CFB-GBM-{pid:03d}"
        case_code = f"{subj_code}-T0"

        age_val = pd.to_numeric(r.get("age_at_t0 (years)"), errors="coerce")
        age_years = float(age_val) if pd.notna(age_val) else None
        sex = _to_opt_str(r.get("gender"))
        who_guideline = _to_opt_str(r.get("who_guideline"))

        has_t1gd = _to_bool(r.get("t1gd"))
        has_t1eg = _to_bool(r.get("t1eg"))
        has_t1tse = _to_bool(r.get("t1tse"))
        has_t2star = _to_bool(r.get("t2star"))
        has_t2tse = _to_bool(r.get("t2tse"))
        has_flair = _to_bool(r.get("flair"))
        has_adc = _to_bool(r.get("adc"))
        has_ct = _to_bool(r.get("ct"))
        has_gtv = _to_bool(r.get("gtv"))
        gtv_type = _to_opt_str(r.get("gtv_type"))
        has_rtdose = _to_bool(r.get("rtdose"))

        # CFB-GBM v4 distributes NIfTI MR/CT/GTV/RTDOSE without DICOM RTSTRUCT OARs or RTPLAN
        has_rtstruct_oars = False
        has_rtplan = False

        dose_val = pd.to_numeric(r.get("dose (Gy)"), errors="coerce")
        dose_gy = float(dose_val) if pd.notna(dose_val) else None
        fx_val = pd.to_numeric(r.get("fractions_number"), errors="coerce")
        fractions = int(fx_val) if pd.notna(fx_val) else None

        seg_ready = has_t1gd and has_flair
        adc_ready = has_adc
        dose_insp_ready = has_ct and has_gtv and has_rtdose
        # Cannot claim rt_reopt_ready until OAR contours exist in CT space and geometry is verified
        rt_reopt_ready = False
        clin_recon_ready = has_rtplan

        matched_e04a = has_t1gd and has_flair and has_adc and has_ct and has_gtv and has_rtdose
        matched_no_flair = has_t1gd and has_adc and has_ct and has_gtv and has_rtdose

        if matched_e04a:
            elig_class = "e04a_candidate_pending_oar_and_geometry"
            excl_code = None
        elif dose_insp_ready:
            elig_class = "dose_inspection_only"
            excl_code = "MISSING_BASELINE_ADC_OR_FLAIR"
        else:
            elig_class = "ineligible"
            missing = []
            if not has_ct:
                missing.append("CT")
            if not has_rtdose:
                missing.append("RTDOSE")
            if not has_gtv:
                missing.append("GTV")
            if not has_adc:
                missing.append("ADC")
            excl_code = f"MISSING_{'_'.join(missing)}" if missing else "INCOMPLETE_RT_INPUTS"

        summary_counts["t0_t1gd"] += int(has_t1gd)
        summary_counts["t0_flair"] += int(has_flair)
        summary_counts["t0_adc"] += int(has_adc)
        summary_counts["t0_ct"] += int(has_ct)
        summary_counts["t0_gtv"] += int(has_gtv)
        summary_counts["t0_gtv_human"] += int(has_gtv and gtv_type == "humanSegmentation")
        summary_counts["t0_gtv_generated"] += int(has_gtv and gtv_type == "genSegmentation")
        summary_counts["t0_rtdose"] += int(has_rtdose)
        summary_counts["t0_mri_t1gd_flair_adc"] += int(has_t1gd and has_flair and has_adc)
        summary_counts["dose_inspection_ready"] += int(dose_insp_ready)
        summary_counts["matched_e04a_base_with_flair"] += int(matched_e04a)
        summary_counts["matched_e04a_base_human_gtv"] += int(
            matched_e04a and gtv_type == "humanSegmentation"
        )
        summary_counts["matched_e04a_base_no_flair_req"] += int(matched_no_flair)
        summary_counts["ineligible_for_e04a"] += int(not matched_e04a)

        rows.append(
            CfbPatientMatrixRow(
                patient_id=pid,
                subject_code=subj_code,
                case_code=case_code,
                age_years=age_years,
                sex=sex,
                who_guideline=who_guideline,
                has_t1gd=has_t1gd,
                has_t1eg=has_t1eg,
                has_t1tse=has_t1tse,
                has_t2star=has_t2star,
                has_t2tse=has_t2tse,
                has_flair=has_flair,
                has_adc=has_adc,
                has_ct=has_ct,
                has_gtv=has_gtv,
                gtv_type=gtv_type,
                has_rtdose=has_rtdose,
                has_rtstruct_oars=has_rtstruct_oars,
                has_rtplan=has_rtplan,
                prescription_dose_gy=dose_gy,
                fractions_number=fractions,
                mri_machine=_to_opt_str(r.get("mri_machine")),
                ct_machine=_to_opt_str(r.get("ct_machine")),
                treatment_machine=_to_opt_str(r.get("treatment_machine")),
                tps=_to_opt_str(r.get("tps")),
                segmentation_ready=seg_ready,
                adc_ready=adc_ready,
                dose_inspection_ready=dose_insp_ready,
                rt_reopt_ready=rt_reopt_ready,
                clinical_plan_reconstruction_ready=clin_recon_ready,
                matched_e04a_base_eligible=matched_e04a,
                eligibility_class=elig_class,
                exclusion_reason_code=excl_code,
            )
        )

    summary = {
        "dataset": "CFB-GBM",
        "version": "v4",
        "doi": "10.7937/v9pn-2f72",
        "counts": summary_counts,
        "governance_note": (
            "CFB-GBM v4 ships skull-stripped MR/CT/GTV/RTDOSE NIfTI volumes without DICOM "
            "RTSTRUCT OAR contours or RTPLAN beam definitions. Therefore rt_reopt_ready remains "
            "False until OAR contours (brainstem, chiasm, optic nerves, normal brain) are "
            "supplied/segmented in CT space and MRI-to-CT geometry is verified."
        ),
        "source_checksums": {
            clinical_tsv.name: sha256_file(clinical_tsv),
            treatment_tsv.name: sha256_file(treatment_tsv),
            mri_avail_tsv.name: sha256_file(mri_avail_tsv),
            ct_avail_tsv.name: sha256_file(ct_avail_tsv),
            tx_img_avail_tsv.name: sha256_file(tx_img_avail_tsv),
        },
    }
    return rows, summary


def ingest_cfb_gbm_matrix_to_postgres(
    session: Session,
    *,
    clinical_tsv: Path,
    treatment_tsv: Path,
    mri_avail_tsv: Path,
    ct_avail_tsv: Path,
    tx_img_avail_tsv: Path,
    export_dir: Path | None = None,
) -> dict[str, Any]:
    """Persist CFB-GBM v4 dataset, manifest artifacts, and all 264 baseline T0 availability cases."""
    rows, summary = build_cfb_gbm_availability_matrix(
        clinical_tsv=clinical_tsv,
        treatment_tsv=treatment_tsv,
        mri_avail_tsv=mri_avail_tsv,
        ct_avail_tsv=ct_avail_tsv,
        tx_img_avail_tsv=tx_img_avail_tsv,
    )

    dataset = session.scalar(
        select(Dataset).where(Dataset.name == "CFB-GBM", Dataset.version == "v4")
    )
    if dataset is None:
        dataset = Dataset(
            name="CFB-GBM",
            version="v4",
            doi="10.7937/v9pn-2f72",
            access_tier="public_open",
            license_id="CC-BY-4.0",
            usage_policy_url="https://www.cancerimagingarchive.net/collection/cfb-gbm/",
            policy_version="TCIA-v4-2026-09-09",
            cloud_export_allowed=True,
            allowed_compute_locations=["local_windows", "colab_gpu", "colab_cpu"],
            redistribution_allowed=True,
            approval_reference="TCIA Public Open Access (CC-BY-4.0)",
            metadata_jsonb={
                "source_format": "nifti_direct",
                "availability_summary": summary["counts"],
                "governance_note": summary["governance_note"],
            },
        )
        session.add(dataset)
        session.flush()
    else:
        dataset.metadata_jsonb = {
            **dataset.metadata_jsonb,
            "availability_summary": summary["counts"],
            "governance_note": summary["governance_note"],
        }

    for art_type, fpath in [
        ("tcia_cfb_clinical_tsv", clinical_tsv),
        ("tcia_cfb_treatment_tsv", treatment_tsv),
        ("tcia_cfb_mri_availability_tsv", mri_avail_tsv),
        ("tcia_cfb_ct_availability_tsv", ct_avail_tsv),
        ("tcia_cfb_tx_imaging_availability_tsv", tx_img_avail_tsv),
    ]:
        skey = f"AI-LATS/datasets/CFB-GBM/manifests/{fpath.name}"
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
                    mime_type="text/tab-separated-values",
                    is_immutable=True,
                    metadata_jsonb={"dataset": "CFB-GBM", "version": "v4"},
                )
            )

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
    for row in rows:
        subj = subject_cache.get(row.subject_code)
        if subj is None:
            subj = Subject(
                dataset_id=dataset.id,
                external_subject_id=row.subject_code,
                age_years=row.age_years,
                sex=row.sex,
                diagnosis="Glioblastoma",
                who_grade="4",
                idh_status="unknown",
                metadata_jsonb={"who_guideline": row.who_guideline},
            )
            session.add(subj)
            session.flush()
            subject_cache[row.subject_code] = subj
            subjects_created += 1

        ckey = (subj.id, "T0")
        case = case_cache.get(ckey)
        matrix_meta = {
            "availability_t0": {
                "t1gd": row.has_t1gd,
                "t1eg": row.has_t1eg,
                "t1tse": row.has_t1tse,
                "t2star": row.has_t2star,
                "t2tse": row.has_t2tse,
                "flair": row.has_flair,
                "adc": row.has_adc,
                "ct": row.has_ct,
                "gtv": row.has_gtv,
                "gtv_type": row.gtv_type,
                "rtdose": row.has_rtdose,
                "rtstruct_oars": row.has_rtstruct_oars,
                "rtplan": row.has_rtplan,
            },
            "treatment": {
                "prescription_dose_gy": row.prescription_dose_gy,
                "fractions_number": row.fractions_number,
                "mri_machine": row.mri_machine,
                "ct_machine": row.ct_machine,
                "treatment_machine": row.treatment_machine,
                "tps": row.tps,
            },
            "eligibility_class": row.eligibility_class,
            "matched_e04a_base_eligible": row.matched_e04a_base_eligible,
        }
        inclusion = "included" if row.matched_e04a_base_eligible else "excluded"

        if case is None:
            case = Case(
                subject_id=subj.id,
                case_code=row.case_code,
                timepoint_label="T0",
                treatment_status="unknown",
                cohort_inclusion_status=inclusion,
                exclusion_reason_code=row.exclusion_reason_code,
                segmentation_ready=row.segmentation_ready,
                adc_ready=row.adc_ready,
                dose_inspection_ready=row.dose_inspection_ready,
                rt_reopt_ready=row.rt_reopt_ready,
                clinical_plan_reconstruction_ready=row.clinical_plan_reconstruction_ready,
                metadata_jsonb=matrix_meta,
            )
            session.add(case)
            case_cache[ckey] = case
            cases_created += 1

    session.commit()

    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        (export_dir / "cfb_gbm_v4_matrix_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        pd.DataFrame([row.__dict__ for row in rows]).to_csv(
            export_dir / "cfb_gbm_v4_availability_matrix.csv", index=False
        )

    return {
        "dataset_id": str(dataset.id),
        "subjects_created": subjects_created,
        "cases_created": cases_created,
        "summary": summary,
    }
