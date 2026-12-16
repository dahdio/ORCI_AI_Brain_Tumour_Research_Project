---
title: "AI-LATS 10-Phase Development Playbook"
subtitle: "Authoritative Architecture Baseline Rev 2.1.1"
author: "AI-LATS Research & Prototype"
date: "16 December 2026"
lang: en
keywords:
  - AI-LATS
  - brain tumour MRI
  - ADC habitat analysis
  - radiotherapy research simulation
  - nnU-Net V2
  - MONAI
  - matRad
  - PostgreSQL
  - Colab
---

\newpage

# Document control

| Field | Value |
|---|---|
| Document | AI-LATS 10-Phase Development Playbook |
| Revision | 2.1.1 |
| Status | Frozen architecture baseline; Phase 1 verification remains in progress |
| Date | 16 December 2026 |
| Workspace | `F:\Assessment of AI-Assisted Identification of High-Cellularity Brain Tumour Regions and Radiotherapy Dose Optimization Using MRI at ORCI\` |
| Application repository | `AI-LATS/` |
| Diagram directory | `Docs/Essential diagrams/` |
| Planning mode | Architecture and execution planning; no application code is included in this playbook |

## How to interpret this playbook

Rev 2.1.1 freezes the **architecture and research-methodology direction**, not the success of tests that have not yet been run. Phase 1 must verify the remaining environment assumptions. A failed verification is recorded as a blocker and resolved through an explicit ADR amendment or documented fallback; it must not be hidden by silently changing the baseline.

The local computer is deliberately kept free of virtual machines and containers. Google Colab is a separate, remote compute environment and may use a managed virtual machine; this does not introduce a VM on the Windows workstation.

## Executive summary

AI-LATS is a research prototype for an auditable workflow that combines supervised anatomical brain-tumour segmentation, calibrated ADC habitat analysis, imaging-derived candidate biological target volumes (BTVs), and conditional in-silico radiotherapy planning. It is designed to demonstrate technical and dosimetric feasibility on public imaging datasets. It is **not** a clinical treatment-planning system and does not establish histological validation or clinical benefit.

The system uses a Windows 11 development workstation, native PostgreSQL 16, native Memurai Developer 4.3.2 for local development/test message dispatch, a Python local worker, Google Drive as the persistent artifact archive, and Google Colab as the temporary heavy-compute environment. Heavy AI workloads run on a Colab GPU when one is allocated; Octave/matRad testing and optimization use a Colab CPU runtime initially.

The scientific sequence is:

1. Acquire eligible public MRI data and reference masks.
2. Validate image geometry and calibrate ADC values.
3. Train and evaluate supervised anatomical tumour segmentation models.
4. Extract quantitative ADC habitats within explicitly defined tumour domains.
5. Generate and validate candidate low-ADC BTV masks.
6. For eligible matched cases only, conduct in-silico radiotherapy planning and paired evaluation.
7. Archive results with patient-level statistics, complete provenance and limitations.

# 1. Frozen technology and compute baseline

## 1.1 Local workstation

| Domain | Frozen decision | Boundary |
|---|---|---|
| Operating system | Windows 11 Pro | Local development and lightweight execution |
| CPU | Intel Core i5-10210U, 4 cores / 8 threads | Not intended for full 3D model training |
| RAM | 16 GB | Browser, editor, database and local services must be monitored together |
| GPU | Intel UHD Graphics; no NVIDIA CUDA GPU confirmed | No local CUDA training; browser display only |
| Virtualization | No local VMs, Docker, Podman, WSL2 or Hyper-V | Keep the local environment native Windows |
| Persistent research data root | None on F: | `F:\ailats_data\` is removed |
| Local viewing cache | Bounded temporary cache on C:, subject to disk audit | One/few case artifacts at a time; measured cache ceiling |

The source workspace currently resides on F:, which was reported to have approximately 4.8 GB free. Before installing dependencies, check C: and F: again. If C: has sufficient capacity, place PostgreSQL's data directory, Python environments, pnpm store and the bounded viewing cache on C:. The Git repository may remain on F: only if source code and dependency placement do not exhaust the remaining space. Do not assume that moving a package store automatically moves project-local `node_modules` directories.

## 1.2 Local services

| Component | Decision | Responsibility |
|---|---|---|
| PostgreSQL 16 | Native Windows; pending installation | Authoritative relational database, job states, transactional outbox, metadata and provenance |
| Memurai Developer 4.3.2 | Installed and running; `PONG` verified | Redis-compatible local development/test dispatch, cache and coordination |
| Python / FastAPI | Native Windows | API and authenticated artifact/manifest endpoints |
| Local Python worker | Native Windows | Lightweight CPU jobs and local orchestration |
| React / Vite | Native Windows browser development | Research workstation interface |

**Memurai verification status:** the Windows service `Memurai` was observed running, and `memurai-cli.exe ping` returned `PONG`. The SET/GET/DEL and Redis Streams smoke tests remain pending. Memurai Developer Edition is a development/test component; its stated ten-day continuous-uptime restart and non-production licensing boundary must be respected. Stage 2 deployment should use an appropriately licensed Redis Open Source 7-compatible service or another approved implementation.

## 1.3 Queue and durable job design

Use `redis-py` with Redis Streams for local worker dispatch, subject to command-level compatibility testing against Memurai 4.3.2. The intended commands are `XADD`, `XGROUP CREATE`, `XREADGROUP`, `XACK`, `XPENDING` and `XAUTOCLAIM`.

Do not use `arq` as the default queue dependency. Do not select RQ's default prefork worker for native Windows. The chosen implementation is a small, explicit worker around `redis-py` and PostgreSQL.

PostgreSQL remains the durable source of truth. A single PostgreSQL transaction inserts the job and its outbox event. An outbox dispatcher publishes a message to Memurai. The worker reads the stream, claims the job in PostgreSQL using a lease, executes it, commits the result and job state, and only then acknowledges the stream message.

The system must tolerate at-least-once message delivery. It must be idempotent at the database and artifact layer. Redis Streams do not guarantee exactly-once execution. Recovery must cover duplicate publications, worker crashes, expired leases, pending messages, Memurai restarts, outbox reconciliation, bounded retries and terminal failure states.

## 1.4 Persistent artifact storage and Colab staging

| Environment | Role |
|---|---|
| Google Drive (5 TB account capacity) | Primary persistent research archive |
| Colab `/content/work/` | Temporary active compute staging |
| Windows C: cache | Bounded artifact retrieval cache for browser viewing |
| PostgreSQL | Metadata, identifiers, storage keys and checksums only; no medical-image binaries |

Artifacts are stored in Drive and referenced in PostgreSQL by logical fields such as:

- `storage_provider`
- `storage_key`
- `external_file_id`
- `sha256`
- artifact type, creation time and owning job

Application-level immutability is enforced by unique artifact IDs, no overwrite policy, checksums and lineage records. Google Drive itself is not assumed to be immutable.

Colab must copy selected inputs from Drive into `/content/work/`, verify their SHA-256 hashes, execute the job locally in the Colab runtime, and copy completed outputs back to Drive. Do not run random-access nnU-Net training directly against a mounted Drive folder. Use partitioned plain TAR archives where appropriate; NIfTI `.nii.gz` inputs are already compressed, so an additional gzip layer is usually unnecessary.

Colab capacity is variable. At every session start, inspect actual GPU, RAM, disk, OS and software versions. Do not assume a fixed GPU model, VRAM amount, disk capacity or session duration. Save checkpoint snapshots and logs periodically, and verify Drive uploads before deleting temporary working data.

## 1.5 Heavy compute allocation

| Workload | Environment |
|---|---|
| Full 3D nnU-Net V2 training | Colab GPU |
| MONAI SegResNet training | Colab GPU |
| Bulk 3D AI inference | Colab GPU |
| Large imaging preprocessing | Colab, using CPU/GPU as appropriate |
| Octave/matRad dose optimization | Colab CPU initially |
| Small local preprocessing / ADC / BTV utilities | Windows CPU, only when memory-safe |
| React viewer and API development | Windows |

Google AI Pro is treated as an existing premium Colab resource, not as a dedicated always-on GPU server. GPU availability and runtime limits vary. Every experiment must record the actual allocated hardware and runtime environment.

# 2. Frozen research design and scientific guardrails

## 2.1 Project purpose

AI-LATS investigates the feasibility of an integrated workflow for identifying candidate low-ADC tumour subregions from MRI and assessing their implications in a controlled in-silico radiotherapy planning experiment. The project separates anatomical segmentation from downstream ADC habitat extraction.

The project does not establish that low ADC is histologically equivalent to high cellularity. ADC is an imaging surrogate influenced by acquisition, calibration, tissue composition and other factors. Q25-versus-K-means overlap is **inter-method agreement**, not histological validation.

## 2.2 Experiments

| Experiment | Purpose | Primary method |
|---|---|---|
| E01 | Primary anatomical tumour segmentation baseline | nnU-Net V2 |
| E02 | Controlled segmentation benchmark | MONAI SegResNet |
| E03 | Quantitative ADC habitat comparison and candidate BTV derivation | Q25 and 3-cluster K-means across tumour domains |
| E04a | Matched imaging-to-radiotherapy feasibility | Clinical RTDOSE retrospective reference plus paired matRad Plan A / Plan B |
| E04b | Optional RT-engine/OAR stress test | Burdenko DICOM-RT with a clearly labelled synthetic BTV, if access is approved |

E04a and E04b are separate evidence tracks. E04b results must never be presented as ADC-derived findings.

## 2.3 Approved reporting language

Use:

- “candidate low-ADC region”
- “candidate low-ADC habitat”
- “imaging-derived BTV” or “candidate BTV”
- “model-estimated TCP”
- “in-silico research simulation”
- “technical and dosimetric feasibility”

Do not use unsupported claims such as “confirmed high-cellularity tissue”, “histologically validated BTV”, “survival improvement” or “clinical treatment benefit”. The workstation and exported reports must carry a persistent research-only disclaimer: **“Research Prototype / In-Silico Simulation — Not for Clinical Treatment Decisions.”**

## 2.4 Cohort rules

### UCSF-PDGM: E01-E03

UCSF-PDGM is a diffuse-glioma collection, not an automatic 495-patient GBM cohort. Select the adult GBM subset using verified diagnosis and pathology metadata. Do not equate WHO grade 4 alone with histological glioblastoma. Record every inclusion and exclusion decision and reason for the cohort flow diagram.

The collection distributes preprocessed NIfTI data rather than original DICOM. Use a NIfTI-direct adapter. Preserve the applicable per-exam ADC scale-factor source file, version and acquisition/exam mapping. Do not assume a single global scale factor.

### CFB-GBM: E04a candidate cohort

Build a patient-level baseline/timepoint availability matrix before downloading bulk imaging. Verify the actual intersection of MRI sequences, ADC, CT, GTV/structures, RTSTRUCT/OAR availability and RTDOSE. Marginal collection-level modality counts do not prove same-patient availability.

Distinguish:

- `dose_inspection_ready`: valid clinical RTDOSE, spatial reference, frame of reference and geometry.
- `rt_reopt_ready`: planning CT, target/OAR structures, registered candidate BTV, defined matRad machine/beam configuration and prescription.
- `clinical_plan_reconstruction_ready`: original RTPLAN plus its associated beam and structure references.

An original RTPLAN is not mandatory for fresh paired Plan A/Plan B optimization when a new beam arrangement is explicitly defined. It is necessary for reconstruction of the original clinical planning configuration.

### Burdenko: E04b optional track

Check controlled-access and data-use requirements before acquisition or cloud export. Use this dataset only for a separate DICOM-RT/OAR constraint stress test if access is approved. A synthetic BTV is an engineering test target, not an ADC-derived biological result. Keep this evidence separate in the database and thesis.

## 2.5 ADC domains and candidate BTV

E03 must explicitly define the analysis domain:

- Whole Tumour (WT)
- Tumour Core (TC), defined by the dataset's verified compartment semantics (commonly ET + NCR/NET where applicable)
- Enhancing Tumour (ET)
- Necrosis-excluded core only where source labels truly distinguish necrosis from non-enhancing tumour tissue

Do not claim necrosis exclusion when the source label combines necrosis with non-enhancing tumour.

Method A: Q25 thresholding, with Q10 and Q20 sensitivity analyses.

Method B: 3-cluster K-means with fixed seed and clusters sorted by ascending centroid mean ADC. Do not assume raw cluster index zero is the lowest ADC cluster.

Candidate BTV derivation uses a documented rule such as:

$$
\mathrm{BTV}_{candidate} = \mathrm{TumourDomainMask} \cap \mathrm{LowADCMask}
$$

Store pre-filter and post-filter masks, volumes and parameters. Verify that every candidate BTV voxel is contained within its declared tumour domain. Report fragmentation and small-volume warnings. Preserve the original voxel mask separately from any display mesh.

## 2.6 Radiotherapy scientific constraints

No dose may be calculated from MRI/ADC alone. E04 requires valid planning CT, density handling, structures, geometry, registration, machine/beam configuration and prescription.

E04a uses three distinct entities:

1. **Clinical RTDOSE reference:** retrospective alignment and descriptive analysis of original delivered dose to the candidate BTV.
2. **Plan A:** new conventional anatomical-target matRad plan.
3. **Plan B:** new ADC-guided SIB research plan using the same engine and matched planning conditions, adding only the candidate BTV boost objective.

Clinical RTDOSE is not Plan A. Clinical plan reconstruction is a separate task.

For paired Plan A and Plan B, keep CT, base structures, engine version, machine/beam model, dose grid, beam geometry, optimization budget, main target prescription and OAR limits matched. Flag OAR violations as `infeasible_oar_violation`; never hide infeasible cases.

A 3 mm isotropic dose grid is an initial research baseline, not a universal clinical standard. Preserve full relevant beam paths, body contour, targets, OARs and calculation margins when cropping. Run finer-grid sensitivity checks where feasible.

TCP is model-estimated using explicit assumptions and low/central/high sensitivity parameter sets. NTCP is computed only for justified organ/endpoint/fractionation-specific parameters; otherwise report OAR constraint status and mark NTCP as not parameterized/future work.

# 3. Architecture Decision Records

## ADR-001 — Modular monolith and dual execution

Use one modular application architecture with separate processes:

- FastAPI API process.
- Lightweight local Windows Python worker.
- Manifest-driven Google Colab batch runner for heavy AI and RT jobs.

The API and worker share `ailats_core`. Colab does not connect to the local database through an exposed tunnel and is not treated as a permanent worker server.

## ADR-002 — PostgreSQL and Memurai

PostgreSQL 16 is the only durable relational source of truth. Memurai Developer 4.3.2 is the local development/test Redis-compatible message transport. Use `redis-py` and Redis Streams after compatibility testing. Use the PostgreSQL transactional outbox, leases, heartbeats, idempotency and reconciliation. Memurai is not the production deployment target; production requires an appropriately licensed Redis-compatible service.

## ADR-003 — Drive archive and artifact retrieval

Google Drive is the persistent artifact archive. Colab `/content/work/` is temporary compute staging. Windows uses an authenticated FastAPI artifact retrieval service and bounded C: cache. Every artifact has a unique identity and SHA-256 checksum. Medical binaries are not stored in PostgreSQL or Git.

## ADR-004 — Segmentation and ADC separation

Supervised tumour segmentation is kept separate from quantitative ADC habitat analysis. E01 and E02 learn anatomical compartments from reference labels. E03 applies explicit statistical ADC rules downstream. Do not train a second supervised U-Net using Q25/K-means pseudo-labels.

## ADR-005 — Octave/matRad adapter

Use GNU Octave with matRad v3.2.3 on Colab CPU initially. Python performs geometry, registration and input package preparation. Python-generated `.mat` structures must be validated against native matRad examples. MATLAB is a fallback only if Octave/IPOPT or patient-scale indexing/memory limitations block the required research workflow.

# 4. PostgreSQL schema, provenance and governance blueprint

## 4.1 Core relational domains

The schema should cover at least the following logical entities. Exact normalization can be adjusted during database design, but scientific provenance and integrity rules must remain.

| Domain | Main entities |
|---|---|
| Cohort | `datasets`, `subjects`, `cases` |
| Imaging | `imaging_series`, `image_files` |
| Calibration | `adc_calibrations` |
| Models and segmentation | `model_versions`, `segmentation_runs`, `segmentations` |
| ADC and BTV | `adc_analyses`, `habitat_results`, `btv_results` |
| Radiotherapy | `rt_studies`, `rt_plans`, `dose_results` |
| Experiments | `experiments`, `evaluation_results` |
| Operations | `jobs`, `job_outbox` |
| Artifacts | `artifacts`, `artifact_lineage` |

Use UUID primary keys, timestamps, strict foreign keys, appropriate unique constraints and JSONB for variable metadata/configurations where relational columns are not appropriate.

## 4.2 Case-scoped and global artifacts

Maintain two artifact categories:

- **Case-scoped:** MRI, ADC, masks, BTVs, dose grids and other patient/timepoint-specific outputs. These have non-null `case_id` and a unique `(case_id, id)` key. Derived records reference them using composite foreign keys `(case_id, artifact_id)`.
- **Global:** model checkpoints, shared configuration files, software/reference tables and other shared resources. These may have `case_id IS NULL` and must not be forced into case-scoped constraints.

For multi-input derived results, use junction tables carrying `case_id` and composite references to each case-scoped artifact. This prevents cross-case and cross-timepoint contamination at the database level.

## 4.3 Dataset governance fields

The `datasets` entity must include governance information such as:

- `access_tier`
- `license_id`
- `usage_policy_url`
- `policy_version`
- `cloud_export_allowed`
- `allowed_compute_locations`
- `redistribution_allowed`
- `approval_reference`

Enforce export decisions server-side before producing a Colab manifest. Institutional-restricted ORCI data must be hard-blocked from personal Google Drive and Colab unless an approved governance arrangement explicitly changes that rule.

## 4.4 Job and outbox fields

The job model should include:

- `job_id`, `job_type`, `execution_mode`
- status and stage
- `attempt_number`, retry limit and idempotency key
- worker identity, lease expiry and heartbeat timestamp
- start/completion timestamps
- structured error code/detail
- manifest schema version and manifest hash
- compute environment metadata

The outbox records the dispatch event in the same transaction as job creation. Reconciliation republishes events that were not safely dispatched. Redis message acknowledgement follows successful durable result commit.

## 4.5 Manifest authentication and idempotency

`job_manifest.json` and `result_manifest.json` should include:

- `manifest_schema_version`
- `job_id`
- `idempotency_key`
- `attempt_number`
- `parent_artifact_ids`
- input/output SHA-256 checksums
- `config_hash`
- dataset access policy metadata
- compute environment telemetry
- signing key identifier and signature

Canonicalize the manifest before signing. HMAC secrets must be stored outside Git and Drive, in Windows environment/credential storage and Colab Secrets respectively. An asymmetric signature scheme such as Ed25519 is an optional stronger design when key separation is required. Never place the signing secret in the manifest itself.

# 5. Ten-phase implementation roadmap

## Phase 1 — Environment verification, protocol lock, ADRs and core blueprint diagrams

**Objective:** Close remaining environment and scientific-design unknowns before application code is written.

### Tasks

1. **Disk and dependency placement audit**
   - Check free space on C: and F:.
   - Keep F: free from imaging data; it has approximately 4.8 GB free based on the prior audit.
   - Decide whether the Git workspace remains on F: or moves, and where project-local `node_modules` will live.
   - Place PostgreSQL `PGDATA`, Python environments, pnpm store and bounded viewing cache on C: if capacity is adequate.

2. **Memurai verification**
   - Confirm Windows service `Memurai` is running.
   - Verify `PING` and SET/GET/DEL.
   - Verify Redis Streams operations: `XADD`, `XGROUP CREATE`, `XREADGROUP`, `XACK`, `XPENDING` and `XAUTOCLAIM`.
   - Test pending-message recovery and restart behaviour before relying on Streams in Phase 2.

3. **Native PostgreSQL 16 setup**
   - Install PostgreSQL 16 natively on Windows.
   - Place `PGDATA` on C: only after disk capacity is checked.
   - Create development role and `ailats_dev` database.
   - Verify local `psql` authentication and connection.

4. **Colab runtime verification**
   - CPU runtime: record Linux distribution and Octave version; clone matRad v3.2.3; run official `matRad_example2_photons.m` TG119 photon workflow through dose-influence calculation and IPOPT fluence optimization.
   - GPU runtime: inspect `nvidia-smi`, disk and RAM; verify PyTorch CUDA, MONAI 1.6.2 and an exact tested nnU-Net V2 version.
   - Record actual runtime hardware and package versions. Do not assume fixed Colab capacity.

5. **Scientific protocol and governance lock**
   - Finalize adult GBM pathology inclusion/exclusion rules.
   - Define the CFB-GBM patient-level availability matrix.
   - Check Burdenko access and data-use requirements in parallel.
   - Freeze the approved reporting terminology and research-only disclaimer.

6. **Repository skeleton and ADRs**
   - Establish the modular monorepo directory structure.
   - Write ADR-001 through ADR-005 using the decisions in this playbook.

### Diagrams

- **01 — Research Conceptual Framework:** seven-stage research spine; distinguish imaging surrogate from clinical/histological proof.
- **02 — System Architecture:** five layers; FastAPI, local worker, shared `ailats_core`, PostgreSQL, Memurai, Drive artifact service and Colab batch runner.
- **11 — Experimental Design and Validation:** E01-E03 lanes, conditional E04a/E04b, patient-level splits and TG119 verification gate.

### Exit gate

C: capacity and dependency placement resolved; PostgreSQL 16 connectivity verified; Memurai basic and Streams tests passed; Colab GPU inspected; Colab CPU Octave/matRad TG119 optimizer verified; adult GBM protocol and E04 eligibility definition frozen; ADRs 001-005 reviewed; Diagrams 01, 02 and 11 reviewed.

## Phase 2 — PostgreSQL schema, transactional outbox, Memurai worker and Colab manifest bridge

**Objective:** Build the durable metadata/provenance engine and dual-execution orchestration before ingesting medical images.

### Tasks

1. Implement PostgreSQL migrations for datasets, subjects, cases, imaging, ADC calibration, models, segmentation, habitat/BTV, radiotherapy, experiments, jobs, outbox, artifacts and artifact lineage.
2. Enforce case-scoped/global artifact separation and composite foreign keys for case-scoped relationships.
3. Build `packages/python/ailats_core/` with domain models, Pydantic v2 contracts, geometry assertions, repositories, artifact metadata and manifest packaging.
4. Build FastAPI routes for health, datasets, cases, jobs, manifest export/import and artifact retrieval. Generate TypeScript types from OpenAPI.
5. Implement the native Windows worker using `redis-py`, Memurai Streams and PostgreSQL job leases/outbox.
6. Implement authenticated, idempotent Colab manifest exchange. Verify hashes, signing/authentication, dataset governance and duplicate result handling.

### Diagrams

- **09 — PostgreSQL ERD:** crow's-foot relationships, dataset/subject/case hierarchy, global vs. case-scoped artifacts, `artifact_lineage`, `job_outbox` and model versions.
- **10 — Background Job Sequence:** user, React, FastAPI, PostgreSQL, Memurai, local worker, Colab runner and Drive/file storage interactions.

### Exit gate

A local Streams job completes with durable PostgreSQL state; a simulated worker crash is recovered; an outbox reconciliation test succeeds; a dummy Colab manifest is exported, executed, signed/validated and imported idempotently with verified checksums.

## Phase 3 — TCIA pilot, modality matrix, source adapters, preprocessing and dual-ADC calibration

**Objective:** Produce geometry-verified, unit-calibrated, auditable research cases.

### Tasks

1. Acquire a 10-case UCSF-PDGM pilot and the relevant pathology metadata and per-exam ADC scale-factor table. Store source/version details in the dataset record.
2. Filter the adult GBM cohort using verified diagnosis/pathology metadata. Preserve all exclusions and reasons.
3. Parse CFB-GBM v4 availability metadata before downloading bulk imaging. Compute the patient/timepoint intersection of MRI, ADC, CT, RTDOSE and structure availability; inspect RTSTRUCT/OAR and RTPLAN availability separately.
4. Build separate source adapters:
   - UCSF-PDGM NIfTI-direct adapter.
   - DICOM-source adapter for collections distributed as DICOM/DICOM-RT.
5. Verify geometry: orientation, spacing, physical units, affine consistency and image-to-mask alignment.
6. Co-register intra-subject modalities. Use continuous interpolation for intensity images and nearest-neighbour interpolation for discrete labelmaps.
7. Apply the correct per-exam ADC scale factor exactly once to create immutable `adc_calibrated_mm2s`. Keep calibrated physical ADC separate from any normalized model input copy.
8. Reject missing or incompatible inputs through structured QC exclusion codes. Never zero-fill a missing modality or silently discard a case.
9. Generate an asymmetric geometric NIfTI phantom for orientation testing.
10. Measure storage expansion per case across raw/supplied files, converted/registered files, calibrated ADC, nnU-Net preprocessing, checkpoints, predictions and RT outputs. Forecast Drive and Colab storage needs empirically.

### Diagram

- **03 — Imaging Acquisition and Preprocessing:** compatibility decision, NIfTI and DICOM branches, geometry checks, calibrated/normalized ADC split and QC rejection branch.

### Exit gate

Ten pilot cases and the CFB-GBM availability matrix are represented in PostgreSQL; cohort exclusions are traceable; geometry/ADC assertions pass; empirical storage forecast is documented; asymmetric phantom is generated.

## Phase 4 — React workstation, Drive artifact retrieval and Cornerstone3D MPR viewer

**Objective:** Deliver a memory-conscious, geometry-trustworthy browser workstation before integrating AI models.

### Tasks

1. Build React, Vite, TypeScript and Tailwind application shell with feature areas for dashboard, cases, imaging, segmentation, ADC analysis, BTV, radiotherapy, comparison, experiments and reports.
2. Add persistent case context: case ID, dataset, timepoint, selected series and readiness flags.
3. Add research-only banner and honest empty states. Display `Unavailable` or `N/A` rather than inventing zero values.
4. Build authenticated FastAPI artifact retrieval by Drive `external_file_id`. Verify SHA-256 before first serve; cache to a bounded C: directory; support HTTP Range; implement eviction and cache integrity handling.
5. Integrate Cornerstone3D axial, sagittal and coronal MPR viewports with physical-coordinate linked crosshairs, sequence switching, window/level, pan/zoom and reference mask overlays.
6. Manage WebGL texture disposal and lazy loading. Evaluate COOP/COEP requirements before enabling cross-origin isolation globally; verify external resource compatibility.
7. Load the asymmetric phantom and a real pilot case. Verify left/right orientation and overlay geometry in all planes.

### Diagram

- **12 — Frontend Navigation Map:** case-centred workstation hierarchy and module relationships.

### Exit gate — Milestone 1

The asymmetric phantom shows no left/right inversion; physical crosshairs link correctly across planes; a real UCSF-PDGM case and reference mask load with verified geometry; resource disposal and bounded cache behaviour pass tests.

## Phase 5 — Supervised segmentation with nnU-Net V2 and MONAI SegResNet

**Objective:** Train, benchmark and integrate reproducible anatomical tumour segmentation.

### Tasks

1. Freeze patient-level splits grouped by `subject_id`. No patient or timepoint leakage across partitions. Record random seed, manifest hash and split file.
2. Build nnU-Net `Dataset501_Glioma` with verified channel order where all channels are available: `0000=T1`, `0001=T1ce`, `0002=T2`, `0003=FLAIR`. Keep ADC outside the baseline four-channel model.
3. Stage partitioned archives from Drive to Colab `/content/work/` and verify hashes before use.
4. Run a small smoke test for data format, training, checkpoint persistence, resume and output geometry.
5. Pin exact MONAI 1.6.2 and an exact tested nnU-Net V2 version. Test `monai.apps.nnunet.nnUNetV2Runner`; use the pinned nnU-Net CLI directly if wrapper friction occurs, while retaining MONAI for the comparison model, transforms and metrics.
6. Freeze trainer/epoch budget using predefined pilot criteria, not held-out test results. Record whether the selected trainer uses 250, 500, 1000 or another justified epoch configuration.
7. Train E01 nnU-Net V2 and E02 MONAI SegResNet using identical patient splits, input channels and evaluation protocols.
8. Discover checkpoint format dynamically (`.pth` or `.safetensors`) based on the pinned version. Sync completed checkpoint snapshots and logs to Drive; verify uploads; use supported resume options.
9. Evaluate per class/compartment with Dice, IoU, HD95 in mm, Surface Dice, sensitivity, specificity, precision and volume error. Report per-case and cohort-level results.
10. Integrate predictions into the viewer, preserving source geometry and immutable segmentation versions.

### Diagram

- **04 — AI Segmentation Workflow:** reference labels enter evaluation separately; E01 and E02 are parallel models on identical splits.

### Exit gate — Milestone 2

Repeated inference under a frozen model/config produces reproducible outputs; affine/spacing are preserved; overlays align in Cornerstone3D; complete held-out E01/E02 metrics and model provenance are recorded in PostgreSQL.

## Phase 6 — ADC habitats, candidate BTV and 3D visualization

**Objective:** Deliver the quantitative-imaging contribution with full parameter transparency and sensitivity analysis.

### Tasks

1. Reject analysis unless ADC calibration is verified and ADC/tumour geometry is compatible.
2. Support WT, TC and ET analysis domains. Enable necrosis exclusion only where source labels separate necrosis from non-enhancing tumour.
3. Compute finite-voxel counts and ADC summaries in physical units: minimum, Q10, Q20, Q25, median, mean, standard deviation and IQR.
4. Method A: Q25 low-ADC threshold with Q10/Q20 sensitivity runs.
5. Method B: 3-cluster K-means with fixed seed, fitting only eligible intratumoral voxels and sorting clusters by centroid mean ADC.
6. Compare Q25 and K-means low-ADC masks using Dice/IoU, volume, centroid/boundary shift and connected-component fragmentation. Label these as inter-method agreement.
7. Generate candidate BTV by a documented tumour-domain/low-ADC intersection rule. Preserve pre-filter and post-filter masks/volumes. Validate 100% containment and record fragmentation warnings.
8. Build Plotly ADC histograms and VTK.js 3D surfaces. Keep rendered meshes separate from scientific voxel masks.
9. When parameters change, create a new immutable BTV version and mark downstream radiotherapy plans as linked to the previous BTV version.

### Diagrams

- **05 — ADC Habitat Identification:** Q25 and K-means as parallel quantitative approaches.
- **06 — Candidate BTV Generation and Validation:** intersection rule, pre/post-filter audit, containment and fragmentation checks.

### Exit gate — Milestone 3

Synthetic analytical tests pass; each eligible real case has traceable Q25/K-means outputs; candidate BTV masks pass containment and geometry checks; histogram and 3D views render; parameter changes produce new versions and stale-downstream flags.

## Phase 7 — matRad Octave adapter, MRI-to-CT fusion and paired E04 planning

**Objective:** Connect candidate BTVs to validated in-silico radiotherapy optimization.

### Tasks

1. Confirm E04 eligibility using the refined flags. Never calculate dose from MRI/ADC alone.
2. Register MRI to planning CT with documented transformation provenance and QA. Resample discrete masks with nearest-neighbour interpolation.
3. Export BTV and relevant structures as NIfTI and DICOM RTSTRUCT for independent inspection in 3D Slicer/SlicerRT.
4. Prepare Python-generated matRad `.mat` packages with `ct` and `cst` structures. Validate expected fields, dimensions, voxel indices, resolution, coordinates and physical geometry against native matRad examples.
5. Run a representative brain CT computational test in Colab CPU Octave. Start with an initial 3 mm isotropic research dose grid, preserve relevant beam paths and calculation margins, and record indexing/memory behaviour. Run finer-grid sensitivity where feasible.
6. E04a Entity 1: analyse the original clinical RTDOSE retrospectively when dose geometry and frame of reference are valid. This is not Plan A.
7. E04a Plan A: generate a new conventional anatomical-target matRad plan.
8. E04a Plan B: generate a new ADC-guided SIB research plan using matched CT, base structures, machine/beam model, grid, beam geometry, optimization effort, main prescription and OAR constraints; add only the candidate-BTV boost objective.
9. E04b, if access is approved: run a separate OAR stress-test with synthetic BTV on Burdenko DICOM-RT data. Do not merge these results with E04a ADC findings.
10. Mark all OAR constraint violations as `infeasible_oar_violation` and preserve failed/infeasible cases.

### Diagram

- **07 — Radiotherapy Simulation Workflow:** hard compatibility gate, MRI-to-CT transfer, Plan A/Plan B branches, matRad and explicit research-simulation label.

### Exit gate — Milestone 4a

Validated `.mat` structures run in Octave/matRad; a representative brain CT resource/indexing test passes or produces a documented MATLAB fallback decision; paired Plan A and Plan B dose grids are generated for eligible matched cases, imported with SHA-256 verification and independently checked in SlicerRT.

## Phase 8 — DVH, OAR constraints, TCP sensitivity and comparative analytics

**Objective:** Quantify dosimetric and radiobiological trade-offs transparently.

### Tasks

1. Compute cumulative and differential DVHs with identical binning for paired plans.
2. Report target and BTV metrics including D98, D95, D50, Dmean, D2, conformity/homogeneity indices where definitions are appropriate, and dose-gradient spill.
3. Report normal brain mean dose and Vx with explicit percentage or volume units. Report brainstem, optic chiasm and optic nerve metrics such as Dmax and D0.03cc where structures and calculation support them.
4. Cross-check DVHs against SlicerRT on defined verification cases and predeclared tolerances.
5. Implement LQ/Poisson TCP with explicit alpha, beta, alpha/beta, fractionation, clonogen assumptions and cited parameter provenance.
6. Compare paired delta TCP under identical assumptions and mandatory low/central/high sensitivity parameter sets.
7. Compute NTCP only for justified organ/endpoint/fractionation parameters. Otherwise show OAR constraint pass/fail and mark NTCP as not parameterized/future work.
8. Build paired DVH overlays, patient-level dot plots, TCP sensitivity curves, dose-difference views and prominent OAR violation banners.
9. Keep clinical-delivered RTDOSE metrics distinct from newly optimized matRad plan metrics.

### Diagram

- **08 — DVH and Radiobiological Evaluation:** dosimetric and radiobiological branches converge into paired comparison and OAR safety checks.

### Exit gate — Milestone 4b

DVH results match SlicerRT within predeclared tolerance; OAR violations block feasible status; TCP shows model assumptions and uncertainty bands; NTCP is only displayed where justified; clinical and research dose origins remain distinguishable.

## Phase 9 — Five-tier verification, adversarial testing and frozen experiments

**Objective:** Demonstrate software reliability and statistical integrity.

### Five test tiers

1. **Unit tests:** ADC scaling, Q10/Q20/Q25, K-means sorting, geometry transforms, Dice/HD95, DVH binning and LQ/TCP calculations.
2. **Integration tests:** FastAPI, PostgreSQL, outbox, Memurai Streams, local worker, Drive API cache and Colab result import.
3. **Data-contract tests:** orientation, spacing, affine, units, calibration provenance and modality readiness on real fixtures.
4. **Adversarial/failure tests:** bad checksum, duplicate manifest replay, worker crash, Memurai restart, expired lease, Colab disconnect and resume, missing ADC scale, Octave/IPOPT failure, cross-case FK rejection, restricted cloud export and infeasible OAR boost.
5. **Golden-case E2E regression:** deterministic selected case from ingestion through report export.

### Frozen experiment execution

Lock dataset versions, subject-level splits, git commit, model versions, preprocessing transforms, ADC parameters, radiotherapy engine/configuration and statistical plan before final evaluation.

Use the patient as the independent statistical unit, never slices or voxels. Report distributions such as mean ± SD and median/IQR, paired tests appropriate to the data, and patient-level bootstrap confidence intervals. Document poor segmentation cases, fragmented/artifactual habitats, excluded cases and infeasible RT boosts.

Complete the CLAIM 2024 reporting checklist and maintain a cohort flow diagram with exclusion reasons.

### Exit gate

All five test tiers pass; final E01-E04 artifacts, manifests, statistics and failure audits are frozen and archived; CLAIM reporting gaps are documented and resolved or explicitly listed.

## Phase 10 — Reproducible reporting, thesis packaging and ORCI translation preparation

**Objective:** Package the verified prototype and results for academic defence and future institutional validation planning.

### Tasks

1. Generate per-case/experiment PDF and JSON reports containing dataset/DOI/version, modality inventory, checkpoint hash, compute telemetry, ADC scale factor and habitat rule, BTV volume, engine version, DVH/OAR status, TCP assumptions/sensitivity, linked figures/artifact IDs, limitations and research-only disclaimer.
2. Finalize all 12 diagrams in editable `.drawio`, vector `.svg` and 300-DPI `.png` formats under `Docs/Essential diagrams/`.
3. Export authentic figures from Cornerstone3D, VTK.js, Plotly.js and SlicerRT. Do not substitute mockups for scientific results.
4. Rehearse a 12-step demonstration: case selection; modality/geometry review; segmentation; segmentation metrics; ADC analysis; 3D candidate BTV; planning eligibility; Plan A/Plan B comparison; DVH/OAR review; TCP sensitivity; report export; limitations and future work.
5. Prepare `docs/research/orci_validation_protocol.md` covering ethics/institutional approvals, de-identification, local MRI/ADC scaling audit, clinical expert review, and local TPS interoperability. Stage-2 ORCI data must follow institutional rules and must not be sent to personal Drive/Colab without explicit authorization.
6. Document the future migration from Memurai Developer to an appropriately licensed Linux Redis-compatible deployment.

### Exit gate

The application starts reproducibly; frozen E01-E04 reports are exported; all twelve diagrams and authentic results figures are archived; the live demonstration is rehearsed; the ORCI validation protocol clearly separates future clinical validation from the public-data research prototype.

# 6. Twelve-diagram production register

All diagrams are stored in `Docs/Essential diagrams/` with three deliverable formats: editable `.drawio`, vector `.svg` and 300-DPI `.png`.

| # | Filename | Phase | Required content |
|---:|---|---:|---|
| 01 | `01_research_conceptual_framework` | 1 | Seven-stage research spine; imaging surrogate vs proof |
| 02 | `02_system_architecture` | 1 | Five-layer architecture; API, local worker, Colab runner, PostgreSQL, Memurai and Drive |
| 03 | `03_imaging_preprocessing_workflow` | 3 | NIfTI/DICOM adapters, geometry gate, ADC calibration and QC rejection |
| 04 | `04_ai_tumour_segmentation_workflow` | 5 | E01/E02 parallel models; reference labels enter evaluation separately |
| 05 | `05_adc_habitat_identification` | 6 | Q25 and K-means branches; explicit tumour domains |
| 06 | `06_candidate_btv_generation_validation` | 6 | BTV intersection, pre/post filtering, containment and fragmentation |
| 07 | `07_radiotherapy_simulation_workflow` | 7 | Eligibility gate, MRI-CT transfer and paired matRad plans |
| 08 | `08_dvh_radiobiological_evaluation` | 8 | DVHs, OAR constraints and sensitivity-bounded TCP |
| 09 | `09_database_erd_postgresql` | 2 | Cohort hierarchy, global/case artifacts, lineage and outbox |
| 10 | `10_background_job_sequence` | 2 | Seven-plus lifelines including storage, local worker and Colab exchange |
| 11 | `11_experimental_design_validation` | 1 | E01-E03, conditional E04a/E04b and TG119 gate |
| 12 | `12_frontend_navigation_map` | 4 | Case-centred workstation navigation and modules |

Use consistent colours: blue for imaging/preprocessing; green for AI/ADC; amber for BTV/radiotherapy; purple for evaluation; grey for storage/infrastructure; red for errors, QC rejection and infeasibility.

Diagrams are phase-entry design gates. Draft before implementation, then revise to match the verified implementation before final thesis use.

# 7. Phase 1 execution checklist

Execute in this order. Do not begin application implementation until Phase 1 exit criteria are met or every unresolved item has a documented owner, fallback and deferral reason.

## Step 1 — Disk and dependency placement

- [ ] Check C: and F: free space.
- [ ] Decide whether repository remains on F: or moves to a more suitable local path.
- [ ] Decide where project-local `node_modules` will live.
- [ ] Choose C: locations for PostgreSQL `PGDATA`, Python virtual environments, pnpm store and viewing cache if capacity permits.
- [ ] Confirm F: is not used as the research-data root.

PowerShell audit:

```powershell
Get-PSDrive C, F |
    Select-Object Name,
        @{Name="UsedGB";Expression={[math]::Round($_.Used / 1GB, 2)}},
        @{Name="FreeGB";Expression={[math]::Round($_.Free / 1GB, 2)}}
```

## Step 2 — Memurai verification

- [x] Windows service installed and running.
- [x] `PING` returns `PONG`.
- [ ] SET/GET/DEL roundtrip passes.
- [ ] Redis Streams command suite passes.
- [ ] Consumer-group pending/recovery test passes.
- [ ] Restart/reconciliation behaviour is documented.

## Step 3 — PostgreSQL 16

- [ ] Install PostgreSQL 16 natively on Windows.
- [ ] Place `PGDATA` on C: after the disk audit.
- [ ] Create development role and `ailats_dev` database.
- [ ] Verify `psql` connection and migration permissions.
- [ ] Confirm backups are separate from Drive streaming and application artifact storage.

## Step 4 — Colab CPU and matRad

- [ ] Inspect Linux distribution and system resources.
- [ ] Inspect actual Octave version.
- [ ] Clone matRad repository pinned to `v3.2.3`.
- [ ] Locate and verify the applicable IPOPT MEX interface.
- [ ] Run the official TG119 photon example through dose influence and fluence optimization.
- [ ] Save logs, package versions, runtime metadata and result manifest to Drive.
- [ ] Record any incompatibility rather than silently changing Octave versions.

## Step 5 — Colab GPU and AI stack

- [ ] Inspect actual GPU using `nvidia-smi`.
- [ ] Inspect `/content` disk and system RAM.
- [ ] Verify PyTorch detects CUDA and can allocate/use the GPU.
- [ ] Install/verify MONAI 1.6.2.
- [ ] Pin and test one exact nnU-Net V2 version.
- [ ] Verify `nnUNetV2Runner` or document the CLI fallback.
- [ ] Record software/hardware telemetry.

## Step 6 — Protocol, ADRs and diagrams

- [ ] Freeze adult GBM inclusion/exclusion protocol.
- [ ] Define CFB-GBM patient-level modality matrix.
- [ ] Record Burdenko access/data-use decision status.
- [ ] Write ADR-001 through ADR-005.
- [ ] Draft Diagrams 01, 02 and 11.
- [ ] Review all Phase 1 exit criteria and document unresolved items.

# 8. Project-wide non-negotiable rules

1. **Geometry integrity:** verify affine, spacing, orientation and coordinate frames at every transition from MRI to mask, ADC, BTV, CT and dose.
2. **Scientific provenance:** every displayed/exported result traces to case, artifact IDs, hashes, model version, configuration and software commit.
3. **No patient mixing:** database-level case-scoped composite keys protect all derived artifact relationships.
4. **No binary database storage:** NIfTI, DICOM, RTDOSE and checkpoints live in artifact storage, not PostgreSQL `BYTEA` or base64 columns.
5. **No hidden missing data:** missing modalities, calibration failures and geometry mismatches are explicit QC outcomes.
6. **No surrogate overclaim:** low ADC is a candidate imaging habitat, not histological proof of cellularity.
7. **No synthetic clinical claims:** synthetic BTV is used only for clearly labelled engineering stress testing.
8. **No dose from MRI/ADC alone:** radiotherapy eligibility requires valid CT, structures, geometry and planning configuration.
9. **No concealment of infeasibility:** OAR violations remain visible and prevent feasible status.
10. **No Colab permanence assumption:** all batch work is resumable, checksummed and archived outside the runtime.
11. **No cloud-policy bypass:** access-tier restrictions are enforced server-side before manifest creation.
12. **No premature scaling:** complete the ten-case pilot and measure storage/compute before downloading or training on the full cohort.

# 9. Final project status and decision boundary

## Confirmed

- Windows 11 Pro workstation.
- Intel Core i5-10210U, 16 GB RAM and Intel UHD graphics; no local NVIDIA CUDA GPU.
- No local VMs, Docker, Podman, WSL2 or Hyper-V.
- F: drive previously reported with approximately 4.8 GB free; `F:\ailats_data\` removed.
- Memurai Developer 4.3.2 installed as a Windows service; service running and `PONG` verified.
- Google AI Pro Colab and Google Drive archive strategy selected.

## Pending verification

- C: drive capacity and final dependency placement.
- Memurai SET/GET/DEL and Redis Streams compatibility.
- Native PostgreSQL 16 installation and connectivity.
- Colab CPU Octave/matRad TG119 optimizer execution.
- Colab GPU allocation and AI software compatibility.
- Final written adult GBM inclusion criteria and CFB-GBM modality matrix specification.
- ADR-001 through ADR-005 and Diagrams 01, 02 and 11.

## Baseline freeze rule

Rev 2.1.1 is frozen as the architecture and research-planning baseline. Implementation details may be refined only when a verification test, resource limit, dataset policy or scientific review demonstrates that a change is necessary. Such a change must be recorded in an ADR amendment with its reason, impact, verification evidence and revised exit criteria.

**End of AI-LATS 10-Phase Development Playbook — Rev 2.1.1.**
