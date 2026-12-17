# AI-LATS Phase 5 — 10-Case Pilot Colab GPU Smoke Run Telemetry & Import Report

> **Operational Smoke Notice (Not Final Research Metrics & Non-Comparable Budgets):** This document records the first end-to-end **10-case operational pilot smoke run** executed live on Google Colab GPU (`Tesla T4`, `14.56 GiB VRAM`). **Do NOT use these smoke numbers to compare E01 vs. E02** — E01 ran 250 iterations (1 nnU-Net epoch) while E02 ran only 35 gradient steps (5 epochs × 7 crops).

---

## 5. Post-Smoke Scientific Integrity Audits (Split v2, Label Mapping & PostgreSQL 19 Reconciliation)

### A. Held-Out Test-Set Conflict Resolved (`v1 → v2` Split Manifest)
Auditing all 10 pilot patients against `ucsf_pdgm_v5_patient_splits_v1.json` revealed **4 exposed patients** inside the 74-patient final held-out test set: `UCSF-PDGM-0005` (`pilot_train`), `UCSF-PDGM-0007` (`pilot_train`), `UCSF-PDGM-0176` (`pilot_smoke_eval`), and `UCSF-PDGM-0178` (`pilot_smoke_eval`). Because discarding weights alone does not make exposed patients untouched again, [`audit_and_regenerate_splits_v2.py`](../../scripts/phase5/audit_and_regenerate_splits_v2.py) executed a deterministic, stratum-matched 1-for-1 swap producing [`ucsf_pdgm_v5_patient_splits_v2.json`](../../experiments/splits/ucsf_pdgm_v5_patient_splits_v2.json) (`SHA-256: f16da43aec864bf6...`) and updated `nnunet_splits_final_full368.json` (`SHA-256: 25e20cec2758c69f...`):

| Exposed Patient Moved to CV Pool | Pilot Exposure Role | Untouched Replacement Promoted to Held-Out Test | Fold Swapped | Stratum Matched |
| :--- | :---: | :--- | :---: | :---: |
| `UCSF-PDGM-0005` | `pilot_train` | `UCSF-PDGM-0036` | Fold 0 | Yes (`4\|wildtype\|U`) |
| `UCSF-PDGM-0007` | `pilot_train` | `UCSF-PDGM-0013` | Fold 1 | Yes (`4\|wildtype\|U`) |
| `UCSF-PDGM-0176` | `pilot_smoke_eval` | `UCSF-PDGM-0009` | Fold 2 | Yes (`4\|wildtype\|U`) |
| `UCSF-PDGM-0178` | `pilot_smoke_eval` | `UCSF-PDGM-0011` | Fold 3 | Yes (`4\|wildtype\|U`) |

**Verified Invariants (`v2`):** `CV = 294`, `Held-Out Test = 74`, `CV ∩ Test = ∅`, **`Pilot10 ∩ Held-Out Test = 0`** (all 74 final test patients are 100% untouched).

### B. Label Dictionary & `3 → 4` Inversion Verification
Voxel-level inspection on disk confirmed exact consistency across ground truth (`{0: BG, 1: NCR/NET, 2: ED, 4: ET}` — no label `3`), `Dataset501` contiguous export (`4 → 3`), postprocessing inversion (`3 → 4`), and `ml/segmentation/metrics.py` (`WT={1,2,4}`, `TC={1,4}`, `ET={4}`):
- `UCSF-PDGM-0176`: Ref `{0: 8873627, 1: 3954, 2: 36623, 4: 13796}` · E01 `{0: 8877878, 1: 3496, 2: 32402, 4: 14224}` · E02 `{0: 8652900, 2: 39458, 4: 235642}`
- `UCSF-PDGM-0178`: Ref `{0: 8764198, 1: 11677, 2: 111057, 4: 41068}` · E01 `{0: 8790935, 1: 5608, 2: 99822, 4: 31635}` · E02 `{0: 8723915, 2: 40483, 4: 163602}`

### C. Live PostgreSQL 19 (`ailats_dev`) 7-Table Reconciliation
Verified live via `psql` against `ailats_dev`: `model_versions = 2` (exact Drive IDs + SHA-256s), `artifacts = 64`, `segmentations = 14` (10 reference + 4 AI smoke), `segmentation_runs = 4` (exact prediction SHA-256s & byte sizes), `segmentation_run_inputs = 16` (`4` anatomical MRI channels × `4` runs), `artifact_lineage = 16`, `evaluation_results = 5` (`4` `pilot_smoke_test` rows matching manifest WT/TC/ET Dice + `1` Phase 9 frozen audit row).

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
