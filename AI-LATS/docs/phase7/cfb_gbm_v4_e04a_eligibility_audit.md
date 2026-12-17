# CFB-GBM v4 Patient-Level E04a Radiotherapy Eligibility Audit

> **Pre-Download Governance Gate:** Audited directly from official TCIA CFB-GBM v4 TSV availability tables (`DOI: 10.7937/v9pn-2f72`) prior to bulk volume download (`208 GB`). Do **not** start E04a bulk replanning until OAR contours, CT HU coverage, ADC units, and MRI-to-CT registration are verified on actual candidate cases.

## 1. Three-Tier Radiotherapy Readiness Separation (`264` Patients at Baseline `t0`)

| Eligibility Tier / Modality Intersection | Patient Count | Interpretation |
| :--- | :---: | :--- |
| Total CFB-GBM v4 patients (`t0`) | **264** | Official collection baseline |
| `dose_inspection_ready` (`CT + GTV + RTDOSE`) | **194** | Retrospective clinical `RTDOSE` inspection ONLY — **NOT** replanning cases |
| Matched E04a Base (`T1Gd + FLAIR + ADC + CT + GTV + RTDOSE`) | **93** | `100%` (`93/93`) have `humanSegmentation` GTV |
| Matched E04a Stupp Protocol (`60.0 Gy / 30 fx`) | **52** | Fractionation-matched to standard GBM E04a SIB prescription |
| **`rt_reopt_ready`** (verified CT + OARs + ADC + MRI-CT fusion) | **0** | Blocked pending OAR contours (`Brainstem`, `Chiasm`, `Optic Nerves`), CT FOV/HU check & ADC unit audit |
| **`clinical_plan_reconstruction_ready`** (`RTPLAN`) | **0** | CFB-GBM v4 does not include DICOM `RTPLAN` beam geometry |

## 2. Prescription Regimen & Scanner Breakdown Across the `93` Matched Candidates

| Clinical Prescription Regimen | Matched Patients (n = 93) |
| :--- | :---: |
| `60.0 Gy / 30 fx` | 52 |
| `40.05 Gy / 15 fx` | 35 |
| `59.4 Gy / 33 fx` | 4 |
| `25.0 Gy / 5 fx` | 1 |
| `50.4 Gy / 28 fx` | 1 |

- **CT Scanners:** {'BIGBORE': 93}
- **MRI Scanners:** {'AERA (1.5T)': 93}
- **Clinical TPS:** {'PRECISION': 51, 'ECLIPSE': 39, 'RS': 3}

## 3. Mandatory Prerequisites Before Promoting Any Candidate to `rt_reopt_ready = True`

1. CFB-GBM v4 distributes preprocessed NIfTI files (CT, MRI, GTV, RTDOSE) without individual brainstem/chiasm/optic-nerve DICOM RTSTRUCT contours.
2. CFB-GBM v4 does not ship DICOM RTPLAN beam geometry; therefore original clinical plans cannot be reconstructed (clinical_plan_reconstruction_ready = 0).
3. Before promoting any of the 93 matched patients to rt_reopt_ready = True, AI-LATS must: (1) inspect actual NIfTI CT HU calibration & field-of-view coverage, (2) verify MRI-to-CT spatial alignment / rigid fusion residuals, (3) verify physical ADC units/scaling on CFB-GBM DWI/ADC, and (4) obtain or generate & visually QA cranial OAR masks (Brainstem, Optic Chiasm, Optic Nerves) + BODY contour on CT.
