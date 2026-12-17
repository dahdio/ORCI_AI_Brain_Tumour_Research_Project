# AI-LATS Formal Stage 1 — Full 368-Patient UCSF-PDGM v5 Physically Isolated Staging Report

> **Leakage Prevention & Physical Isolation Lock (v2 Split Manifest `f16da43aec864bf6...`):** All **368/368** unique eligible adult IDH-wildtype Glioblastoma patients (`294` 5-fold CV + `74` final untouched held-out test) have been downloaded, passed automated 3D physical-geometry/affine/discrete-label QC with **zero failures (`0/368`)**, packaged into content-addressed plain `.tar` shards with SHA-256 verification, and registered in **PostgreSQL 19 (`ailats_dev`)**.

**Date (UTC):** `2026-12-17`  
**Source Mirror (4-Channel Structural + Expert Mask):** `MedOtter/UCSF-PDGM` (`T1, T1c, T2, FLAIR, tumor_segmentation` — **ADC strictly excluded per ADR-004**)  
**Total Staged Size:** **`4.61 GB`** (`3.685 GB` CV-only + `0.922 GB` locked test images + `4.73 MB` locked test labels)  
**QC Failures:** **`0 / 368`**

---

## 1. Physical Isolation Architecture (Google Drive `/AI-LATS/nnunet/`)

| Partition | Google Drive Folder (ID) | Patients | Archive Contents | Physical Isolation Rule |
| :--- | :--- | :---: | :--- | :--- |
| **CV-Only Training Pool (`cv294_only`)** | `/AI-LATS/nnunet/datasets_cv294/` (`1vm28Qp-_pvdtyj30wkIX-bhD4Tx5bXHN`) | **294** | `8` plain `.tar` shards (`3.685 GB`, `1,471` files: `imagesTr` 4-ch + `labelsTr` `{4→3}` + `dataset.json`) + `Dataset501_Glioma_cv294_tar_manifest.json` + `nnunet_splits_final_cv294_v2.json` | **Contains ZERO held-out test patients (`0/74`)**. Mounted exclusively during formal E01 (`nnU-Net V2`) & E02 (`MONAI SegResNet`) 5-fold CV preprocessing & training. |
| **Locked Held-Out Test (`held_out_test74_LOCKED`)** | `/AI-LATS/nnunet/held_out_test74_LOCKED/` (`1azq8CA7tfMh3KBjzXZxSPJUbFP35Qgt9`) | **74** | `2` image-only `.tar` shards (`0.922 GB`, `296` files in `imagesTs_LOCKED/`) + **`2` SEPARATE ground-truth label `.tar` shards** (`4.73 MB`, `74` files in `labelsTs_LOCKED/`, canonical `{0,1,2,4}`) + `Dataset501_Glioma_test74_LOCKED_manifest.json` | **Physically isolated**. Never mounted during preprocessing, fingerprinting, training, hyperparameter tuning, or model selection. Evaluated strictly once after final E01 & E02 models are frozen. |

---

## 2. Verified Shard Manifests (Archived in Git)
- CV-Only Manifest (`294` patients, `8` shards): [`Dataset501_Glioma_cv294_tar_manifest.json`](manifests/Dataset501_Glioma_cv294_tar_manifest.json)
- Locked Held-Out Test Manifest (`74` patients, separate image & label shards): [`Dataset501_Glioma_test74_LOCKED_manifest.json`](manifests/Dataset501_Glioma_test74_LOCKED_manifest.json)
- Master Staging & QC Audit: [`full368_structural_staging_qc_audit.json`](manifests/full368_structural_staging_qc_audit.json)

### Shard SHA-256 Registry (`cv294_only` — 8 Shards)

| Shard | Patients | Size (MB) | SHA-256 (Prefix) |
| :--- | :---: | ---: | :--- |
| `Dataset501_Glioma_cv294_part001of008.tar` | `37` | `461.8` | `3c531f5253d01c2e...` |
| `Dataset501_Glioma_cv294_part002of008.tar` | `37` | `468.7` | `03cdefc58f68e1e5...` |
| `Dataset501_Glioma_cv294_part003of008.tar` | `37` | `469.2` | `1547d89dfe44d0ab...` |
| `Dataset501_Glioma_cv294_part004of008.tar` | `37` | `463.1` | `35a990163ed575fd...` |
| `Dataset501_Glioma_cv294_part005of008.tar` | `37` | `457.5` | `59656d0e56022661...` |
| `Dataset501_Glioma_cv294_part006of008.tar` | `37` | `462.2` | `78c1a46b8d3e0514...` |
| `Dataset501_Glioma_cv294_part007of008.tar` | `36` | `451.4` | `174db65d9a0735a7...` |
| `Dataset501_Glioma_cv294_part008of008.tar` | `36` | `450.6` | `8493707184e4b697...` |

---

## 3. PostgreSQL 19 Registration & Next Formal Scientific Execution Steps
- **PostgreSQL 19 (`ailats_dev`):** `15` immutable global shard/manifest artifacts registered; all **`368 / 368`** included adult IDH-wt GBM cases updated to `segmentation_ready = True` with exact partition (`cv294_only` vs `held_out_test74_LOCKED`) and shard metadata.
- **Formal Training Readiness (Zero Pilot Checkpoint Reuse):**
  1. Launch **E01 (`nnU-Net V2 3d_fullres`, `RUN_MODE = 'full_e01'`)** and **E02 (`MONAI SegResNet 3D`, `RUN_MODE = 'full_e02'`)** on Google Colab GPU from `/AI-LATS/nnunet/datasets_cv294/` with **fresh random weights** (discarding all pilot smoke checkpoints) across the frozen 5-fold v2 CV splits (`[59, 59, 59, 59, 58]`).
  2. Run targeted `_ADC.nii.gz`-only Faspex staging ([`00_colab_cpu_stage_ucsf_pdgm_adc_faspex_only.ipynb`](../../scripts/phase6/00_colab_cpu_stage_ucsf_pdgm_adc_faspex_only.ipynb)) followed by **E03-ref** on the 294-patient development cohort ([`01_colab_cpu_e03_ref_adc_cv294.ipynb`](../../scripts/phase6/01_colab_cpu_e03_ref_adc_cv294.ipynb)).
  3. Keep the 74-patient `held_out_test74_LOCKED` archive untouched until E01, E02, and E03 protocols are frozen.
