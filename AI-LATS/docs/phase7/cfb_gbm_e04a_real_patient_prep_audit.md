# AI-LATS Phase 7 (E04a) — CFB-GBM v4 Real-Patient Preparation & Gate Audit

> **Strict Governance Status:** `rt_reopt_ready = 0 / 93` · `clinical_plan_reconstruction_ready = 0 / 264`. No real-patient E04a replanning has been started. All 93 candidates remain ineligible until physical CT HU/FOV, calibrated ADC units, and QA'd cranial OAR contours pass `radiotherapy/validation/e04a_case_gate.py`.

## 1. Direct Evidence from CFB-GBM v4 Package `1345` & Author Preprocessing Code

Inspected official TCIA Package `1345` (`/CFB-GBM/004/t0` and `/CFB-GBM/006/t0` over HTTPS) and the official author repository (`https://github.com/AurelienCD/CFB-GBM`, `02_CTtoMRI.ipynb` and `brain_mask_generation.ipynb`):

| Finding | Direct Evidence | Impact on E04a Replanning |
| :--- | :--- | :--- |
| **CT resampled to T1Gd MRI FOV** | `02_CTtoMRI.ipynb` resamples CT onto `fixed_image = T1Gd` via `sitkLinear` with `DefaultPixelValue = -1000 HU` | **Hard FOV gate required:** verify external `BODY` contour is not truncated at axial borders across `PTV ± 15 mm` before `matRad` photon transport |
| **Zero individual OAR `RTSTRUCT` contours shipped** | Package `1345` ships only `{id}_t0_gtv.nii.gz` (`~120 KB`) and HD-BET `{id}_t0_brain_mask.nii.gz` (`~205 KB`) | **All 93 cases blocked** until the complete **7-structure planning contract** (`1 Target: GTV` + `1 External: BODY` + `5 Cranial OARs: Brain [for NormalBrain = Brain \ PTV], Brainstem, OpticChiasm, OpticNerve_L, OpticNerve_R`) is verified & visually QA'd in 3D Slicer |
| **Zero DICOM `RTPLAN` files shipped** | Package `1345` ships resampled `{id}_t0_rtdose.nii.gz` (`138–407 MB`) only; zero beam/MLC `RTPLAN` | `clinical_plan_reconstruction_ready = 0` permanently for CFB-GBM; Entity 1 = retrospective `RTDOSE` inspection only; Plan A & Plan B must both be freshly optimized in `matRad v3.2.3` |
| **ADC units unverified until file pull** | `{id}_t0_adc.nii.gz` (`32–36 MB`, Siemens Aera 1.5T) present in `93/93` | Must pass physical-unit check (`[0.0002, 0.0040] mm²/s`) before E03/E04a BTV generation |
| **Per-patient storage sizing** | `004/t0` = `795 MB` full (`153.5 MB` CT+ADC+GTV+brain_mask); `006/t0` = `593 MB` full (`153.3 MB` minimal) | Minimal `52`-patient Stupp subset ≈ **`8.1 GB`** (`~21.8 GB` including clinical `RTDOSE`) |

## 2. Stratified Candidate Priority Queue (`93` Matched Patients)

| Priority Tier | Regimen | Patients | Clinical TPS Breakdown | E04a Role | Current `rt_reopt_ready` |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **Tier 1 (Primary)** | `60.0 Gy / 30 fx` (Stupp) | **52** | `PRECISION` (32), `ECLIPSE` (18), `RS` (2) | Primary uniform-fractionation Plan A vs. Plan B cohort | **0** *(awaiting CT/OAR/ADC QA)* |
| **Tier 2 (Secondary)** | `40.05 Gy / 15 fx` (Hypo) | **35** | `PRECISION` / `ECLIPSE` / `RS` | Separate fractionation-locked sensitivity cohort (never pooled with 30 fx in LQ/TCP) | **0** *(awaiting CT/OAR/ADC QA)* |
| **Excluded** | Non-standard (`59.4/33`, `50.4/28`, `25/5`) | **6** | Mixed | Excluded from standard uniform-fractionation comparison | **0** *(ineligible)* |

## 3. Automated E04a Eligibility Gate Verification (`8 / 8 PASSED`)

Verified `AI-LATS/radiotherapy/validation/e04a_case_gate.py` on synthetic cranial fixtures:
- `valid_complete_case_no_rtplan`: `rt_reopt_ready=True`, `dose_inspection_ready=True`, `clinical_plan_reconstruction_ready=False` (**PASS**)
- `raw_cfb_missing_oars_blocked`: hard-blocked (`MISSING_REQUIRED_OARS_OR_TARGETS`) (**PASS**)
- `skull_stripped_ct_blocked`: hard-blocked (`CT_MISSING_CRANIAL_BONE`) (**PASS**)
- `truncated_axial_fov_blocked`: hard-blocked (`CT_FOV_TRUNCATED_IN_BEAM_PLANE`) (**PASS**)
- `normalized_non_hu_ct_blocked`: hard-blocked (`CT_HU_AIR_INVALID`) (**PASS**)
- `uncalibrated_adc_units_blocked`: hard-blocked (`ADC_UNITS_NOT_PHYSICAL_MM2S`) (**PASS**)
- `affine_mismatched_oar_blocked`: hard-blocked (`STRUCTURE_AFFINE_MISMATCH`) (**PASS**)
- `non_standard_regimen_blocked`: hard-blocked (`REGIMEN_NOT_ELIGIBLE_FOR_STANDARD_E04A`) (**PASS**)
