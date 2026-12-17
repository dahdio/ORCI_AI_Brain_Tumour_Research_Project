# AI-LATS Phase 5 — 10-Case Pilot Colab GPU Smoke Run Telemetry & Import Report

> **Operational Smoke Notice (Not Final Research Metrics):** This document records the first end-to-end **10-case operational pilot smoke run** executed live on Google Colab GPU (`Tesla T4`, `14.56 GiB VRAM`). Per AI-LATS Leakage Prevention Policy, **these pilot weights MUST be discarded before full 368-patient CV training** because `UCSF-PDGM-0005` and `UCSF-PDGM-0007` belong to the frozen 74-patient held-out test set.

**Date (UTC):** `2026-12-17`  
**Notebook:** [`03_colab_gpu_phase5_smoke_both.ipynb`](../../scripts/phase5/03_colab_gpu_phase5_smoke_both.ipynb) (commit `1918d9a`)  
**Status:** **PASSED — Staging, SHA-256 Verification, Extraction, E02 Training/Inference, E01 Plan/Preprocess/Training/`--c` Resume/Inference, Affine Roundtrip, Drive Sync & PostgreSQL 19 Import Verified End-to-End**

---

## 1. Verified Colab Runtime Telemetry

| Parameter | Measured Value |
| :--- | :--- |
| Environment | Google Colab GPU (`google_colab_gpu`, Google AI Pro) |
| GPU | `Tesla T4` (`14.56 GiB` VRAM / `15360 MiB`, Driver `580.82.07`) |
| Ephemeral Disk (`/content`) | `113 GB` total (`113 GB` free before staging) |
| Host RAM | `12 GiB` total (`11 GiB` available; `-np 2` RAM guard used cleanly) |
| Pinned AI Stack | `torch==2.14.1+cu130` · `CUDA 13.0` · `monai==1.6.2` · `nnunetv2==2.8.1` · `nibabel==5.5.0` |

---

## 2. Pilot Archive Staging & Extraction Verification

- **Source Archive (Google Drive `/AI-LATS/nnunet/datasets/`):** `Dataset501_Glioma_pilot10_part001of001.tar` (`113.1 MB`, `51` files, Drive ID `1p0FASaYqDW6_AjMDyjwquL5nBiBn5e26`).
- **SHA-256 Verified:** `b8e6130be60f2b9b2c81f42709e5ccf525455d0a88a9ff8e26a317c22f4731d1` (exact match).
- **Extracted 10 Cases:**
  - `imagesTr` (8 cases — 7 train / 1 val): `UCSF-PDGM-0004`, `0005`, `0007`, `0008`, `0106`, `0152`, `0154` (train); `UCSF-PDGM-0155` (val).
  - `imagesTs` (2 smoke test cases): `UCSF-PDGM-0176`, `UCSF-PDGM-0178`.
- **Channel Contract (ADR-004):** 4 anatomical channels (`0000=T1, 0001=T1ce, 0002=T2, 0003=FLAIR`); **ADC excluded**.

---

## 3. Execution Telemetry & Google Drive Artifact Provenance

| Model Track | Runtime / Plan | Checkpoint Artifact (Google Drive `/AI-LATS/nnunet/checkpoints/phase5_smoke/`) | Drive File ID | SHA-256 (Prefix) |
| :--- | :--- | :--- | :--- | :--- |
| **E01 — `nnU-Net V2`** (`3d_fullres`, `nnUNetTrainer_1epoch`) | `681.55 s` total (`422.77 s` 1 epoch; `batch_size=2`, `patch=[112,160,128]`, `1mm³`); **`--c` resume PASSED**; inference `~10 s/case` | `e01_nnunetv2_smoke_v1.pth` (`246,444,125` bytes / `235.0 MB`) | `1Yoe3fyX3VFfAEzWYCK5btzfWhetnXE49` | `c878ac9dc62f115d...` |
| **E02 — `MONAI SegResNet 3D`** (`5` epochs, `patch=96³`, AMP) | `49.1 s` train (loss `2.2191 → 1.4542`); peak VRAM `1.146 GiB`; inference `2.36–2.39 s/case` | `e02_segresnet_smoke_v1.safetensors` (`18,817,000` bytes / `17.9 MB`) | `1wEUVz4b9f6J3TNaYSxyeQv8NTHuaPnb2` | `1491d8a9732d2431...` |

---

## 4. PostgreSQL 19 Imported Physical-Spacing Smoke Metrics (`UCSF-PDGM-0176`, `UCSF-PDGM-0178`)

All 4 predicted NIfTI masks passed **byte-for-byte SHA-256 verification**, **label inversion (`3 → 4`)**, and **exact 4×4 source affine roundtrip checks (`LPS`, `1.0×1.0×1.0 mm`)** on import into PostgreSQL 19 via [`import_colab_phase5_smoke.py`](../../scripts/phase5/import_colab_phase5_smoke.py):

| Experiment | Case | Orientation / Affine | WT Dice / HD95 (mm) | TC Dice / HD95 (mm) | ET Dice / HD95 (mm) | PostgreSQL `ModelVersion` ID |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **E01 (`nnU-Net V2`, 1 ep)** | `UCSF-PDGM-0176` | `LPS` (Exact) | `0.854` / `7.07` | `0.922` / `2.24` | `0.843` / `2.45` | `db0badee-fdff-4826-9518-6d5de0b298dd` |
| **E01 (`nnU-Net V2`, 1 ep)** | `UCSF-PDGM-0178` | `LPS` (Exact) | `0.860` / `7.00` | `0.783` / `6.16` | `0.719` / `5.10` | `db0badee-fdff-4826-9518-6d5de0b298dd` |
| **E02 (`SegResNet`, 5 ep / 35 steps)** | `UCSF-PDGM-0176` | `LPS` (Exact) | `0.293` / `86.63` | `0.151` / `92.42` | `0.110` / `92.42` | `d5bc210a-1c62-418e-b982-ddda7f932631` |
| **E02 (`SegResNet`, 5 ep / 35 steps)** | `UCSF-PDGM-0178` | `LPS` (Exact) | `0.688` / `53.19` | `0.400` / `69.35` | `0.321` / `65.81` | `d5bc210a-1c62-418e-b982-ddda7f932631` |

> **Operational Planning Takeaways for Full 368-Patient Training:**
> 1. **T4 Throughput Sizing:** On Tesla T4, 1 `nnU-Net V2` epoch (250 iterations) took `422.77 s` (~7.0 min/epoch). Using `nnUNetTrainer_250epochs` on T4 requires ~29 hours/fold across resumed Colab sessions (`--c` resume is now live-verified); allocating an **L4 / A100** session when available under Google AI Pro will reduce epoch time significantly.
> 2. **E02 Full-Training Calibration:** Because the 5-epoch SegResNet smoke ran only 1 crop/case/epoch (35 gradient steps total, `1.15 GiB` VRAM), full-cohort E02 training on the 294-patient CV pool should use matched multi-crop/batch augmentation (`128³`, cosine LR scheduler, Drive checkpoint resume) and discard all smoke weights before starting.
> 3. **Next Scientific Milestones:**
>    - Bulk-stage the full 368-patient UCSF-PDGM v5 cohort into partitioned plain `.tar` shards on Google Drive (`/AI-LATS/nnunet/datasets/`, ~40.6 GB forecast) and execute frozen E01 & E02 5-fold CV training.
>    - In parallel, run the **Phase 7 Representative Brain CT Computational Gate** in Colab CPU (`Octave 8.4 + matRad v3.2.3`) on one real CFB-GBM planning CT before bulk E04 execution.
