# AI-LATS Supervisor 12-Step Live Demo Rehearsal Playbook (Handbook Appendix D)

**Purpose:** Defense-ready live walkthrough script verifying every engineering, scientific, and governance claim on the local Windows 11 workstation (`PostgreSQL 19` + `Memurai 4.3.2` + `FastAPI` + `React/Cornerstone3D/VTK.js/Plotly.js`).

### Pre-Demo Reproducible Startup (2 Terminals)
1. **Backend (FastAPI on `127.0.0.1:8000`):**
   ```powershell
   $env:PYTHONPATH = "AI-LATS\packages\python;AI-LATS\services\api;AI-LATS\services\worker;AI-LATS"
   & "F:\ailats_envs\ailats\Scripts\uvicorn.exe" api_app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Frontend (Vite React Workstation on `127.0.0.1:5173`):**
   ```powershell
   cd AI-LATS\apps\web
   pnpm run dev --host 127.0.0.1 --port 5173
   ```

### 12-Step Defense Walkthrough
| Step | Route | What to Demonstrate & Highlight to Supervisors |
| :---: | :--- | :--- |
| **1** | `/` | Point out the persistent **Research Prototype / In-Silico Simulation** banner, live **PostgreSQL 19 + Memurai 4.3.2** health badges, and real TCIA cohort totals (`UCSF-PDGM v5` & `CFB-GBM v4`). |
| **2** | `/cohorts` | Show the verified **CLAIM cohort flow** (`501 → 368` adult IDH-wt GBM; `133` excluded with per-case reasons) and **CFB-GBM v4** patient availability matrix (`194` dose-inspection ready vs `0` initial `rt_reopt_ready`). |
| **3** | `/cases` | Filter the worklist and select real pilot case **`UCSF-PDGM-0004`** (`segmentation_ready=True`, `adc_ready=False`, `rt_reopt_ready=False`). |
| **4** | `/imaging` | Load the **Asymmetric Geometric Phantom** first to prove **zero L/R inversion** across Axial/Sagittal/Coronal MPR planes, then switch to real **`UCSF-PDGM-0004`** (`T1`, `T1ce`, `T2`, `FLAIR`) with aligned tumour mask overlays. |
| **5** | `/segmentation` | Inspect the **E01 (`nnU-Net V2`) vs. E02 (`MONAI SegResNet`)** workflow, strict 4-channel ADR-004 contract (ADC excluded), AI vs. Reference Difference Map, and versioned reviewer approval/edit lineage. |
| **6** | `/adc-analysis` | Show the honest server-gated **Calibration Block** on uncalibrated `UCSF-PDGM-0004` (HTTP `403`, never fake zeros), then click **Calibrated Phantom E03 Demo**. |
| **7** | `/adc-analysis` | Walk through the live **Plotly.js** physical `mm²/s` histogram (`Q10`/`Q20`/`Q25` + deterministic K-means `H1 < H2 < H3`) and emphasize **Inter-Method Agreement** (never histological validation). |
| **8** | `/btv` | Rotate the **VTK.js 3D Surface Reconstruction** (translucent Tumour Shell + Candidate Low-ADC BTV), highlight pre-filter vs. post-filter volumes, `100% Contained (Geometric)` badge, and `display_derivative` mesh separation. |
| **9** | `/radiotherapy` | Show the honest CT-eligibility block on MRI-only cases, then switch to **E04a 3-Entity Brain Phantom** highlighting **Entity 1 (Clinical RTDOSE)** vs. **Entity 2 (Plan A)** vs. **Entity 3 (Plan B SIB)** + Paired Fairness Lock + `Octave 32-bit: SAFE`. |
| **10** | `/radiotherapy` | Switch to **E04b Synthetic OAR Stress** to prove Brainstem abutment (`70.1 Gy > 54 Gy`) triggers `infeasible_oar_violation` and blocks the plan from ever being labelled `feasible`. |
| **11** | `/comparison` | Toggle `% Volume` vs `cm³ Volume` and `Cumulative` vs `Differential` locked-bin DVHs, scrub the side-by-side **Plan A / Plan B / `Plan B − Plan A`** dose-difference maps, inspect **Low/Central/High TCP** bounds + citations, and point out **Validated-Only LKB NTCP** (`NormalBrain` marked Future Extension). |
| **12** | `/reports` | Click **Export Case PDF** / **Export Case JSON** and **E04a PDF/JSON** to download reproducible SHA-256-fingerprinted reports, and review the `18/19` CLAIM 2024 checklist and Stage-2 ORCI protocol. |
