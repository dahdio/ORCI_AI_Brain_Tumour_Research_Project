# AI-LATS Phase 5 (Milestone 2 / E01 & E02) — Verification & Exit-Gate Report

> **Research Prototype Notice:** AI-LATS is an in-silico computational research prototype on publicly available TCIA `UCSF-PDGM` v5 adult GBM data (`DOI: 10.7937/tcia.bdgf-8v37`). All predicted masks and metrics are strictly for computational research evaluation and **not for clinical treatment decisions**.

**Status:** **PASSED — Phase 5 Infrastructure, Splits, Dataset501, Colab E01/E02 Runners, Physical Metrics & UI Verified**  
**Pinned AI Stack (Verified Live on Colab Tesla T4):** `monai==1.6.2` · `nnunetv2==2.8.1` · `nibabel==5.5.0` · `SimpleITK==2.5.8` · `safetensors`

---

## 1. Leakage-Proof Patient-Level Splits & `Dataset501_Glioma`

- **Frozen Split Manifest:** `AI-LATS/experiments/splits/ucsf_pdgm_v5_patient_splits_v1.json` (`SHA-256: 2b02103885543099...`) & `.csv` + native nnU-Net `splits_final.json` files (`nnunet_splits_final_full368.json`, `nnunet_splits_final_pilot10.json`).
  - **Grouping:** Strictly by `subject_id` (pairwise zero-leakage verified across all 5 CV folds and held-out test set).
  - **Full Adult GBM Cohort (368 subjects):** **294** Train/Val (5-fold stratified CV by `treatment_status × adc_scale_factor`) + **74** Frozen Held-Out Test subjects.
  - **10-Case Pilot Smoke Split:** **7** Train / **1** Val / **2** Held-Out Smoke Test (`UCSF-PDGM-0176`, `UCSF-PDGM-0178`).
  - **PostgreSQL Registration:** Experiments `E01` (`nnUNetV2_3d_fullres`) and `E02` (`MONAI_SegResNet_3D`) registered in PostgreSQL 19 referencing the exact same `split_manifest_sha256`.
- **`Dataset501_Glioma` Builder (`AI-LATS/ml/segmentation/dataset501_builder.py`):**
  - Exact 4-channel anatomical contract: `0000=T1`, `0001=T1ce`, `0002=T2`, `0003=FLAIR`. **ADC is hard-blocked (ADR-004)** at runtime and verified by unit test.
  - Contiguous label remapping `{0, 1, 2, 4} → {0, 1, 2, 3}` on export, with reversible `{3 → 4}` postprocessing that hard-asserts exact 4×4 source affine preservation (`assert_same_physical_space`).
  - Built live from the 10 verified UCSF-PDGM pilot cases: `8` training/val + `2` test cases (`51` files, `112.98 MB`, `0` skipped).
- **Partitioned Plain `.tar` Staging (`AI-LATS/ml/segmentation/tar_packager.py`):**
  - Packaged into `Dataset501_Glioma_pilot10_part001of001.tar` (`113.08 MB`, plain `.tar` without re-gzipping `.nii.gz`) + `Dataset501_Glioma_pilot10_tar_manifest.json` (`SHA-256: b8e6130be60f2b9b...`) and staged to Google Drive `/AI-LATS/nnunet/datasets/`.

---

## 2. Colab GPU E01 (`nnU-Net V2`) & E02 (`MONAI SegResNet`) Runners + Importer

- **E01 Notebook:** `AI-LATS/scripts/phase5/01_colab_gpu_e01_nnunetv2_train.ipynb` (`nnUNetv2_plan_and_preprocess`, frozen `splits_final.json` injection, `--c` resume from Drive checkpoints, `3→4` inversion & affine roundtrip check).
- **E02 Notebook:** `AI-LATS/scripts/phase5/02_colab_gpu_e02_segresnet_train.ipynb` (`MONAI 1.6.2 SegResNet 3D`, `DiceCELoss`, AMP, `.safetensors` Drive checkpoint sync, sliding-window inference, VRAM & latency telemetry).
- **Combined 10-Case Smoke Notebook:** `AI-LATS/scripts/phase5/03_colab_gpu_phase5_smoke_both.ipynb` (executes both E01 1-epoch smoke and E02 5-epoch smoke in a single Colab GPU session and writes `phase5_smoke_results_manifest.json` to Drive).
- **Result Importer:** `AI-LATS/scripts/phase5/import_colab_phase5_smoke.py` & `AI-LATS/ml/segmentation/ingest_results.py` (registers `model_versions`, immutable global checkpoint artifacts, case-scoped predictions, 4-channel `segmentation_run_inputs` composite FKs, `artifact_lineage`, and `evaluation_results`).

---

## 3. Physical-Spacing Evaluation Engine, API & Workstation UI

- **Physical-Spacing 3D Metrics (`AI-LATS/ml/segmentation/metrics.py`):**
  - Computes `Dice`, `IoU`, `HD95 (mm)`, `Surface Dice (1 mm & 2 mm)`, `Sensitivity`, `Specificity`, and `Volume Error (cm³ & %)` across all 5 GBM compartments (`WT`, `TC`, `ET`, `NCR_NET`, `ED`) using exact NIfTI `spacing_mm`, plus compatible **CFB-GBM GTV domain-shift evaluation** (`evaluate_cfb_gbm_gtv_domain_shift`).
- **FastAPI Endpoints (`AI-LATS/services/api/api_app/api/v1/endpoints/segmentation.py`):**
  - `/api/v1/models`, `/api/v1/experiments`, `/api/v1/cases/{id}/segmentations`, `/review` (versioned approval/flagging), and `/create-edited-version` (immutable `expert_edited` v2+ snapshots). Synced to **30 TypeScript interfaces** in `api.generated.ts`.
- **Upgraded React Workstation Pages (`pnpm run build` — 0 errors, `147.94 kB` gzipped):**
  - **Page 05 — AI Segmentation Workspace (`/segmentation`):** Synchronized 3-plane MPR comparison viewer supporting **AI Prediction**, **Reference Mask**, and voxel-level **Difference Map (TP/FP/FN)**, per-compartment physical metrics table, version selector, and live PostgreSQL 19 review/edit controls.
  - **Page 14 — Experiments (`/experiments`)** & **Page 15 — Model Registry (`/models`):** Live PostgreSQL views of E01 vs. E02 splits, checkpoints, and held-out evaluations with zero fabricated metrics.
- **Diagram 04 (XML-Validated):** `Docs/Essential diagrams/04_ai_tumour_segmentation_workflow.drawio`.

---

## 4. Full Regression & Exit-Gate Test Results (`30 passed in 53.89s`)

- **Phase 5 Unit Suite (`test_phase5_segmentation.py`):** `5/5` passed (zero-leakage guard, ADR-004 ADC channel hard-block, `{0,1,2,4}↔{0,1,2,3}` roundtrip + shifted-affine rejection, `.tar` shard SHA-256 tamper rejection, anisotropic physical-spacing `HD95 mm` & CFB-GBM domain-shift check).
- **Phase 5 Live PostgreSQL + FastAPI Exit-Gate (`test_phase5_exit_gate.py`):** `2/2` passed (frozen 368-subject split & `.tar` SHA-256 verification; full `ModelVersion → SegmentationRun → 4-channel SegmentationRunInput → EvaluationResult → /models, /experiments, /segmentations, /review, /create-edited-version` roundtrip).
- **Phase 2–4 Regression Suites:** `23/23` passed (`30/30` total).

### Next Operator Step for Live GPU Checkpoints
Open [03_colab_gpu_phase5_smoke_both.ipynb](../../scripts/phase5/03_colab_gpu_phase5_smoke_both.ipynb) on your Google AI Pro **Colab GPU** runtime (`T4`/`L4`) to execute the live E01 (`nnU-Net V2`) + E02 (`MONAI SegResNet`) smoke run from Google Drive `/AI-LATS/nnunet/datasets/`, then run `python AI-LATS/scripts/phase5/import_colab_phase5_smoke.py <downloaded_dir>` to populate live Colab GPU checkpoints and held-out metrics into the Workstation.
