# ORCI AI Brain Tumour Research Project — **AI-LATS**

**Assessment of AI-Assisted Identification of High-Cellularity Brain Tumour Regions and Radiotherapy Dose Optimisation Using MRI**

> **Research & In-Silico Simulation Disclaimer:** **AI-LATS** (*AI-Assisted Low-ADC Tumour Subregion Identification and Radiotherapy Dose Optimisation Research Prototype*) is a computational research prototype developed initially on publicly available TCIA neuro-oncology datasets (Stage 1). It is **not** a commissioned clinical treatment-planning system, does **not** diagnose patients or prescribe clinical radiotherapy, and does **not** claim clinical validation at the Ocean Road Cancer Institute (ORCI) prior to formal Stage-2 institutional ethical approval and local validation.

---

## Project Overview

Glioblastoma (GBM) exhibits marked intratumoural heterogeneity, including diffusion-restricted subregions with low Apparent Diffusion Coefficient (ADC) values that may correspond to hypercellular tumour subvolumes. **AI-LATS** provides a reproducible, provenance-tracked research software platform to:

1. **Ingest & Harmonise Multiparametric MRI (mpMRI):** Standardise T1, T1ce, T2, T2-FLAIR, and physically calibrated ADC volumes with strict 3D physical-geometry quality control (shape, voxel spacing, orientation, and 4×4 affine matrix verification).
2. **Segment Whole Tumour & Subregions (E01 & E02):** Train and compare supervised 3D segmentation models using **nnU-Net V2** (`nnunetv2==2.8.1`, primary) and **MONAI SegResNet** (`monai==1.6.2`, comparator) on identical patient-level splits.
3. **Identify Candidate Low-ADC Habitats (E03):** Quantify intratumoural calibrated ADC distributions and compare **Q25 percentile thresholding** against **K-means clustering** (strictly separated from supervised segmentation).
4. **Derive Candidate Imaging-Derived BTVs:** Generate spatially validated candidate Biological Target Volumes ($\text{BTV} = \text{Tumour Mask} \cap \text{Low-ADC Mask}$) strictly within the segmented tumour boundary.
5. **Perform In-Silico Radiotherapy Simulation & Evaluation (E04):** Compare paired **Conventional** vs. **ADC-Guided Simultaneous Integrated Boost (SIB)** research plans using **GNU Octave 8.4 + `matRad v3.2.3`** on matched CT/RT cohorts (CFB-GBM & Burdenko synthetic stress-testing), evaluating DVH metrics, OAR dose constraints, and model-estimated Tumour Control Probability (TCP).

---

## System Architecture & Compute Topology (Rev 2.1.1)

AI-LATS uses a **dual-execution modular monolith** tailored for reproducible research on standard local Windows hardware paired with cloud GPU/CPU batch compute:

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Workstation UI** | React + Vite + TypeScript + Tailwind CSS + Cornerstone3D + VTK.js + Plotly.js | Multiplanar MRI viewer, 3D tumour/BTV visualisation, ADC histograms, DVH & TCP comparison |
| **Backend API** | Python 3.13 + FastAPI (modular monolith) | Metadata orchestration, dataset governance enforcement, SHA-256 Range streaming, OpenAPI TS contracts |
| **Authoritative Database** | **Native Windows PostgreSQL 19.0** (`alembic`, 22 core tables) | Single source of truth for cohort hierarchy, 13 composite `(case_id, artifact_id)` FKs, immutability triggers, `artifact_lineage`, and `job_outbox` |
| **Local Job Queue & Worker** | **Memurai Developer 4.3.2** (Redis Streams) + custom `redis-py` worker | Transactional outbox dispatch, worker leases/heartbeats, commit-before-`XACK`, crash & restart reconciliation |
| **Heavy AI Compute** | **Google Colab GPU** (Google AI Pro; Tesla T4 / L4) | Authenticated HMAC-signed `job_manifest.json` / `result_manifest.json` exchange for nnU-Net V2 & SegResNet training/inference |
| **Radiotherapy Compute** | **Google Colab CPU** (Ubuntu 24.04 + GNU Octave 8.4.0 + `matRad v3.2.3`) | In-silico photon dose calculation (`ipopt.mexoct840a64`), DVH & radiobiological comparison |
| **Artifact Storage** | **Google Drive (5 TB)** archive + bounded local cache + Colab `/content/work/` staging | Content-addressed immutable artifacts verified by `SHA-256`; zero medical binaries in Git or PostgreSQL |

---

## Repository Structure

```text
ORCI_AI_Brain_Tumour_Research_Project/
├── README.md                              # Project overview & roadmap (this file)
├── AI-LATS/                               # Main AI-LATS software monorepo
│   ├── apps/web/                          # Frontend workstation & generated TypeScript API contracts
│   ├── services/api/                      # FastAPI modular monolith (/api/v1/*)
│   ├── services/worker/                   # Native Windows Memurai Redis Streams worker
│   ├── packages/python/ailats_core/       # ORM models, Pydantic v2 contracts, geometry, HMAC signer, storage & outbox
│   ├── database/                          # Alembic migrations & PostgreSQL initialization scripts
│   ├── pipelines/                         # TCIA ingestion, DICOM/NIfTI QC & dual-ADC calibration (Phase 3)
│   ├── ml/                                # nnU-Net V2, SegResNet, ADC habitat & BTV modules (Phases 4–6)
│   ├── radiotherapy/                      # Isolated matRad v3.2.3 adapter, DVH & TCP/NTCP (Phase 7)
│   ├── experiments/                       # Frozen manifests, splits & E01–E04 evaluation configs
│   ├── configs/                           # Pinned Colab GPU & environment configs
│   ├── scripts/                           # Environment audit, Colab verification & OpenAPI codegen scripts
│   ├── tests/                             # Unit & live PostgreSQL/Memurai exit-gate integration tests
│   └── docs/                              # Scientific protocol (v1), ADR-001..005 & phase verification reports
└── Docs/                                  # Research handbooks, blueprints, briefs & editable diagrams
    ├── AI_LATS_Research_and_Prototype_Handbook_Rev2.1.1.md / .pdf
    ├── AI_LATS_10_Phase_Development_Playbook_Rev2.1.1.md / .pdf
    ├── AI_LATS_Web_Application_UI_UX_Blueprint.md / .pdf
    ├── ORCI_AI_Brain_Tumour_Research_Project_Brief_Rev2.1.1.md / .pdf
    └── Essential diagrams/                # Editable draw.io (.drawio) methodology & architecture diagrams
```

---

## Project Status: Software Platform Complete vs. Scientific Execution Pending

> **Important Research Distinction:** The **AI-LATS software engineering platform** (Phases 1–10: PostgreSQL 19 schema, Memurai Redis Streams worker, FastAPI API, React/Cornerstone3D/VTK.js/Plotly.js workstation, scientific pipelines, reporting, and 5-tier automated verification) is **complete and verified**. The **scientific experimental programme** (real Colab GPU training for E01/E02, real-cohort E03 ADC analysis, matched E04a matRad optimization, and final held-out statistical tables) is **pending Colab execution** — no experimental results have been fabricated.

### Verified Pre-Training Cohort & Governance Accounting (PostgreSQL 19.0)

| Cohort / Governance Metric | Verified Count | Notes |
| :--- | :---: | :--- |
| **UCSF-PDGM v5 — Total Unique Subjects** | **495** | Official TCIA v5 subject count |
| **UCSF-PDGM v5 — Total MRI Examinations** | **501** | 6 subjects have 2 exams (`_FU` follow-ups) |
| **UCSF-PDGM v5 — Unique Eligible Adult IDH-wt GBM Patients** | **368** | 100% `Glioblastoma, IDH-wildtype`, WHO Grade 4, **0 repeated exams** (`294` 5-fold CV / `74` held-out test) |
| **UCSF-PDGM v5 — Excluded Unique Non-GBM Patients** | **127** | `368 + 127 = 495` unique subjects |
| **UCSF-PDGM v5 — Excluded Follow-Up Examinations** | **6** | `UCSF-PDGM-0391, 0396, 0409, 0429, 0431, 0433` (`127 + 6 = 133` excluded exams) |
| **CFB-GBM v4 — `dose_inspection_ready`** | **194** | Clinical `RTDOSE` retrospective inspection only (**not** replanning cases) |
| **CFB-GBM v4 — `rt_reopt_ready` / `clinical_plan_reconstruction_ready`** | **0 / 0** | Pending OAR RTSTRUCT, planning CT density & rigid MRI-CT fusion verification |
| **Official CLAIM 2024 Checklist (44 Items)** | **35 / 44 Verified** | `8 / 44` pending scientific execution · `1 / 44` N/A (Stage 1) |
| **Internal AI-LATS Platform Readiness Checklist (19 Items)** | **18 / 19 Verified** | `1 / 19` awaiting Colab GPU training |

---

## 10-Phase Software Platform Roadmap & Live Verification

| Phase | Software Platform Milestone | Engineering Status | Verification Evidence |
| :---: | :--- | :---: | :--- |
| **Phase 1** | Environment Audit, Scientific Protocol Lock, ADRs (`001`–`005`), Colab CPU/GPU Verification & Diagrams `01`, `02`, `11` | **Platform Complete** | [`phase1_verification_report.md`](AI-LATS/docs/phase1/phase1_verification_report.md) |
| **Phase 2** | PostgreSQL 19 Schema (22 tables), Composite FKs, Transactional Outbox, Memurai Worker, FastAPI API, Colab Manifest Bridge & Diagrams `09`, `10` | **Platform Complete** | [`phase2_verification_report.md`](AI-LATS/docs/phase2/phase2_verification_report.md) (`11/11` live tests passed) |
| **Phase 3** | Data Governance, TCIA Ingestion (UCSF-PDGM v5 / CFB-GBM v4), Geometry QC, Dual-ADC Calibration, Phantom & Diagram `03` | **Platform Complete** | [`phase3_verification_report.md`](AI-LATS/docs/phase3/phase3_verification_report.md) (`22/22` live tests passed) |
| **Phase 4** | React Workstation (Soft UI), FastAPI Artifact Streaming, Cornerstone3D 3-Plane MPR Viewer & Diagram `12` (**Milestone 1**) | **Platform Complete** | [`phase4_verification_report.md`](AI-LATS/docs/phase4/phase4_verification_report.md) (Live browser + `23/23` tests passed) |
| **Phase 5** | Supervised AI Tumour Segmentation Pipeline — E01 (`nnU-Net V2`), E02 (`MONAI SegResNet`), `Dataset501_Glioma`, Metrics, Review UI & Diagram `04` (**Milestone 2**) | **Platform Ready · GPU Runs Pending** | [`phase5_verification_report.md`](AI-LATS/docs/phase5/phase5_verification_report.md) (`30/30` live tests passed) |
| **Phase 6** | Calibrated ADC Habitat Analysis Engine (`Q25` vs K-Means), Candidate BTV, Plotly.js & VTK.js 3D Views & Diagrams `05`, `06` (**Milestone 3 / E03**) | **Platform Ready · Cohort Runs Pending** | [`phase6_verification_report.md`](AI-LATS/docs/phase6/phase6_verification_report.md) (Live browser + `38/38` tests passed) |
| **Phase 7** | `matRad v3.2.3` Octave Adapter, MRI-CT Fusion, DICOM RTSTRUCT, 3-Entity E04a/E04b Engine & Diagram `07` (**Milestone 4a**) | **Platform Ready · CT Gate & Runs Pending** | [`phase7_verification_report.md`](AI-LATS/docs/phase7/phase7_verification_report.md) (Live browser + `45/45` tests passed) |
| **Phase 8** | DVH (`%`/`cm³`), OAR Safety Gate, Sensitivity-Bounded TCP, Validated-Only NTCP, Comparative UI & Diagram `08` (**Milestone 4b**) | **Platform Complete** | [`phase8_verification_report.md`](AI-LATS/docs/phase8/phase8_verification_report.md) (Live browser + `51/51` tests passed) |
| **Phase 9** | 5-Tier Verification (Unit, Integration, Data Contracts, Adversarial, Golden E2E), Patient Biostatistics, Frozen Protocols & Official 44-Item CLAIM 2024 | **Platform Complete** | [`phase9_verification_report.md`](AI-LATS/docs/phase9/phase9_verification_report.md) (`63/63` 5-tier tests passed + Drive archive) |
| **Phase 10** | Reproducible PDF+JSON Reports, 12 Diagram SVG/300-DPI PNG Exports, 5 Thesis Figures, 12-Step Live Demo & Stage-2 ORCI Protocol | **Platform Complete** | [`phase10_verification_report.md`](AI-LATS/docs/phase10/phase10_verification_report.md) (Live 12-step demo + `65/65` 5-tier tests passed) |

---

## Key Documentation & Diagrams

- **Scientific Protocol & Stage-2 ORCI Governance:** [`protocol_v1.md`](AI-LATS/docs/research/protocol_v1.md) · [`orci_validation_protocol.md`](AI-LATS/docs/research/orci_validation_protocol.md)
- **Supervisor 12-Step Live Demo Playbook:** [`supervisor_12_step_demo_script.md`](AI-LATS/docs/phase10/supervisor_12_step_demo_script.md)
- **Thesis Figures (300-DPI) & Frozen Paired PDF/JSON Reports:** [`Docs/Thesis_Figures/`](Docs/Thesis_Figures/) · [`Docs/Frozen_Reports/`](Docs/Frozen_Reports/) · [`Docs/Essential diagrams/exports/`](Docs/Essential%20diagrams/exports/)
- **Architecture Decision Records (`ADR-001` – `ADR-005`):** [`AI-LATS/docs/decisions/`](AI-LATS/docs/decisions/)
- **OpenAPI v1 Specification & Generated TypeScript Contracts:** [`openapi_v1.json`](AI-LATS/docs/phase2/openapi_v1.json) · [`api.generated.ts`](AI-LATS/apps/web/src/types/api.generated.ts)
- **Research Handbook & Playbook (Rev 2.1.1):** [`AI_LATS_Research_and_Prototype_Handbook_Rev2.1.1.md`](Docs/AI_LATS_Research_and_Prototype_Handbook_Rev2.1.1.md) · [`AI_LATS_10_Phase_Development_Playbook_Rev2.1.1.md`](Docs/AI_LATS_10_Phase_Development_Playbook_Rev2.1.1.md) · [`AI_LATS_Web_Application_UI_UX_Blueprint.md`](Docs/AI_LATS_Web_Application_UI_UX_Blueprint.md)
- **Editable Draw.io Diagrams (`Docs/Essential diagrams/`):**
  - [`01_research_conceptual_framework.drawio`](Docs/Essential%20diagrams/01_research_conceptual_framework.drawio)
  - [`02_system_architecture.drawio`](Docs/Essential%20diagrams/02_system_architecture.drawio)
  - [`03_imaging_acquisition_preprocessing.drawio`](Docs/Essential%20diagrams/03_imaging_acquisition_preprocessing.drawio)
  - [`04_ai_tumour_segmentation_workflow.drawio`](Docs/Essential%20diagrams/04_ai_tumour_segmentation_workflow.drawio)
  - [`05_adc_habitat_identification_workflow.drawio`](Docs/Essential%20diagrams/05_adc_habitat_identification_workflow.drawio)
  - [`06_candidate_btv_generation_validation.drawio`](Docs/Essential%20diagrams/06_candidate_btv_generation_validation.drawio)
  - [`07_radiotherapy_simulation_workflow.drawio`](Docs/Essential%20diagrams/07_radiotherapy_simulation_workflow.drawio)
  - [`08_dvh_radiobiological_evaluation_framework.drawio`](Docs/Essential%20diagrams/08_dvh_radiobiological_evaluation_framework.drawio)
  - [`09_database_erd_postgresql.drawio`](Docs/Essential%20diagrams/09_database_erd_postgresql.drawio)
  - [`10_background_job_sequence.drawio`](Docs/Essential%20diagrams/10_background_job_sequence.drawio)
  - [`11_experimental_design_validation.drawio`](Docs/Essential%20diagrams/11_experimental_design_validation.drawio)
  - [`12_frontend_application_navigation_map.drawio`](Docs/Essential%20diagrams/12_frontend_application_navigation_map.drawio)

---

## Local Development Quick Start (Windows 11)

1. **Prerequisites:** Native PostgreSQL 19 (`ailats_dev`), Memurai Developer 4.3.2 (`localhost:6379`), Python 3.13 virtual environment, and Node.js 24+ / `pnpm`.
2. **Apply Database Migrations:**
   ```powershell
   cd AI-LATS\database
   alembic upgrade head
   ```
3. **Run FastAPI Backend:**
   ```powershell
   $env:PYTHONPATH = "AI-LATS\packages\python;AI-LATS\services\api;AI-LATS\services\worker"
   uvicorn api_app.main:app --reload --port 8000
   ```
4. **Run Local Memurai Streams Worker:**
   ```powershell
   $env:PYTHONPATH = "AI-LATS\packages\python;AI-LATS\services\api;AI-LATS\services\worker"
   python -m worker_app.main
   ```
5. **Run Unit & Live Exit-Gate Tests:**
   ```powershell
   $env:PYTHONPATH = "AI-LATS\packages\python;AI-LATS\services\api;AI-LATS\services\worker"
   pytest AI-LATS\tests -v
   ```

---

## Governance & Data Privacy

- Public Stage-1 datasets (TCIA UCSF-PDGM, CFB-GBM, Burdenko-GBM-Progression) are governed by explicit per-dataset policy metadata in PostgreSQL (`datasets` table).
- Future institutional datasets (`access_tier = 'institutional_restricted'`, e.g., ORCI) are **hard-blocked at both the PostgreSQL `CHECK` constraint and FastAPI layers** from ever exporting manifests to cloud runtimes (`cloud_export_allowed = FALSE`).
- No patient data, medical imaging binaries, model checkpoints, OAuth credentials, or HMAC signing secrets are stored in Git.
