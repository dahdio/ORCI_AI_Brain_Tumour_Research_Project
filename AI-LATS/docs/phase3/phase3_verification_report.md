# AI-LATS Phase 3 — Verification & Exit-Gate Report

> **Research Prototype Notice:** AI-LATS is an in-silico computational research prototype on publicly available TCIA collections (`UCSF-PDGM` v5 & `CFB-GBM` v4). All outputs are strictly for computational research evaluation and **not for clinical treatment decisions**.

**Status:** **PASSED (Exit Gate Closed)**  
**Environment:** Native Windows 11 Pro · PostgreSQL 19.0 (`ailats_dev`) · Python 3.13.17 (`nibabel 5.5.0`, `SimpleITK`, `pydicom`, `scipy`, `pandas`) · Google Drive 5 TB (`/AI-LATS/`)

---

## 1. Official TCIA Cohort Audit & CLAIM Flow (Live PostgreSQL 19)

### 1.1 UCSF-PDGM v5 (`DOI: 10.7937/tcia.bdgf-8v37`, `public_open`, `CC-BY-4.0`)
Parsed directly from official `UCSF-PDGM-metadata_v5.csv` (501 rows) and `UCSF-PDGM_ADC_scale_factors.csv` (495 exams, normalizing 3-digit `UCSF-PDGM-004` ↔ 4-digit `UCSF-PDGM-0004` IDs):

| CLAIM Cohort Step | Count | PostgreSQL `exclusion_reason_code` |
| :--- | ---: | :--- |
| Total official v5 metadata rows | **501** | — |
| Follow-up re-imaging rows (`_FU*`) | **6** | `FOLLOWUP_SCAN` |
| Unique baseline (`T0`) diffuse-glioma subjects | **495** | — |
| Excluded non-GBM WHO 2021 histology *(includes 28 Grade 4 IDH-mutant Astrocytomas)* | **127** | `NON_GBM_DIAGNOSIS` |
| Excluded pediatric (`Age < 18`) | **0** | `PEDIATRIC_UNDER_18` |
| Excluded missing per-exam ADC scale factor | **0** | `MISSING_ADC_SCALE` |
| **Included Baseline Adult Glioblastoma, IDH-wildtype (`T0`)** | **368** | `included` (`313` treatment-naïve, `55` biopsy-prior) |

**Official Per-Exam ADC Scale-Factor Regimes Across the 368 Included Adult GBM Cases** *(13 orders of magnitude — proving single-application physical calibration is mandatory)*:
- `1e-6` (`10⁻⁶ mm²/s`, vendor integer convention): **186** cases
- `1.0` (`mm²/s`, no conversion): **147** cases
- `1e6` (`m²/s`): **34** cases
- `1e-7` (`10⁻⁷ mm²/s`, non-standard): **1** case

### 1.2 CFB-GBM v4 Patient-Level `T0` Availability Matrix (`DOI: 10.7937/v9pn-2f72`)
Parsed directly from official v4 TSV tables across all **264 patients** BEFORE bulk volume downloads (`208 GB` archive):

| Baseline (`t0`) Criterion / Flag | Patient Count |
| :--- | ---: |
| Total CFB-GBM v4 patients (`t0`) | **264** |
| `T1Gd` / `FLAIR` / `ADC` | **264** / **255** / **129** |
| `CT` / `GTV` / `RTDOSE` | **195** / **261** (`191` human, `70` generated) / **194** |
| `T1Gd + FLAIR + ADC` | **122** |
| `dose_inspection_ready` (`CT + GTV + RTDOSE`) | **194** |
| **Matched E04a Base (`T1Gd + FLAIR + ADC + CT + GTV + RTDOSE`)** | **93** *(100% have `humanSegmentation` GTV!)* |
| Matched E04a without requiring FLAIR (`T1Gd + ADC + CT + GTV + RTDOSE`) | **97** |
| `rt_reopt_ready` at tabular intake *(CFB-GBM v4 NIfTIs lack DICOM RTSTRUCT OARs)* | **0** *(explicitly gated until OARs + MRI-CT alignment verified)* |
| `clinical_plan_reconstruction_ready` *(CFB-GBM v4 ships no DICOM RTPLAN)* | **0** |

---

## 2. Stratified 10-Case UCSF-PDGM Pilot, Geometry QC & Empirical Storage Forecast

Ten adult IDH-wildtype, treatment-naïve GBM cases spanning all 3 major ADC scale regimes (`1.0`: `0004, 0005, 0007, 0008`; `1e-6`: `0106, 0152, 0154, 0155`; `1e6`: `0176, 0178`) were downloaded (`112.98 MB`, 50 real NIfTI volumes), inspected via `UcsfPdgmNiftiAdapter`, verified for 3D geometry & mask integrity, and ingested into PostgreSQL 19:

- **Physical Geometry QC (`10/10` PASSED):** All 10 cases share `240 × 240 × 155`, `1.0 × 1.0 × 1.0 mm`, **`LPS`** orientation, exact matching 4×4 affines, and discrete reference mask labels `[0, 1, 2, 4]`.
- **Honest Readiness Tracking:** `segmentation_ready = True` for all 10 cases; `adc_ready = False` until authentic TCIA Faspex `_ADC.nii.gz` files are pulled via the Phase 3 Colab CPU Faspex staging notebook ([01_colab_stage_ucsf_pdgm_10case_pilot.ipynb](../../scripts/phase3/01_colab_stage_ucsf_pdgm_10case_pilot.ipynb)) — synthetic ADC is never fabricated onto real patients.
- **Empirical Storage Forecast** ([empirical_storage_forecast.json](manifests/empirical_storage_forecast.json)):
  - Measured structural NIfTIs + mask: **`11.30 MB/case`** (`112.98 MB` for 10 cases; add ~`9.0 MB/case` for raw + calibrated + normalized dual-ADC once pulled from Faspex).
  - Full 368-case Adult GBM cohort + 5-fold nnU-Net V2 preprocessed/checkpoints + SegResNet + 93-case E04a CFB-GBM RT simulation: **`37.33 GB`** (+ ~`3.3 GB` dual-ADC = **`~40.6 GB`** total, `< 0.8%` of 5 TB Google Drive).
  - Peak Colab training workspace (`/content/work/`): **`~12.9 GB`** (fits comfortably inside standard Colab T4/L4 ~112 GB VM disk).

---

## 3. Source Adapters, Dual-ADC Calibration, Phantom & Diagram 03

- **NIfTI-Direct Adapter:** `AI-LATS/pipelines/adapters/ucsf_pdgm_nifti.py` (reads supplied `.nii.gz` directly, sanitizes NIfTI `NaN` `scl_slope`/`scl_inter` for strict Postgres `JSONB`, never assumes DICOM, never zero-fills).
- **DICOM / DICOM-RT Adapter:** `AI-LATS/pipelines/adapters/dicom_source.py` (`pydicom` inspection of `MR`, `CT`, `RTSTRUCT` OAR ROI names, `RTDOSE` `DoseGridScaling`, `RTPLAN` beams + versioned `dcm2niix` provenance wrapper).
- **SimpleITK Registration (`registration.py`):** `sitkLinear`/`sitkBSpline` for intensity volumes; **`sitkNearestNeighbor` ONLY** for discrete labelmaps with post-resample label-subset assertion.
- **Dual-ADC Calibration (`adc_calibration.py`):** Applies per-exam `ADC_scale_factor` **once** (`adc_calibrated_mm2s.nii.gz`, NIfTI `descrip` double-scaling guard, finite-voxel `>= 99%`, parenchyma median `[0.0002, 0.0040] mm²/s`), kept strictly separate from `adc_ml_normalized.nii.gz`.
- **Asymmetric 3D Phantom (`phantom.py`):** Generated at `F:\ailats_data\phantoms\asym_v1\` (`128 × 128 × 96`, `1 mm` isotropic, **`RAS`** affine, distinct `+X/+Y/+Z` sphere, `-X/-Y/-Z` bar, multi-label tumour `{0, 1, 2, 4}`, raw `1e-6` ADC) for Phase 4 Cornerstone3D orientation verification.
- **Diagram 03:** `Docs/Essential diagrams/03_imaging_acquisition_preprocessing.drawio` (XML-validated).

---

## 4. Full Regression & Exit-Gate Test Suite (`22 passed in 15.88s`)

All 22 tests across Phase 2 (`11/11`) and Phase 3 (`11/11`) passed live against **PostgreSQL 19.0 (`ailats_dev`)** and **Memurai 4.3.2**:
- Unit (`AI-LATS/tests/unit/test_phase3_pipelines.py`): `7/7` passed (ID normalization, asymmetric RAS phantom, dual-ADC single-application + double-scaling/normalized/range/missing guards, geometry QC no-zero-fill & affine rejection, SimpleITK nearest-neighbour discrete label preservation, DICOM + RTSTRUCT adapter, empirical storage sizing).
- Live Exit-Gate (`AI-LATS/tests/integration/test_phase3_exit_gate.py`): `4/4` passed (UCSF-PDGM v5 CLAIM counts + 10 pilot cases in Postgres, CFB-GBM v4 availability matrix & governance flags in Postgres, empirical forecast + phantom validation, `AdcCalibration` + `ArtifactLineage` composite FK persistence).
