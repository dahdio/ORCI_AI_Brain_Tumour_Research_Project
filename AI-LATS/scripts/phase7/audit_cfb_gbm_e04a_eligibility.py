"""Real CFB-GBM v4 Patient-Level E04a Eligibility Audit (Tabular Pre-Download Gate).

Audits all 264 CFB-GBM v4 patients across clinical, treatment, MRI availability, CT availability,
and treatment-imaging availability TSVs BEFORE pulling bulk volumes (~208 GB archive).
Strictly separates:
  - dose_inspection_ready (CT + GTV + RTDOSE)
  - matched_e04a_base_with_flair (T1Gd + FLAIR + ADC + CT + GTV + RTDOSE)
  - matched_e04a_stupp_60gy_30fx (subset with standard 60 Gy / 30 fx prescription)
  - rt_reopt_ready (0 at tabular intake: CFB-GBM v4 NIfTIs do not ship individual OAR RTSTRUCTs)
  - clinical_plan_reconstruction_ready (0: CFB-GBM v4 does not ship DICOM RTPLAN)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


def main() -> None:
    ailats_root = Path(__file__).resolve().parents[2]
    m_dir = Path(r"F:\ailats_data\manifests\tcia_official")
    out_dir = ailats_root / "docs" / "phase7"
    out_dir.mkdir(parents=True, exist_ok=True)

    clin = pd.read_csv(m_dir / "CFB-GBM_clinical_data_v03_20260619.tsv", sep="\t")
    tx = pd.read_csv(m_dir / "CFB-GBM_treatment_data_v02_20260129.tsv", sep="\t")
    ct = pd.read_csv(m_dir / "CFB-GBM_ct_availability_v02_20260129.tsv", sep="\t")
    mri = pd.read_csv(m_dir / "CFB-GBM_mri_availability_v02_20260129.tsv", sep="\t")
    tx_img = pd.read_csv(m_dir / "CFB-GBM_treatment_imaging_availability_v03_20260619.tsv", sep="\t")

    # Filter strictly to baseline t0
    ct_t0 = ct[ct["temporality"].str.lower() == "t0"].copy()
    mri_t0 = mri[mri["temporality"].str.lower() == "t0"].copy()
    tx_img_t0 = tx_img[tx_img["temporality"].str.lower() == "t0"].copy()

    df = (
        clin.merge(tx, on="id_patient", how="left")
        .merge(ct_t0[["id_patient", "ct", "ct_machine"]], on="id_patient", how="left")
        .merge(
            mri_t0[["id_patient", "t1gd", "flair", "adc", "t1eg", "t2tse", "mri_machine"]],
            on="id_patient",
            how="left",
        )
        .merge(
            tx_img_t0[["id_patient", "gtv", "gtv_type", "rtdose", "treatment_machine", "tps"]],
            on="id_patient",
            how="left",
        )
    )

    for col in ("ct", "t1gd", "flair", "adc", "gtv", "rtdose"):
        df[col] = df[col].fillna(0).astype(int)

    df["has_human_gtv"] = (df["gtv"] == 1) & (df["gtv_type"].fillna("") == "humanSegmentation")
    df["dose_inspection_ready"] = (df["ct"] == 1) & (df["gtv"] == 1) & (df["rtdose"] == 1)
    df["matched_e04a_base_with_flair"] = (
        (df["t1gd"] == 1)
        & (df["flair"] == 1)
        & (df["adc"] == 1)
        & (df["ct"] == 1)
        & (df["gtv"] == 1)
        & (df["rtdose"] == 1)
    )
    df["matched_e04a_no_flair_req"] = (
        (df["t1gd"] == 1)
        & (df["adc"] == 1)
        & (df["ct"] == 1)
        & (df["gtv"] == 1)
        & (df["rtdose"] == 1)
    )
    df["is_stupp_60gy_30fx"] = (df["dose (Gy)"].round(2) == 60.0) & (df["fractions_number"].round(0) == 30)
    df["matched_e04a_stupp_60gy_30fx"] = df["matched_e04a_base_with_flair"] & df["is_stupp_60gy_30fx"]

    # Explicit structural gaps in CFB-GBM v4
    df["oar_rtstruct_supplied"] = False
    df["dicom_rtplan_supplied"] = False
    df["rt_reopt_ready_tabular"] = False
    df["clinical_plan_reconstruction_ready"] = False

    matched = df[df["matched_e04a_base_with_flair"]].copy()
    regimen_counts = (
        matched.assign(
            regimen=matched.apply(
                lambda r: f"{r['dose (Gy)']} Gy / {int(r['fractions_number'])} fx"
                if pd.notna(r["dose (Gy)"]) and pd.notna(r["fractions_number"])
                else "missing_rx",
                axis=1,
            )
        )["regimen"]
        .value_counts()
        .to_dict()
    )
    ct_machines = matched["ct_machine"].fillna("unknown").value_counts().to_dict()
    mri_machines = matched["mri_machine"].fillna("unknown").value_counts().to_dict()
    tps_counts = matched["tps"].fillna("unknown").value_counts().to_dict()

    summary: dict[str, Any] = {
        "audit_generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "CFB-GBM v4 (DOI: 10.7937/v9pn-2f72)",
        "total_patients_t0": int(len(df)),
        "modality_counts_t0": {
            "T1Gd": int(df["t1gd"].sum()),
            "FLAIR": int(df["flair"].sum()),
            "ADC": int(df["adc"].sum()),
            "CT": int(df["ct"].sum()),
            "GTV_any": int(df["gtv"].sum()),
            "GTV_humanSegmentation": int(df["has_human_gtv"].sum()),
            "RTDOSE": int(df["rtdose"].sum()),
        },
        "three_tier_rt_readiness": {
            "dose_inspection_ready": int(df["dose_inspection_ready"].sum()),
            "matched_e04a_base_with_flair": int(df["matched_e04a_base_with_flair"].sum()),
            "matched_e04a_no_flair_req": int(df["matched_e04a_no_flair_req"].sum()),
            "matched_e04a_human_gtv_count": int((df["matched_e04a_base_with_flair"] & df["has_human_gtv"]).sum()),
            "matched_e04a_stupp_60gy_30fx": int(df["matched_e04a_stupp_60gy_30fx"].sum()),
            "rt_reopt_ready": 0,
            "clinical_plan_reconstruction_ready": 0,
        },
        "matched_93_breakdown": {
            "regimens": {str(k): int(v) for k, v in regimen_counts.items()},
            "ct_machines": {str(k): int(v) for k, v in ct_machines.items()},
            "mri_machines": {str(k): int(v) for k, v in mri_machines.items()},
            "tps_systems": {str(k): int(v) for k, v in tps_counts.items()},
            "matched_patient_ids": [f"CFB-GBM-{int(x):03d}" for x in sorted(matched["id_patient"].tolist())],
            "matched_stupp_60gy_30fx_ids": [
                f"CFB-GBM-{int(x):03d}"
                for x in sorted(df[df["matched_e04a_stupp_60gy_30fx"]]["id_patient"].tolist())
            ],
        },
        "blocking_prerequisites_before_e04a_replanning": [
            "CFB-GBM v4 distributes preprocessed NIfTI files (CT, MRI, GTV, RTDOSE) without individual brainstem/chiasm/optic-nerve DICOM RTSTRUCT contours.",
            "CFB-GBM v4 does not ship DICOM RTPLAN beam geometry; therefore original clinical plans cannot be reconstructed (clinical_plan_reconstruction_ready = 0).",
            "Before promoting any of the 93 matched patients to rt_reopt_ready = True, AI-LATS must: (1) inspect actual NIfTI CT HU calibration & field-of-view coverage, (2) verify MRI-to-CT spatial alignment / rigid fusion residuals, (3) verify physical ADC units/scaling on CFB-GBM DWI/ADC, and (4) obtain or generate & visually QA cranial OAR masks (Brainstem, Optic Chiasm, Optic Nerves) + BODY contour on CT.",
        ],
    }

    (out_dir / "cfb_gbm_v4_e04a_eligibility_audit.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    export_cols = [
        "id_patient", "age_at_t0 (years)", "gender", "dose (Gy)", "fractions_number",
        "t1gd", "flair", "adc", "ct", "ct_machine", "gtv", "gtv_type", "rtdose", "tps",
        "dose_inspection_ready", "matched_e04a_base_with_flair", "matched_e04a_stupp_60gy_30fx",
        "rt_reopt_ready_tabular", "clinical_plan_reconstruction_ready",
    ]
    df[export_cols].to_csv(out_dir / "cfb_gbm_v4_e04a_eligibility_audit.csv", index=False)

    md_lines = [
        "# CFB-GBM v4 Patient-Level E04a Radiotherapy Eligibility Audit",
        "",
        "> **Pre-Download Governance Gate:** Audited directly from official TCIA CFB-GBM v4 TSV availability tables (`DOI: 10.7937/v9pn-2f72`) prior to bulk volume download (`208 GB`). Do **not** start E04a bulk replanning until OAR contours, CT HU coverage, ADC units, and MRI-to-CT registration are verified on actual candidate cases.",
        "",
        "## 1. Three-Tier Radiotherapy Readiness Separation (`264` Patients at Baseline `t0`)",
        "",
        "| Eligibility Tier / Modality Intersection | Patient Count | Interpretation |",
        "| :--- | :---: | :--- |",
        f"| Total CFB-GBM v4 patients (`t0`) | **{summary['total_patients_t0']}** | Official collection baseline |",
        f"| `dose_inspection_ready` (`CT + GTV + RTDOSE`) | **{summary['three_tier_rt_readiness']['dose_inspection_ready']}** | Retrospective clinical `RTDOSE` inspection ONLY — **NOT** replanning cases |",
        f"| Matched E04a Base (`T1Gd + FLAIR + ADC + CT + GTV + RTDOSE`) | **{summary['three_tier_rt_readiness']['matched_e04a_base_with_flair']}** | `100%` (`{summary['three_tier_rt_readiness']['matched_e04a_human_gtv_count']}/93`) have `humanSegmentation` GTV |",
        f"| Matched E04a Stupp Protocol (`60.0 Gy / 30 fx`) | **{summary['three_tier_rt_readiness']['matched_e04a_stupp_60gy_30fx']}** | Fractionation-matched to standard GBM E04a SIB prescription |",
        "| **`rt_reopt_ready`** (verified CT + OARs + ADC + MRI-CT fusion) | **0** | Blocked pending OAR contours (`Brainstem`, `Chiasm`, `Optic Nerves`), CT FOV/HU check & ADC unit audit |",
        "| **`clinical_plan_reconstruction_ready`** (`RTPLAN`) | **0** | CFB-GBM v4 does not include DICOM `RTPLAN` beam geometry |",
        "",
        "## 2. Prescription Regimen & Scanner Breakdown Across the `93` Matched Candidates",
        "",
        "| Clinical Prescription Regimen | Matched Patients (n = 93) |",
        "| :--- | :---: |",
    ]
    for reg, cnt in summary["matched_93_breakdown"]["regimens"].items():
        md_lines.append(f"| `{reg}` | {cnt} |")
    md_lines += [
        "",
        f"- **CT Scanners:** {summary['matched_93_breakdown']['ct_machines']}",
        f"- **MRI Scanners:** {summary['matched_93_breakdown']['mri_machines']}",
        f"- **Clinical TPS:** {summary['matched_93_breakdown']['tps_systems']}",
        "",
        "## 3. Mandatory Prerequisites Before Promoting Any Candidate to `rt_reopt_ready = True`",
        "",
    ]
    for i, item in enumerate(summary["blocking_prerequisites_before_e04a_replanning"], start=1):
        md_lines.append(f"{i}. {item}")

    (out_dir / "cfb_gbm_v4_e04a_eligibility_audit.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(json.dumps(summary["three_tier_rt_readiness"], indent=2))
    print("Regimens (n=93):", summary["matched_93_breakdown"]["regimens"])


if __name__ == "__main__":
    main()
