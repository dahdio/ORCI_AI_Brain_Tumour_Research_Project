# AI-LATS Phase 9 Verification Report (5-Tier Verification, Adversarial Audit & Frozen E01–E04)

**Date:** 17 December 2026  
**Milestone:** Phase 9 — 5-Tier Verification, Adversarial Failure Testing, Patient-Level Biostatistics & CLAIM 2024 Audit  
**Status:** **PASSED — All 5 Verification Tiers Green & Frozen E01–E04 Manifests Committed**

---

## 1. 5-Tier Verification Test Suite Summary (`AI-LATS/tests/`)

| Tier | Directory | Scope Verified | Status |
| :---: | :--- | :--- | :---: |
| **Tier 1** | `tests/unit/` | Geometry, HMAC signing, LRU store, dual-ADC calibration, 4-channel ADR-004 guard, 3D spacing metrics, Q25/K-means habitats, BTV containment, MRI-CT rigid fusion, DICOM RTSTRUCT, `matRad` `.mat` adapter, locked DVH, SlicerRT cross-check, LQ+Poisson TCP, validated LKB NTCP, patient-level biostatistics & CLAIM 2024 | **PASSED (34/34)** |
| **Tier 2** | `tests/integration/` | Live FastAPI ↔ PostgreSQL 19 ↔ Transactional Outbox ↔ Memurai 4.3.2 Streams ↔ Local Worker ↔ Colab Manifest Bridge ↔ Workstation / Segmentation / E03 / E04 / Comparison APIs | **PASSED (20/20)** |
| **Tier 3** | `tests/data_contracts/` | Real staged **UCSF-PDGM** pilot NIfTI files (`240×240×155`, `1.0 mm` iso, `LPS`, exact 4×4 affine across `T1/T1ce/T2/FLAIR/MASK`, discrete labels `{0,1,2,4}`, SHA-256 match against PostgreSQL) + calibrated `mm²/s` physical-unit bounds | **PASSED (2/2)** |
| **Tier 4** | `tests/adversarial/` | All 9 mandatory adversarial failure & governance tests: (1) Corrupted SHA-256 rejection, (2) Duplicate signed result manifest idempotent replay, (3) Memurai stream loss / restart recovery from Postgres outbox, (4) Colab mid-epoch disconnect & `--c` checkpoint resume verification, (5) Missing/invalid ADC scale rejection, (6) Octave/IPOPT failure terminal state with zero corrupt DoseResults, (7) Infeasible OAR boost safety block, (8) Cross-case composite FK rejection in Postgres 19, (9) Blocked `institutional_restricted` cloud export at both DB `CHECK` and FastAPI `HTTP 403` | **PASSED (6/6)** |
| **Tier 5** | `tests/e2e/` | Deterministic Golden-Case E2E regression from raw phantom import → dual-ADC calibration → E03 Q25/K-means → 100%-contained Candidate BTV + VTK.js mesh → rigid MRI-CT fusion + NN BTV transfer + DICOM RTSTRUCT → validated `matRad` `.mat` → Phase 8 locked DVH, SlicerRT cross-check, sensitivity TCP & validated NTCP → deterministic report export | **PASSED (1/1)** |
| **TOTAL** | **`AI-LATS/tests/`** | **All 5 Tiers Combined** | **63 / 63 PASSED** |

---

## 2. Frozen Final Experiment Manifests (`E01`–`E04`), Biostatistics & CLAIM 2024

- **Frozen Experiment Lock Manifests (Git SHA, Dataset Versions, Split SHA-256s, Pinned Engine Versions):**
  - `AI-LATS/experiments/e01/e01_frozen_manifest.json` (`nnU-Net V2`, `nnunetv2==2.8.1`, `368` adult IDH-wt GBM, zero-leakage split SHA-256 locked)
  - `AI-LATS/experiments/e02/e02_frozen_manifest.json` (`MONAI 1.6.2 SegResNet`, identical patient splits)
  - `AI-LATS/experiments/e03/e03_frozen_manifest.json` (Calibrated `mm²/s` Q25/Q20/Q10 vs deterministic 3-cluster K-means `H1 < H2 < H3`, `inter_method_agreement` boundary)
  - `AI-LATS/experiments/e04/e04_frozen_manifest.json` (`matRad v3.2.3` + GNU Octave 8.4, 3 mm baseline, 3-Entity E04a + separated E04b synthetic OAR stress track)
- **Patient-Level Biostatistics Engine (`AI-LATS/experiments/biostatistics/patient_stats.py`):**
  - Enforces patient-as-sole-independent-unit (`PseudoReplicationError` blocks duplicate `subject_id`s).
  - Computes parametric (`mean ± SD`, paired t-test, Cohen's $d_z$), non-parametric (`median + IQR`, paired Wilcoxon signed-rank), and deterministic patient-level bootstrap 95% CIs (`seed=42`, `n_bootstrap=2000`), plus explicit worst-decile & failure-case audit (`build_failure_case_audit`).
- **CLAIM 2024 Compliance Checklist & Explicit Failure Audit (`AI-LATS/experiments/audit/`):**
  - `claim_2024_checklist.md` & `claim_2024_checklist.json`: **18 / 19** controls verified; `CLAIM-18` (full 368-patient Colab GPU training & matched CFB-GBM batch execution) honestly tracked as `in_progress_colab_execution` (zero fabricated clinical patient results).
  - `phase9_failure_case_audit.json`: Documents all `133` UCSF-PDGM exclusions by reason, CFB-GBM RT intake gaps (`194` dose-inspection ready vs `0` initial `rt_reopt_ready`), and verified E04b brainstem OAR violation (`70.1 Gy > 54.0 Gy`, hard-blocked from `feasible`).
- **PostgreSQL 19 & Google Drive Archival:**
  - Committed frozen manifests & `phase9_frozen_audit_v1` into PostgreSQL 19 `experiments` & `evaluation_results`, exposed via `GET /api/v1/audit/phase9-summary`.
  - Archived frozen bundle to Google Drive `/AI-LATS/reports/` (Folder ID: `1dI6A4ajYO6LegVFN_UtxRJp7HMPH1SOI`).
