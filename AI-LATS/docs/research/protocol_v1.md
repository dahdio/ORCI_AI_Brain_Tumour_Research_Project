# AI-LATS Scientific Protocol & Governance Lock (Version 1.0)

- **Document ID:** `PROTOCOL-AILATS-V1.0`
- **Status:** Locked for Phase 1–9 Prototype Development (Rev 2.1.1 Baseline)
- **Date:** 16 December 2026
- **Research Identity:** *Development and In-Silico Evaluation of an AI-Assisted Low-ADC Tumour Subregion Segmentation and Radiotherapy Dose Optimisation Prototype for Glioblastoma* (Prototype: **AI-LATS**; Stage-2 intended institutional validation site: Ocean Road Cancer Institute [ORCI], Dar es Salaam, Tanzania).

---

## 1. Study Type, Objectives & Evidence Hierarchy

- **Design:** Retrospective computational and in-silico radiotherapy planning feasibility study using publicly available TCIA datasets (Stage 1). ORCI patient-data validation is explicitly **Stage 2** and requires separate institutional permission, ethics approval, DICOM de-identification, and clinical/medical-physics oversight.
- **Objective 1:** Develop and evaluate an AI-assisted workflow (MONAI Core 1.6.2 + pinned `nnU-Net V2`, benchmarked against `MONAI SegResNet`) for 3D whole-tumour/compartment segmentation, followed by transparent quantitative ADC habitat analysis (`Q25` thresholding vs. 3-cluster K-means) to generate spatially validated candidate Biological Target Volumes (BTVs).
- **Objective 2:** Evaluate the dosimetric and model-based radiobiological feasibility of simulated ADC-guided simultaneous integrated boost (SIB) escalation by comparing strictly paired conventional (`Plan A`) and ADC-guided (`Plan B`) research plans using DVHs, organ-at-risk (OAR) constraints, and sensitivity-bounded LQ/Poisson TCP estimates.
- **Evidence Levels:**
  1. **Level 1 (Software Correctness):** Geometry preservation, physical coordinate alignment, unit calibration, SHA-256 provenance, reproducible runs.
  2. **Level 2 (Technical & Dosimetric Validation):** Held-out patient-level segmentation metrics against radiological reference masks; verified physical dose calculation and paired DVH/OAR trade-offs.
  3. **Level 3 (Biological / Clinical Validity):** Spatially matched histopathology or prospective clinical survival benefit — **explicitly outside Stage 1 scope**.

---

## 2. Cohort Selection & Inclusion/Exclusion Rules

### 2.1 Primary Segmentation & ADC Habitat Cohort — TCIA `UCSF-PDGM` (E01, E02, E03)
`UCSF-PDGM` contains ~495 diffuse-glioma subjects (WHO CNS grades 2, 3, and 4) distributed as preprocessed **NIfTI** volumes with a November 9, 2026 per-exam ADC pixel-to-physical-unit (`mm²/s`) scale-factor update. It is **not** automatically 495 glioblastoma cases.

- **Inclusion Criteria:**
  1. Adult patient (age ≥ 18 years where reported in metadata).
  2. Verified **Glioblastoma (GBM)** diagnosis from official dataset pathology/diagnosis metadata (do **not** equate WHO Grade 4 alone with histological GBM without confirming diagnosis fields).
  3. Treatment-naïve baseline examination (`T0`) preferred; treatment status recorded explicitly (never inferred from visual appearance).
  4. All 4 baseline anatomical channels present and co-registered: `T1`, `T1ce`, `T2`, `FLAIR`.
  5. Verified dataset reference tumour segmentation mask with documented label dictionary.
  6. For **E03 (ADC Habitat Analysis):** ADC volume present, matching physical affine/orientation, valid per-exam ADC conversion scale factor from the official versioned scale table, and acceptable finite-voxel fraction.
- **Exclusion Criteria (Logged Explicitly in PostgreSQL QC Table — Never Silently Dropped):**
  - `NON_GBM_DIAGNOSIS` — Non-GBM glioma grade/histology outside locked cohort.
  - `MISSING_REQUIRED_CHANNEL` — Missing any of T1, T1ce, T2, FLAIR (never zero-fill absent sequences).
  - `MISSING_ADC_SCALE` — Missing or unresolved per-exam ADC scale factor (blocks E03 quantitative analysis).
  - `NON_FINITE_ADC` — Corrupted, NaN/Inf, or physically implausible ADC histogram after calibration.
  - `AFFINE_MISMATCH` — Unresolvable orientation, spacing, or physical coordinate mismatch across channels/mask.
  - `POST_OP_ONLY` / `SEVERE_ARTEFACT` — Post-resection-only or severe motion/susceptibility distortion.
- **Splitting Rule:** Strictly partitioned at the **patient (`subject_id`) level** (all scans/slices of one patient stay in one partition). Held-out test split is frozen prior to model training and never used for hyperparameter, epoch-count, or threshold tuning.

### 2.2 Radiotherapy Integration Cohort — TCIA `CFB-GBM` v4 (E04a)
`CFB-GBM` v4 contains 264 glioblastoma patients with variable baseline (`T0`) availability (`T1Gd`, `FLAIR`, `ADC`, `CT`, `RTDOSE`, `MASK`, `GTV`). Marginal modality counts do **not** establish patient-level overlap.

- **Patient-Level Modality Availability Matrix (Mandatory Gate):**
  For every subject and timepoint, record binary availability, format, geometry, and quality status for: `T1Gd`, `T1`, `T2`, `FLAIR`, `ADC` (+ scaling status), `CT`, `GTV`, `CTV`, `PTV`, `RTSTRUCT`, individual OARs (`brainstem`, `optic_chiasm`, `left_optic_nerve`, `right_optic_nerve`, `eyes`/`lenses`, `normal_brain`), `RTDOSE`, `RTPLAN`, and MRI-to-CT registration metadata.
- **Case Eligibility Flags:**
  - `dose_inspection_ready`: Valid clinical `RTDOSE` + verified spatial reference, frame of reference, and geometry.
  - `rt_reopt_ready`: Compatible planning `CT` + target & required OAR contours + validated candidate BTV transferred into CT space + specified `matRad` machine/beam configuration + prescription/fractionation. *(Original `RTPLAN` is **not** mandatory to generate fresh paired `matRad` Plan A vs. Plan B.)*
  - `clinical_plan_reconstruction_ready`: Original `RTPLAN` + associated beam/structure references present.
  - `ineligible`: Missing mandatory inputs (logged with explicit reason code; never fabricated from ADC alone).
- **3-Entity E04a Comparison Structure:**
  1. **Clinical `RTDOSE` Reference (Retrospective Only):** Checks CT/MRI/dose alignment and measures retrospective clinical dose received by the candidate BTV. Never treated directly as `Plan A` against a different dose engine.
  2. **`Plan A` (`matRad v3.2.3` Conventional Reference):** Uniform anatomical PTV prescription + declared OAR constraints.
  3. **`Plan B` (`matRad v3.2.3` ADC-Guided SIB):** Exact same CT, base structures, `matRad` version, beam geometry, dose grid, optimization budget, and OAR constraints, adding *only* the experimental candidate BTV boost objective.

### 2.3 Secondary RT Stress-Test Cohort — TCIA `Burdenko-GBM-Progression` (E04b — Parallel Access Check)
- Subject to controlled access (facial re-identification policy). Initiate access check in parallel during Phase 1 without blocking E01–E03 or E04a.
- **Strict Separation Rule:** Burdenko lacks baseline ADC. If approved, it serves exclusively as **E04b** using a deliberately labelled *synthetic BTV* to stress-test DICOM-RT geometry and brainstem/chiasm/optic-nerve constraint handling. E04b synthetic results must **never** be merged into E04a ADC-guided findings, and Burdenko data must not be uploaded to cloud storage unless explicitly permitted by its Data Usage Agreement.

### 2.4 Optional Repeatability Cohort — TCIA `QIN-GBM`
- Repeat baseline diffusion MRI pairs may be used strictly to evaluate ADC habitat test–retest stability (never to inflate supervised training sample size).

---

## 3. Experimental Design Lock (E01–E04)

| Experiment | Method | Primary Metrics & Interpretation Boundary |
| :--- | :--- | :--- |
| **E01** | Pinned `nnU-Net V2` (via MONAI 1.6.2) on UCSF-PDGM adult GBM | Per-class (`WT`, `TC`, `ET`, `NCR/NET`, `ED`) Dice, IoU, HD95 (mm), Surface Dice, Sensitivity, Specificity, Volume Error |
| **E02** | `MONAI SegResNet` on identical patient splits, channels & protocol | Same metrics + GPU VRAM, training time, inference latency vs. E01 |
| **E03** | Calibrated physical ADC (`mm²/s`) habitats inside explicit domains (`WT`, `TC`, `ET`; necrosis-excluded only where labels distinguish necrosis): `Q25` (+ `Q10`/`Q20` sensitivity) vs. 3-cluster K-means (fixed seed, sorted by centroid mean) | Volume ($\text{cm}^3$, %), inter-method Dice/IoU, connected-component fragmentation, sensitivity. Reported strictly as **inter-method agreement**, not histological validation |
| **E04** | **Prerequisite:** TG119 + representative cropped brain CT Octave/`matRad v3.2.3` gate. **E04a:** Matched CFB-GBM 3-entity comparison. **E04b:** Optional Burdenko OAR stress test | Paired `PTV`/`BTV` (`D98`, `D95`, `D50`, `Dmean`, `D2`, CI, HI, dose spill), OAR `Dmax`/`D0.03cc`/`Dmean`/`Vx` PASS/FAIL, paired LQ/Poisson $\Delta TCP$ with low/central/high sensitivity bands, NTCP only if validated parameters exist |

---

## 4. Mandatory Approved Scientific Terminology

All UI labels, database enums, diagrams, reports, and thesis text **must** follow this vocabulary:

| Strictly Approved Wording | Prohibited Overclaiming |
| :--- | :--- |
| **candidate low-ADC region** / **ADC-defined habitat** | "confirmed high-cellularity tissue", "most dangerous cells" |
| **imaging-derived candidate BTV** | "pathology-confirmed biological target volume" |
| **model-estimated TCP (under stated LQ/Poisson assumptions)** | "observed tumour control", "improved survival", "cure rate" |
| **in-silico research simulation** / **experimental boost scenario** | "clinical treatment plan", "recommended prescription" |
| **inter-method agreement** (for Q25 vs. K-means) | "cellularity accuracy" or "biological validation" |
| **infeasible (OAR constraint violation)** | hiding or omitting cases that violate OAR limits |

---

## 5. Data Governance & Cloud-Export Policy

Every dataset registered in PostgreSQL must record: `access_tier` (`public_open` | `public_controlled` | `institutional_restricted`), `license_id`, `usage_policy_url`, `policy_version`, `cloud_export_allowed`, `allowed_compute_locations`, `redistribution_allowed`, and `approval_reference`.

- **`institutional_restricted` (future Stage-2 ORCI data):** Hard-blocked server-side from ever exporting manifests or imaging binaries to personal Google Drive or Google Colab.
- **`public_controlled` (e.g., Burdenko):** Blocked from cloud export unless its signed Data Usage Agreement explicitly permits the target environment.
- **Persistent UI & Report Disclaimer:** Every workstation screen and exported PDF/JSON report displays: *"Research Prototype / In-Silico Simulation — Not for Clinical Treatment Decisions."*
