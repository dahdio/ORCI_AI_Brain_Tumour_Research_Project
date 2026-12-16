---
title: "AI-LATS Master Research & Prototype Handbook - Revision 2.1.1"
source: "AI_LATS_Research_and_Prototype_Handbook_Rev2.1.1.pdf"
revision: "2.1.1"
conversion: "PDF text and table extraction"
---
# AI-LATS Master Research & Prototype Handbook

**Revision 2.1.1 | 16 December 2026**

> Research prototype only - not for clinical treatment decisions.

> **Conversion note:** This Markdown file was extracted from the authoritative Rev 2.1.1 PDF. Text, headings and detected tables are preserved as Markdown. Running page headers/footers have been removed. The original page sequence is retained through source-page comments.

<!-- Source PDF page 1 -->

**RESEARCH DESIGN  |  AI ENGINEERING  |  MEDICAL PHYSICS**

#### AI-LATS | REVISION 2.1.1

# AI-LATS Master Research & Prototype Handbook

Scientific methodology, AI engineering, data governance, radiotherapy simulation

and the frozen implementation architecture.

**AUTHORITATIVE BASELINE**

Windows 11 native development | PostgreSQL 16 | Memurai 4.3.2

Google Drive archive | Google AI Pro Colab | GNU Octave + matRad v3.2.3

Frozen architecture baseline | 16 December 2026

Research prototype only - not for clinical treatment decisions

<!-- Source PDF page 2 -->

## Revision 2.1.1 - authoritative update and reading precedence

This update is dated 16 December 2026. It freezes the current project architecture and clarifies how to read the detailed Rev 2.0 handbook material that follows this update section. The original technical chapters are retained as background; this front section is controlling wherever an earlier statement conflicts with the decisions below.

**Document precedence**

Rev 2.1.1 controls the implementation environment, local infrastructure, storage topology, job execution, database provenance, dataset governance and matRad integration. Older statements that imply a local imaging-data root, Docker/WSL2/VMs, MATLAB as the primary engine, or an always-on Colab worker are superseded.

#### What remains unchanged

- The research question, aim and two-objective structure remain intact.
- The scientific separation between supervised anatomical tumour segmentation and downstream ADC habitat analysis remains mandatory.

- A low-ADC habitat is a candidate imaging-derived region, not proof of histological high cellularity.
- Radiotherapy calculations are in-silico research simulations; the prototype is not a clinical treatment-planning system.

#### Reading guide

| Part | Controlling subject |
| --- | --- |
| A | Frozen technology, local Windows environment and compute boundaries |
| B | Google Drive storage, Colab staging and artifact retrieval |
| C | PostgreSQL, Memurai Streams, transactional outbox and job recovery |
| D | Dataset governance, cohort selection and imaging provenance |
| E | E01-E03 AI segmentation and ADC habitat experiments |
| F | E04 radiotherapy eligibility, matRad adapter and dose comparison |
| G | Ten-phase roadmap, Phase 1 verification and diagram register |

<!-- Source PDF page 3 -->

## A. Frozen technology and execution baseline

AI-LATS is a Windows-native local application with separate local and cloud execution modes. The local machine handles application development, metadata, API requests, lightweight jobs and result inspection. Heavy 3D AI work and the initial radiotherapy optimization environment run in Colab.

| Domain | Frozen decision | Boundary |
| --- | --- | --- |
| Local OS / CPU | Windows 11 Pro; Intel Core i5-10210U, 4 cores / 8 threads | Development and lightweight processing only. |
| RAM / GPU | 16 GB RAM; Intel UHD graphics; no NVIDIA CUDA GPU | No local nnU-Net or SegResNet training. |
| Virtualization | No Docker, Podman, WSL2, Hyper-V or local VMs | Do not add a VM to host a local dependency. |
| Database | Native Windows PostgreSQL 16 | Durable metadata, provenance, job state and outbox. |
| Redis-compatible service | Memurai Developer 4.3.2, native Windows | Local development/test dispatch and coordination. |
| Python queue client | redis-py with Redis Streams | Custom Windows worker; no RQ/arq dependency selected. |
| Persistent archive | Google Drive, 5 TB plan | Primary research artifact archive, subject to quota and access-policy checks. |
| Cloud compute | Google Colab via paid Google AI Pro | Premium, dynamic compute; not a dedicated always-on server. |
| Radiotherapy | GNU Octave + matRad v3.2.3 in Colab CPU runtime | Octave/IPOPT and representative case feasibility remain to be verified. |
| Local cache | Bounded temporary cache on C: | Only after C: capacity audit; no persistent full cohort cache. |

**Confirmed local milestone**

Memurai Developer 4.3.2 is installed on Windows, its Memurai service is running, and `memurai-cli ping` returned `PONG`. This verifies basic connectivity only; the full Redis Streams command set remains a Phase 1 compatibility test.

#### Memurai licence boundary

Memurai Developer Edition is a development and testing service, not the production Redis deployment. It has a 10-day continuous-uptime restart boundary and production-use restrictions. Stage 2 production deployment should use an appropriately licensed Redis-compatible service, such as Redis Open Source on Linux, after testing the application's exact command set.

#### The F: drive is not a data root

The F: drive was measured at approximately 4.8 GB free. `F:\ailats_data\` is permanently removed. Keep the existing Git workspace on F: only if dependency placement and repository growth remain safe. Move PostgreSQL data, Python environments, pnpm store and the viewing cache to C: only after verifying available capacity.

<!-- Source PDF page 4 -->

## B. Storage topology and artifact retrieval

| Location | Role | Operational rule |
| --- | --- | --- |
| Google Drive /AI-LATS/ | Persistent archive | Raw public datasets, converted files, masks, checkpoints, experiment outputs, manifests and reports. |
| Colab /content/work/ | Temporary compute staging | Copy only selected inputs here; process from local runtime storage; do not train from mounted Drive paths. |
| Windows C: | Database and bounded cache | PGDATA and cache only after disk-capacity review; cache one or a few requested artifacts, not full cohorts. |
| Windows F: workspace | Source code and documentation | Keep medical binaries, model weights and large temporary files out of Git and the source workspace. |

#### Logical artifact reference

Each artifact record should include `storage_provider`, `storage_key`, `external_file_id`, `sha256`, `mime_type`, `artifact_type`, creation provenance and immutability status. Store Google Drive file IDs; do not rely on file names or display paths as unique identifiers. Every revision creates a new artifact ID rather than overwriting an existing artifact.

#### FastAPI Artifact Retrieval Service

1. React requests an authorized artifact by `artifact_id`, not by an arbitrary Drive path.

2. FastAPI checks case access and reads the artifact metadata from PostgreSQL.

3. The backend retrieves the file by Google Drive `external_file_id` using an OAuth-authorized Drive API client.

4.  For a complete cached file, verify SHA-256 before the first serve. A full-file digest cannot be proven from an arbitrary partial byte range unless chunk hashes are separately defined.

5. Store the verified object in a bounded C: cache; serve HTTP Range requests from the local cached file.

6. Evict according to a configurable LRU/size policy, never deleting the persistent Drive archive.

**Drive I/O rule**

Google Drive is persistent storage, not a high-throughput random-access training disk. Colab jobs stage input archives or selected cases into `/content/work/`, verify checksums, execute locally, and copy completed output artifacts and manifests back to Drive.

#### Colab staging and checkpoint transfer

Use partitioned plain TAR archives for groups of already-compressed `.nii.gz` files when this simplifies transfer. Do not assume repackaging will materially compress them further. Record archive SHA-256, extract into a job-specific work directory, and sync completed checkpoint snapshots and logs at controlled intervals. Check the actual Colab disk capacity before extraction.

<!-- Source PDF page 5 -->

## C. PostgreSQL, Memurai Streams and durable jobs

PostgreSQL 16 is the sole authoritative database. Memurai carries temporary dispatch messages and coordination data. A Redis message is not proof that a job exists or has completed; job truth must always be read from PostgreSQL.

#### Local dispatch sequence

| Step | Component | Action |
| --- | --- | --- |
| 1 | FastAPI + PostgreSQL | Insert the job and its outbox event in one database transaction. |
| 2 | Outbox dispatcher | Claim undispatched outbox rows and publish a small message using `XADD`. |
| 3 | Memurai Stream | Hold dispatch messages in a consumer group. |
| 4 | Windows worker | Read with `XREADGROUP`; claim the eligible PostgreSQL job using a lease. |
| 5 | Worker | Execute the task, persist artifact metadata and update PostgreSQL state. |
| 6 | Worker | Call `XACK` only after the database commit succeeds. |
| 7 | Recovery services | Reconcile unpublished outbox rows, pending stream messages and expired PostgreSQL leases. |

#### Redis Streams compatibility test

The planned command set is `XADD`, `XGROUP CREATE`, `XREADGROUP`, `XACK`, `XPENDING` and `XAUTOCLAIM`. Basic `PING` is verified. Do not mark Streams compatibility as complete until the complete command sequence has been executed against Memurai 4.3.2 and results recorded.

#### Delivery semantics and recovery

- Assume at-least-once message delivery, not exactly-once execution.
- A worker can commit a result and crash before `XACK`; a replay must inspect PostgreSQL and avoid repeating completed side effects.

- Use a PostgreSQL lease owner, lease expiry, heartbeat, attempt number and terminal failure policy.
- If Memurai restarts or a message is lost, the PostgreSQL outbox/reconciliation process must republish eligible work.
- `XAUTOCLAIM` recovers abandoned pending messages where supported; the database lease remains the authority for ownership.

- A unique idempotency key prevents duplicate result registration and duplicate artifact lineage.

#### Queue library choice

Use `redis-py` with a small project-owned worker for the current Windows prototype. `arq` is not selected because its current project status is maintenance-only. RQ is also not selected; its default worker model relies on Unix process forking, although RQ offers a `SimpleWorker` alternative. The project does not need to depend on either framework.

**Memurai boundary**

Memurai Developer 4.3.2 is a local development/test dependency. Do not expose port 6379 to the public Internet. Bind to loopback where applicable and retain firewall restrictions.

<!-- Source PDF page 6 -->

## D. PostgreSQL schema, artifact lineage and governance

The database is designed for scientific provenance and integrity, not just application CRUD. Medical image and model binaries remain outside PostgreSQL; the database stores metadata, identifiers, geometry summaries, checksums and relationships.

#### Core entities

| Domain | Principal tables / fields |
| --- | --- |
| Dataset and cohort | `datasets`, `subjects`, `cases`, `imaging_series`; collection version, DOI, access tier, external IDs and timepoint. |
| Image inventory | `image_files` / `artifacts`; modality, geometry, affine, units, storage key, Drive file ID, SHA-256. |
| Calibration | `adc_calibrations`; raw ADC artifact, calibrated artifact, scale factor, source/version, physical units and QC. |
| Models and segmentation | `model_versions`, `segmentation_runs`, `segmentations`; framework versions, checkpoint hash, channel order, label dictionary and metrics. |
| ADC and BTV | `adc_analyses`, `habitat_results`, `btv_results`; domain, algorithm, parameters, volumes, masks and containment result. |
| Radiotherapy | `rt_studies`, `rt_plans`, `dose_results`; CT, structures, registration, beam settings, engine version, DVH and feasibility. |
| Jobs and provenance | `jobs`, `job_outbox`, `artifacts`, `artifact_lineage`, `experiments`, `evaluation_results`. |

#### Case-scoped and global artifacts

Case-scoped artifacts such as MRI, ADC, tumour masks, BTVs and dose grids carry a non-null `case_id`. Use `UNIQUE (case_id, id)` and composite foreign keys `(case_id, artifact_id)` on case-scoped derived records. For relationships involving multiple inputs, use a junction table with matching composite references. Global artifacts such as model checkpoints and shared configuration files remain separate and are not forced into a case-scoped foreign key.

#### Transactional outbox and job schema

At minimum, `jobs` should include job type, execution mode (`local_redis` or `colab_batch`), state, stage, progress when measurable, lease owner, lease expiry, heartbeat, attempt number, idempotency key, timestamps, structured error and manifest schema version. `job_outbox` is written in the same transaction as the new job. Add a uniqueness constraint to prevent duplicate outbox event creation for the same logical dispatch.

#### Dataset governance controls

Record `access_tier`, `license_id`, `usage_policy_url`, `policy_version`, `cloud_export_allowed`, `allowed_compute_locations`, `redistribution_allowed` and `approval_reference`. The API must evaluate these fields before producing a Colab export manifest. An `institutional_restricted` ORCI dataset is blocked from personal Google Drive/Colab export by server-side policy, not merely by a user-interface warning.

#### Manifest authentication

The manifest contains schema version, job ID, idempotency key, attempt number, parent artifact IDs, input/output hashes, configuration hash, dataset policy and compute telemetry. HMAC signatures cover a canonical serialization; the secret stays outside the manifest and Drive folders. Store a key identifier for rotation. Ed25519 signatures are an alternative for separated signing and verification roles.

<!-- Source PDF page 7 -->

## E. Colab compute and AI experiment execution

Google AI Pro provides access to premium Colab benefits, but a Colab runtime is not a dedicated always-on server. GPU type, VRAM, RAM, local storage and runtime duration are variable and must be measured for each session.

#### Session preflight

At the beginning of each relevant runtime, record the actual OS, CPU, memory, disk, GPU model and VRAM where present, Python, PyTorch, CUDA, MONAI and nnU-Net versions. Run `nvidia-smi` only in GPU sessions; use `df -h /content` and `free -h` to assess the actual storage/RAM budget. Never assume a fixed 100 GB scratch disk or a particular GPU model.

#### Execution boundary

- Local Windows worker handles lightweight jobs and application-side orchestration.

- Colab batch runner handles heavy GPU training/inference and CPU-based Octave/matRad jobs.
- Do not expose local PostgreSQL or Memurai to Colab and do not create a direct always-on FastAPI-to-Colab tunnel.
- The operator starts a standard notebook, stages a signed job manifest and inputs, runs the job, and returns a signed result manifest.
- Colab disconnects are expected failure modes; checkpoints and completed outputs must be synced before the session ends.

#### E01 and E02 model contract

| Experiment | Locked method | Controls |
| --- | --- | --- |
| E01 | Primary 3D nnU-Net V2 tumour segmentation | Patient-level split; exact pinned nnunetv2 version; channels T1, T1ce, T2, FLAIR where matched; ADC excluded from baseline. |
| E02 | MONAI SegResNet comparison | Same patients, input channels, preprocessing, split, evaluation and reporting as E01. |

Use MONAI Core 1.6.2 as the specified medical imaging framework. Test `monai.apps.nnunet.nnUNetV2Runner` against the exact pinned nnU-Net release. If integration friction occurs, invoke the nnU-Net V2 CLI directly while retaining MONAI for transforms, SegResNet, metrics and model packaging. The final test split remains untouched until the experimental configuration is frozen.

#### Training, resume and checkpoints

Discover the checkpoint format emitted by the pinned nnU-Net release rather than hardcoding `.pth` or `.safetensors`. Resume using the supported nnU-Net continuation option for that release. Synchronize complete checkpoint snapshots and logs to Drive at planned intervals. A 250-, 500- or default-epoch trainer must be selected from predeclared pilot criteria, not from held-out test metrics.

<!-- Source PDF page 8 -->

## F. Dataset strategy and imaging provenance

| Collection | Primary role | Controlling limitation |
| --- | --- | --- |
| UCSF-PDGM | E01-E03 primary source; adult GBM subset for supervised segmentation and ADC habitats. | 495 subjects are diffuse gliomas, not 495 automatic GBM cases. Select cases from diagnosis/pathology metadata. Collection distributes preprocessed NIfTI, not original DICOM. |
| CFB-GBM v4 | Conditional E04a matched MRI/ADC/CT/RT investigation. | Availability counts are marginal; compute exact patient/timepoint intersections, and verify each required RT object and structure. |
| Burdenko-GBM-Progression | Optional E04b DICOM-RT / OAR engineering stress-test. | Controlled access and governance checks required. No baseline ADC; use synthetic BTV only and keep results separate. |
| QIN-GBM | Optional repeatability / longitudinal robustness investigation. | Use only if acquisition, timepoint and ADC comparability are documented. |

#### UCSF-PDGM NIfTI-direct workflow

Use the supplied NIfTI files and collection metadata directly. Do not claim that raw DICOM conversion is performed for this collection. Preserve each exam's ADC scale factor and source metadata; apply the conversion once to create a separate calibrated ADC artifact in physical units (`mm^2/s`). Do not overwrite the raw ADC image or substitute intensity-normalized ML input for quantitative ADC. Record scale-factor source, source version and conversion code version.

#### Cohort selection

The 495-subject UCSF-PDGM collection is not a 495-patient glioblastoma cohort. Build an explicit adult GBM inclusion rule from documented diagnosis and pathology metadata. Do not equate WHO grade 4 alone with histological glioblastoma. Record exclusions, missing labels, timepoint exclusions and any uncertainty in the cohort flow diagram.

#### CFB-GBM patient-level availability matrix

Calculate the same-subject, same-timepoint intersection for T1Gd, FLAIR, ADC, CT, GTV, RTSTRUCT/OARs, RTDOSE and RTPLAN. Report separate counts for `dose_inspection_ready`, `rt_reopt_ready` and `clinical_plan_reconstruction_ready`. Do not use collection-level modality totals to claim that one patient contains every required object.

#### Geometry and calibration QC

- Track affine, orientation, voxel spacing, dimensions, frame of reference and registration transform.
- Use linear or appropriate continuous interpolation for MRI/ADC intensity images; nearest-neighbour for discrete labelmaps.
- Reject missing calibration, non-finite ADC, invalid geometry and incompatible channels; never zero-fill missing modalities.

- Keep calibrated physical ADC separate from any normalized copy supplied to an AI model.

<!-- Source PDF page 9 -->

## G. E03: ADC habitats and candidate BTV

Tumour segmentation defines the anatomical domain. ADC habitat analysis runs as a separate, transparent experiment inside a declared domain and uses only calibrated physical ADC values.

| Analysis domain | Definition / use | Caveat |
| --- | --- | --- |
| Whole Tumour (WT) | Full declared tumour mask. | May include oedema and necrotic regions that alter the ADC distribution. |
| Tumour Core (TC) | Dataset-defined core combination, commonly ET plus NCR/NET when supported. | Do not infer a necrosis-only mask where NCR/NET combines different semantics. |
| Enhancing Tumour (ET) | Enhancing compartment only. | May be small; evaluate voxel count and stability. |
| Necrosis-excluded core | Only where labels distinguish necrosis from non-enhancing tumour. | Do not label NET as necrosis or claim necrosis exclusion without separate semantics. |

#### Method A: percentile threshold

Primary threshold: select voxels satisfying `ADC(x) <= Q25` within the declared domain. Q10 and Q20 are sensitivity configurations. Record the sample population, finite voxel count, threshold value, units and any artifact/exclusion mask. The percentile is relative to the selected case/domain and is not a universal clinical ADC cutoff.

#### Method B: three-cluster K-means

Run K-means on eligible intratumoral ADC voxels with a fixed random seed and documented initialization. Sort the resulting clusters by ascending centroid mean ADC; do not assume numeric cluster label 0 is the low-ADC group. Record centroids, convergence details, voxel counts and fragmentation.

#### Candidate BTV rule and validation

A basic rule is `BTV = TumourMask intersection LowADCMask`. Store the pre-filter and post-filter masks and volumes. Any minimum-volume or connected-component filter must be parameterized and reported. Verify that 100 percent of BTV voxels lie inside the declared tumour domain and that all masks share valid physical geometry.

**Evidence language**

Q25-versus-K-means Dice/IoU measures inter-method spatial agreement. It does not establish histological accuracy, high-cellularity truth or radioresistance. Use the terms candidate low-ADC habitat and imaging-derived candidate BTV.

<!-- Source PDF page 10 -->

## H. E04: eligibility and three-entity dose design

| Eligibility flag | Minimum requirements | Allowed operation |
| --- | --- | --- |
| segmentation_ready | Matched MRI channels, verified geometry, reference label semantics. | E01/E02 segmentation. |
| adc_ready | Calibrated physical ADC, scale-factor provenance and aligned tumour domain. | E03 habitat and BTV analysis. |
| dose_inspection_ready | Clinical RTDOSE plus verified reference geometry/frame of reference and associated image context. | Retrospective dose inspection; not automatic replanning. |
| rt_reopt_ready | Planning CT, target and OAR structures, registered BTV, HU/electron-density handling, machine/beam model, prescription. | Fresh paired matRad Plan A and Plan B. Original RTPLAN is not mandatory for a new plan. |
| clinical_plan_reconstruction_r eady | Original RTPLAN and its associated beam, structure and reference objects. | Reconstruction/inspection of original planning configuration. |

#### E04a three-entity design

1.  Clinical RTDOSE: retrospective reference only. Verify frame of reference, grid geometry, dose scaling and registration. It may be used to estimate the dose received by the candidate BTV under the original clinical plan.

2. Plan A: new matRad conventional reference plan using the specified anatomical target and OAR objectives.

3. Plan B: new matRad ADC-guided SIB research plan, adding the candidate-BTV boost objective.

Plan A and Plan B must use the same CT, base target/OAR contours, matRad version, photon machine model, beam geometry, dose grid, main prescription, OAR limits and optimization budget. The BTV boost objective is the defined experimental difference. Clinical RTDOSE comes from the original clinical planning system and is a separate retrospective comparator, not Plan A.

#### E04b Burdenko stress test

If access is approved and dataset terms permit the selected storage/compute location, Burdenko may test DICOM-RT structure and OAR handling with a clearly labeled synthetic BTV. It has no baseline ADC for deriving an ADC-guided target. Keep E04b outputs and conclusions separate from E04a.

#### Hard radiotherapy gate

**No dose from MRI/ADC alone**

A standard CT-based photon calculation requires a valid planning CT and appropriate density/material representation, structures in a compatible coordinate frame, a beam/machine model, and a defined prescription and optimization scenario. A colourful overlay is not a dose calculation.

<!-- Source PDF page 11 -->

## I. matRad v3.2.3 / GNU Octave adapter

The primary initial planning engine is matRad v3.2.3 executed under GNU Octave in a Colab CPU runtime. MATLAB is not a Phase 1 prerequisite; it is a fallback only if the Octave/IPOPT path or representative patient-scale feasibility fails.

#### Phase 1 installation check

Inspect the actual Colab Linux distribution and GNU Octave version before installing packages. matRad v3.2.3 provides a precompiled Linux Octave 8.4 IPOPT interface, but compatibility must be proven in the actual runtime. Do not assume the Colab OS or apt repository provides the expected version.

#### Repository checkout

git clone --depth 1 --branch v3.2.3 https://github.com/e0404/matRad.git

The first optimizer test should follow the official photon example (TG119) through dose-influence calculation and fluence optimization. A `which("ipopt")` check alone is not a sufficient compatibility test because matRad manages version-specific MEX loading.

#### Python-to-MAT package adapter

Python may prepare validated `ct` and `cst` structures in a `.mat` package to avoid relying on a fragile cross-platform DICOM-RT import path. This is not automatically correct merely because `scipy.io.savemat` succeeds. Validate nested structures, field names, coordinate conventions, voxel indexing, structure indices, dose objectives and physical geometry against native matRad examples before any clinical dataset is processed.

#### Representative brain CT feasibility
- The initial 3 mm isotropic dose grid is a research configuration for resource testing, not a universal clinical standard.
- Run a representative cropped brain planning-CT test after TG119 and inspect memory, dimensions and dose-influence matrix sizes.
- Any CT crop must preserve relevant beam paths, anatomy, targets, OARs and calculation margins; do not simply remove all voxels outside the visible head.

- Test whether the Octave build's indexing limits and available Colab RAM permit the representative case.

- Where feasible, perform a finer-grid sensitivity analysis and report resolution effects.

#### Job isolation and outputs

Each matRad run uses an isolated job directory and records input manifest hashes, engine version, Octave version, grid resolution, beam configuration, optimization settings, logs, exit code and output artifact checksums. A failed or incomplete optimizer run must not be registered as a completed plan.

<!-- Source PDF page 12 -->

## J. Updated ten-phase execution roadmap

| Phase | Primary work | Exit gate |
| --- | --- | --- |
| 1 | Disk/runtime checks; Memurai Streams; PostgreSQL 16; Colab GPU and Octave/matRad verification; cohort protocol; ADRs; diagrams 01, 02, 11. | All environment uncertainties resolved or explicitly deferred; TG119 and Memurai checks recorded; ADRs and first diagrams reviewed. |
| 2 | PostgreSQL schema, outbox, Redis Streams worker, `ailats_core`, manifest bridge. | Local worker lifecycle and authenticated Colab manifest roundtrip pass. |
| 3 | 10-case UCSF-PDGM NIfTI pilot, adult GBM filter, ADC calibration, CFB-GBM modality matrix and empirical sizing. | Geometry/calibration QC passes; patient-level readiness matrix exported. |
| 4 | React workstation, Drive artifact retrieval and Cornerstone3D MPR viewer. | Asymmetric phantom has correct left/right orientation and physical-coordinate linking. |
| 5 | E01 nnU-Net V2 and E02 SegResNet using identical patient-level split and protocol. | Reproducible inference, geometry preservation and held-out metrics. |
| 6 | E03 ADC Q25/K-means habitats, BTV validation, Plotly and VTK.js views. | Calibrated, reproducible habitats and 100 percent BTV containment. |
| 7 | MRI-to-CT fusion, `.mat` adapter, representative brain CT feasibility, E04 Plan A/B and separate E04b. | Validated paired physical dose grids and independent geometry review. |
| 8 | DVH, OAR constraint tables, LQ/Poisson TCP sensitivity and comparisons. | DVH checks pass; infeasible OAR cases cannot be labelled feasible. |
| 9 | Unit, integration, data-contract, adversarial and golden-case testing; frozen experiments and CLAIM 2024. | Results frozen with patient-level statistics and failure audit. |
| 10 | PDF/JSON reports, final diagrams, live demo and ORCI Stage 2 protocol. | Reproducible reports and defense-ready public-data prototype. |

#### Diagram register

| Diagram | Filename | Build phase |
| --- | --- | --- |
| 01 | 01_research_conceptual_framework.drawio | 1 |
| 02 | 02_system_architecture.drawio | 1 |
| 03 | 03_imaging_preprocessing_workflow.drawio | 3 |
| 04 | 04_ai_tumour_segmentation_workflow.drawio | 5 |
| 05 | 05_adc_habitat_identification.drawio | 6 |
| 06 | 06_candidate_btv_generation_validation.drawio | 6 |
| 07 | 07_radiotherapy_simulation_workflow.drawio | 7 |
| 08 | 08_dvh_radiobiological_evaluation.drawio | 8 |
| 09 | 09_database_erd_postgresql.drawio | 2 |
| 10 | 10_background_job_sequence.drawio | 2 |
| 11 | 11_experimental_design_validation.drawio | 1 |
| 12 | 12_frontend_navigation_map.drawio | 4 |

<!-- Source PDF page 13 -->

## K. Phase 1 remaining verification checklist

The architecture is frozen; the environment is not yet fully verified. Do not mark Phase 1 complete until each pending item has evidence.

| Order | Check | Current state / pass criterion |
| --- | --- | --- |
| 1 | C: and F: disk audit | Pending. Choose C: placement for PGDATA, Python environments, pnpm store and bounded cache only if free space is adequate. F: has approximately 4.8 GB free. |
| 2 | Memurai basic connectivity | Passed: Windows service running; `PING` returned `PONG`. |
| 3 | Memurai Streams compatibility | Pending: test XADD, XGROUP CREATE, XREADGROUP, XACK, XPENDING and XAUTOCLAIM; record outputs and any unsupported behavior. |
| 4 | Native PostgreSQL 16 | Pending: install with PGDATA on suitable local C: storage; create development role/database; verify `psql` connection and backup. |
| 5 | Colab CPU / Octave / matRad | Pending: record Linux and Octave versions; run TG119 photon example through IPOPT optimization. |
| 6 | Representative planning feasibility | After TG119: test a representative brain CT, 3 mm grid baseline, memory/indexing and beam-path-preserving crop. |
| 7 | Colab GPU / AI stack | Pending: inspect allocated GPU/VRAM and runtime disk/RAM; verify PyTorch CUDA, MONAI 1.6.2 and exact nnU-Net version. |
| 8 | Dataset protocol | Pending: adult GBM inclusion criteria; CFB-GBM patient-level modality matrix specification; Burdenko terms review. |
| 9 | ADRs and diagrams | Pending: write ADR-001 to ADR-005 and draft Diagrams 01, 02 and 11. |

#### Phase 1 operating rules

- Do not install Octave locally; use Colab CPU for matRad verification.

- Do not install Docker, Podman, WSL2, Hyper-V or local VMs.
- Do not download the full UCSF-PDGM collection before completing the 10-case pilot and storage measurement.
- Do not begin full model training until cohort inclusion, patient-level split, input channels and trainer budget are frozen.
- Do not begin patient-specific E04 replanning until the CT, structures, registration, beam and prescription contract passes.

**Phase 1 completion definition**

Phase 1 is complete only when hardware/storage, PostgreSQL, Memurai Streams, Colab AI, Octave/matRad, cohort protocol, ADRs and Diagrams 01/02/11 have been verified or explicitly recorded as unresolved with a safe deferral.

<!-- Source PDF page 14 -->

## L. Supersession map and technical references

The following original Rev 2.0 handbook areas remain useful for scientific background and detailed implementation rationale, but the Rev 2.1.1 rules in this update take precedence where deployment details differ.

| Original material | Rev 2.1.1 controlling update |
| --- | --- |
| Chapter 20: jobs, workers and storage | Use PostgreSQL outbox + Memurai Redis Streams; PostgreSQL is durable truth; local Windows worker and separate Colab batch runner. |
| Chapter 23: MATLAB-based matRad integration | Use GNU Octave + matRad v3.2.3 in Colab CPU first; MATLAB is fallback only; test TG119 and representative brain CT. |
| Chapters 11-12: datasets and imaging | UCSF-PDGM NIfTI-direct adapter; adult GBM subset selected from verified metadata; per-exam ADC calibration source preserved. |
| Chapter 9 / platform architecture references | No local image-data root; Google Drive archive + Colab staging + authenticated FastAPI retrieval + bounded C: cache. |
| Any local deployment examples | No Docker/Podman/WSL2/Hyper-V/VMs; native Windows PostgreSQL and Memurai for development. |
| Any dose-planning workflow treating clinical RTDOSE as Plan A | Clinical RTDOSE is a separate retrospective reference; Plan A and Plan B are new matched matRad runs. |

#### Technical references for the revision update

[1] The Cancer Imaging Archive. UCSF-PDGM collection and ADC scaling updates. https://www.cancerimagingarchive.net/collection/ucsf-pdgm/

[2] The Cancer Imaging Archive. CFB-GBM collection, version 4. https://www.cancerimagingarchive.net/collection/cfb-gbm/

[3] The Cancer Imaging Archive. Burdenko Glioblastoma Progression. https://www.cancerimagingarchive.net/collection/burdenko-gbm-progression/

[4] matRad documentation: running with GNU Octave and version-specific MEX compatibility. https://matrad.readthedocs.io/en/latest/

[5] matRad GitHub releases, v3.2.3. https://github.com/e0404/matRad/releases

[6] MONAI 1.6.2 documentation and `nnUNetV2Runner`. https://monai.readthedocs.io/en/1.6.2/apps.html

[7] nnU-Net V2 documentation, dataset format and training commands. https://github.com/MIC-DKFZ/nnUNet/tree/master/documentation

[8] Redis Streams documentation. https://redis.io/docs/latest/develop/data-types/streams/

[9] Memurai documentation and Developer Edition terms. https://docs.memurai.com/ and https://www.memurai.com/

[10] Google Colab FAQ and resource guidance. https://research.google.com/colaboratory/faq.html

[11] Google Drive API downloads. https://developers.google.com/drive/api/guides/manage-downloads

[12] FastAPI background tasks and process architecture. https://fastapi.tiangolo.com/tutorial/background-tasks/

End of Rev 2.1.1 authoritative update. The detailed Rev 2.0 technical handbook follows as preserved source material; use this update as the controlling implementation baseline.


---

# Part II - Original Rev 2 handbook material retained

The following chapters preserve the detailed research and implementation background from the original handbook. The Rev 2.1.1 authoritative update at the beginning of this document controls wherever earlier technical recommendations conflict.

<!-- Source PDF page 15 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.1**

## Document purpose, scope and status

How to use this 150-page research and implementation handbook

#### Purpose

This handbook consolidates the two supplied source texts into one coherent scientific and technical plan for AI-LATS: an AI-assisted, diffusion-MRI-guided brain-tumour subregion identification and radiotherapy dose-optimisation research prototype. It preserves the original research problem, aim, two objectives and expected outputs, while adopting the newer web-platform architecture as the controlling implementation specification.

#### What this document is and is not

It is a research design and prototype-development guide. It is not a clinical protocol, a prescription guide, a commissioned treatment-planning system, a regulatory submission, or evidence that low ADC always means high tumour cellularity. Any numerical dose scenario in the handbook is illustrative unless explicitly sourced as a published study result.

#### Evidence labels used throughout

“Published evidence” identifies findings reported by cited research. “Prototype decision” identifies a proposed engineering choice for this project. “Illustrative example” identifies invented values used to explain a method. “Clinical review required” identifies work that requires qualified medical physicist, radiation oncologist or radiologist oversight.

#### Version baseline

The current technology baseline is React + Vite + TypeScript, FastAPI, MONAI Core 1.6.2, nnU-Net V2, ADC analysis using Python scientific libraries, Cornerstone3D, VTK.js and Plotly.js. Radiotherapy calculations are delegated to a research planning engine such as matRad, with SlicerRT/3D Slicer used for DICOM-RT visualisation and analysis where appropriate.

**Scope rule**

Build and evaluate a research prototype using public data first. ORCI data are a future validation possibility, not a prerequisite for the initial software prototype.

<!-- Source PDF page 16 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.2**

## Executive summary

The scientific question, the computational method and the intended research contribution

#### Research in one paragraph

The project investigates whether diffusion-weighted MRI and ADC maps can help locate intratumoral regions with relatively restricted water diffusion, whether an AI-assisted workflow can delineate those regions reproducibly, and whether the resulting candidate biological target volume can be used in simulated radiotherapy planning to examine selective dose escalation. The intended output is an integrated research prototype, not a patient-treatment recommendation.

#### The scientific chain

A brain tumour is heterogeneous. DWI measures diffusion-sensitive MRI signal, and ADC maps estimate apparent water diffusivity. Lower ADC can be associated with higher cellular density in some glioma settings, but the relationship is not unique or universal. AI segments the anatomical tumour; a transparent ADC-habitat method then identifies candidate low-ADC subregions. The radiotherapy module tests whether a simulated boost can improve coverage of this candidate target while maintaining selected normal-tissue constraints.

#### The software chain

A React + Vite interface presents the research workflow. FastAPI receives case and analysis requests. Python workers run MONAI/nnU-Net inference, ADC habitat processing, dosimetric calculations and report generation. Cornerstone3D displays orthogonal MRI views and overlays; VTK.js supports specialised 3D volumes and surfaces; Plotly.js displays DVHs and quantitative comparisons. Long-running jobs are asynchronous.

#### Expected outputs

The project aims to produce (1) tumour and candidate low-ADC segmentation, (2) segmentation and repeatability measurements, (3) reference and dose-painted plan comparisons, (4) tumour and normal-tissue dose analyses, and (5) model-estimated TCP under declared assumptions. The strength of the conclusion is limited by the data, model assumptions and validation level.

**Central claim**

The defensible prototype claim is technical and dosimetric feasibility on the tested public cases, not histological proof of cellularity or clinical benefit.

<!-- Source PDF page 17 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.3**

## Research identity: problem, aim and objectives

The original research statement, translated into a testable prototype plan

#### Research problem

Conventional radiotherapy planning for brain tumours is primarily based on anatomical target definition. It does not routinely prescribe a separate dose boost to internal tumour regions solely because they have low ADC. The project asks whether low-ADC subregions can be identified computationally and then used to guide simulated dose optimisation without exceeding specified normal brain and organ-at-risk constraints.

#### Aim

To investigate the feasibility of AI-assisted identification and simulated dose optimisation of low-ADC tumour subregions in brain tumours.

#### Objective 1

Develop and evaluate an AI-assisted method for segmenting whole tumours and identifying low-ADC intratumoral subregions from suitable publicly available multiparametric MRI datasets. Use expert anatomical labels for whole-tumour training and clearly distinguished algorithmic or expert-reviewed labels for low-ADC habitat evaluation.

#### Objective 2

Evaluate the dosimetric and radiobiological feasibility of ADC-guided simulated dose escalation by comparing a reference plan with a modified plan that targets the candidate BTV. Assess DVH metrics, normal-tissue exposure and model-estimated TCP under explicit model assumptions.

#### Research design

The first prototype is a retrospective computational/in-silico study using public imaging and planning data. The interface, processing pipeline and experiments are developed independently of ORCI patient records. Institutional application and local validation are later stages, not implied by a public-data prototype.

**Two-objective discipline**

Objective 1 produces the spatial target. Objective 2 evaluates the treatment-planning implications of that same target.

<!-- Source PDF page 18 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.4**

## System boundary and evidence hierarchy

What the prototype is allowed to conclude

#### Inside the prototype boundary

The platform can import public MRI volumes, check image geometry, run a trained segmentation model, generate ADC habitats, create a candidate BTV, import compatible radiotherapy structures/dose data, run permitted research-planning calculations, and present reproducible comparisons.

#### Outside the prototype boundary

It does not diagnose a patient, determine clinical eligibility, prescribe radiotherapy, approve a dose boost, independently contour organs at risk, certify a treatment plan, or replace a commissioned clinical treatment-planning system. The UI must label every output as research/simulation.

#### Evidence hierarchy

The strongest biological evidence would be spatially matched histopathology. Expert-reviewed imaging labels validate agreement with expert contours, not cellularity itself. A public dataset’s existing tumour segmentation validates anatomical segmentation only. ADC threshold or K-means agreement validates algorithmic reproducibility, not histological truth.

#### Three levels of prototype evidence

Level 1: software correctness, such as preserving image geometry and producing consistent files. Level 2: segmentation/dosimetric validation against appropriate reference data and physical planning calculations. Level 3: biological or clinical validity, which requires histology, prospective testing or clinical outcomes and is outside the initial prototype.

#### Reporting language

Use “candidate low-ADC region”, “ADC-defined habitat”, “imaging-derived BTV” and “model-estimated TCP”. Avoid unqualified statements such as “AI detected radioresistant cells” or “the model improves survival”.

**Scientific caution**

ADC is a surrogate imaging biomarker. It is not a direct cell counter and is not a standalone measurement of radioresistance.

<!-- Source PDF page 19 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.5**

## System at a glance

One research case, several linked computational stages

#### Input

A case can contain T1, contrast-enhanced T1, T2, FLAIR, DWI/ADC and, for radiotherapy, planning CT, target/OAR structures, prescription metadata, plan and dose. Public collections have different modality combinations; a modality inventory is required before selecting a case.

#### Processing

The imaging pipeline standardises and aligns volumes while preserving physical geometry. A MONAI model segments tumour compartments. ADC processing works in physical units and inside an accepted tumour mask. A BTV is derived from the selected habitat rule and stored as a spatially referenced labelmap.

#### Planning and evaluation

A separate planning adapter transforms the candidate BTV into an optimisation structure. A research treatment-planning engine calculates a reference and modified dose distribution from CT, material/electron-density information, beam model, structures and optimisation objectives. DVHs and radiobiological estimates are computed from the resulting dose grids.

#### User experience

The React application guides the researcher through case selection, MRI inspection, segmentation review, ADC habitat inspection, radiotherapy scenario configuration and results comparison. A case-level audit record stores input hashes, model version, configuration, job status, outputs and reviewer actions.

#### Core rule

The front end orchestrates and visualises; it does not perform MONAI inference or radiotherapy dose calculation in the browser.

**Architecture**

React + Vite + TypeScript → FastAPI → Python workers → MONAI / ADC / radiotherapy engines → registered outputs for Cornerstone3D, VTK.js and Plotly.js.

<!-- Source PDF page 20 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.6**

## Contents: scientific foundations and AI

Chapters 1–14

#### Part I — Clinical and imaging foundations

Chapter 1. Research rationale, problem and scope (pp. 9-13) Chapter 2. Brain tumour heterogeneity and cellularity (pp. 14-18) Chapter 3. MRI foundations and anatomical sequences (pp. 19-23) Chapter 4. Diffusion-weighted imaging physics and ADC (pp. 24-28) Chapter 5. ADC, cellularity and biological inference (pp. 29-33) Chapter 6. Radiotherapy foundations and target volumes (pp. 34-38) Chapter 7. Dose painting and simultaneous integrated boost (pp. 39-43) Chapter 8. Radiobiology: LQ, TCP and NTCP (pp. 44-48)

#### Part II — Research evidence and data

Chapter 9. Research design and in-silico prototype (pp. 49-53) Chapter 10. Literature evidence and research gap (pp. 54-58) Chapter 11. Public datasets and case selection (pp. 59-63) Chapter 12. Image engineering, DICOM/NIfTI and registration (pp. 64-68) Chapter 13. Ground truth, annotation and quality control (pp. 69-73) Chapter 14. AI architecture and model selection (pp. 74-78)

#### Reading guidance

Readers interested in the scientific question should start with Chapters 1–8. Readers implementing the model should focus on Chapters 11–18. Readers implementing the web application should focus on Chapters 18–22. The radiotherapy and evaluation design is developed across Chapters 14–17 and 23–25.

<!-- Source PDF page 21 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**FRONT MATTER**

**TOPIC 0.7**

## Contents: platform implementation and appendices

Chapters 15–27, appendices and references

#### Part III — AI and image analysis

Chapter 15. MONAI Core 1.6.2 and nnU-Net V2 (pp. 79-83) Chapter 16. Training, optimisation and reproducibility (pp. 84-88) Chapter 17. ADC habitats and BTV generation (pp. 89-93) Chapter 18. Segmentation validation and performance metrics (pp. 94-98)

#### Part IV — Web platform and scientific visualisation

Chapter 19. AI-LATS application architecture (pp. 99-103) Chapter 20. FastAPI, asynchronous jobs and storage (pp. 104-108) Chapter 21. React, Vite and TypeScript interface (pp. 109-113) Chapter 22. Cornerstone3D, VTK.js and visual analytics (pp. 114-118)

#### Part V — Radiotherapy, evaluation and implementation

Chapter 23. Radiotherapy engine integration: matRad and SlicerRT (pp. 119-123) Chapter 24. DVH, TCP and NTCP calculations (pp. 124-128) Chapter 25. Experimental design and statistical analysis (pp. 129-133) Chapter 26. Implementation roadmap, testing and deliverables (pp. 134-138) Chapter 27. Ethics, limitations and future translation (pp. 139-143)

#### Appendices

Appendices A-D (pp. 144-147): data dictionary, API contracts, experiment records, acceptance tests and glossary

#### References

A consolidated bibliography of the supplied research foundation, published studies, public datasets and official technical documentation is provided on pages 148-150.

<!-- Source PDF page 22 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 01 | RESEARCH RATIONALE, PROBLEM AND SCOPE**

**TOPIC 1.1**

## 1.1 The clinical problem: intratumoral heterogeneity

Why a single anatomical contour may hide biologically different regions

#### Scientific context

A brain tumour is not necessarily biologically uniform. Different portions of one lesion may differ in viable tumour-cell density, extracellular space, vascularity, oxygenation, necrosis, oedema and molecular state. An anatomical contour describes where an abnormality is seen; it does not fully describe the biological variation inside that volume. This heterogeneity motivates research into imaging biomarkers that can map internal tumour variation.

#### Radiotherapy implication

Radiotherapy planning balances target coverage with protection of healthy tissue. Conventional target volumes are clinically defined from anatomy, imaging and patterns of microscopic spread. The project asks whether a diffusion-derived internal region can be added as a candidate biological target for a simulated boost. It does not assume that all high-cellularity regions are radioresistant or that all low-ADC voxels need more dose.

#### Prototype formulation

The prototype turns the question into a sequence of measurable tasks: identify the tumour, measure its ADC distribution, define a candidate subregion, import that region into a planning workflow and quantify the consequences. The output is an auditable computational experiment rather than a clinical recommendation.

**Keep anatomical target definition distinct from the biological subregion.**

Treat increased cellularity as a hypothesis supported by imaging evidence, not a direct observation.

<!-- Source PDF page 23 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 01 | RESEARCH RATIONALE, PROBLEM AND SCOPE**

**TOPIC 1.2**

## 1.2 Formal problem statement and research question

Translate the initial proposal into observable questions

#### Problem statement

Conventional radiotherapy plans are built around anatomical and clinical target definitions. Intratumoral diffusion heterogeneity may contain additional information. Low-ADC regions can be associated with greater tumour cellularity in some glioma settings, but they are not routinely converted into spatially explicit boost targets in many planning workflows. The research problem is to assess whether an AI-assisted method can identify such candidate regions and whether a simulated boost can be evaluated while respecting selected normal-tissue limits.

#### Primary research question

Can an integrated AI and image-analysis workflow segment a brain tumour and identify candidate low-ADC subregions, and can these regions be used to define a reproducible target for in-silico dose-optimisation comparisons?

#### Secondary questions

How well does the tumour segmentation agree with expert reference labels? How stable is the low-ADC habitat under plausible preprocessing and threshold changes? Does the candidate BTV receive a different dose in the modified plan? What happens to normal-brain and organ-at-risk dose metrics? How sensitive is estimated TCP to uncertain radiobiological parameters?

**Make each question traceable to a dataset, an algorithm and an evaluation metric.**

Separate segmentation performance from treatment-planning feasibility.

<!-- Source PDF page 24 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 01 | RESEARCH RATIONALE, PROBLEM AND SCOPE**

**TOPIC 1.3**

## 1.3 Aim, objectives and expected results

Maintain alignment between the original proposal and the implementation

#### Aim

Investigate the feasibility of AI-assisted identification and simulated dose optimisation of low-ADC tumour subregions in brain tumours. This remains the controlling aim for the prototype.

#### Objective 1

Develop and evaluate an AI-assisted method for identifying and segmenting whole tumours and candidate low-ADC intratumoral subregions using publicly available multiparametric MRI. Whole-tumour labels can be obtained from public annotations; low-ADC habitats are derived from quantitative ADC data and evaluated against a clearly defined reference procedure.

#### Objective 2

Compare a reference radiotherapy plan with a simulated ADC-guided dose-escalation plan using dose-volume histogram metrics and radiobiological parameters. Plan comparisons require compatible planning CT, structures, beam geometry and dose-calculation capabilities.

#### Expected outputs

The expected prototype outputs are tumour segmentation, candidate low-ADC segmentation, segmentation performance, reference versus boost plan visualisation, tumour and normal-tissue dose comparison, and model-estimated TCP. The prototype does not establish improved survival.

#### Summary table

| Objective | Primary artefact | Evaluation |
| --- | --- | --- |
| 1 | 3D tumour mask + low-ADC BTV | Dice/IoU/HD95, volume, repeatability |
| 2 | Reference and boost plans | DVH, OAR constraints, exploratory TCP |

<!-- Source PDF page 25 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 01 | RESEARCH RATIONALE, PROBLEM AND SCOPE**

**TOPIC 1.4**

## 1.4 Scope: what belongs in the first prototype

Define a buildable system boundary

#### Included

Public glioma MRI cases, image preprocessing, tumour segmentation, ADC map handling, relative thresholding or habitat clustering, 3D BTV generation, research-grade radiotherapy planning tests, DVH analysis, exploratory TCP calculation and a browser-based interface.

#### Excluded

Clinical diagnosis, treatment prescription, automatic clinical contour approval, autonomous beam delivery, clinical deployment, proof of survival benefit, proof of histological cellularity, and unrestricted use of patient data. Any future use of ORCI datasets requires institutional approvals and data governance.

#### Prototype maturity

A proof-of-concept may demonstrate that modules exchange spatially correct objects and calculate reproducible outputs. A validated research tool additionally requires independent test data and suitable reference standards. A clinical system would require much broader commissioning, quality assurance, regulatory and clinical governance.

#### Scope control

Do not add unrelated features such as tumour grading, IDH prediction or recurrence prediction unless explicitly justified by a revised research objective. These features consume development time without directly answering the two objectives.

**Start with glioblastoma or a clearly defined glioma cohort rather than mixing all brain tumour types.**

Use the same case identifier and geometry across each integrated experiment.

<!-- Source PDF page 26 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 01 | RESEARCH RATIONALE, PROBLEM AND SCOPE**

**TOPIC 1.5**

## 1.5 Operational definitions and success criteria

Give every key term a measurable meaning

#### Operational definitions

“Whole tumour” means the specific reference label used by the dataset, such as whole tumour or gross tumour volume; these are not interchangeable in every collection. “Low-ADC habitat” means a region selected by a prespecified rule from calibrated ADC values within an accepted tumour mask. “BTV” means the resulting candidate biological target mask used for planning experiments.

#### Segmentation success

Report case-level and cohort-level Dice, IoU, sensitivity, specificity, HD95 and volume difference. Show per-class scores where labels contain enhancing tumour, necrotic/non-enhancing core and oedema. Avoid presenting only a global mean because small structures can be hidden by a large class.

#### Dosimetric success

Report BTV D98/D95/Dmean/D2 and selected target metrics, normal-brain dose and relevant OAR metrics. A plan is feasible only relative to the constraints, beam model, dose engine, optimisation settings and case anatomy used in the experiment.

#### Radiobiological success

Report the exact TCP equation, parameter sources, fractionation assumptions and sensitivity analysis. A higher calculated TCP is a model prediction and must not be called observed tumour control.

#### Summary table

| Term | Operational meaning |
| --- | --- |
| Low-ADC | Within-tumour voxels selected by calibrated ADC rule |
| BTV | Spatial mask for a candidate biological boost target |
| Feasible plan | Dose objectives achieved under declared planning constraints |
| TCP | Model-derived probability under declared assumptions |

<!-- Source PDF page 27 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 02 | BRAIN TUMOUR HETEROGENEITY AND CELLULARITY**

**TOPIC 2.1**

## 2.1 Tumour heterogeneity at tissue scale

Why different tumour regions can behave differently

#### Heterogeneous composition

A glioma may contain viable cellular tumour, infiltrative tissue, necrotic areas, microvascular proliferation, haemorrhage, cystic change and surrounding oedema. These components can coexist in a single lesion. Their appearance depends on tumour subtype, grade, treatment history and imaging sequence.

#### Spatial variation

Heterogeneity is spatial: one region may be densely packed with cells while another has more extracellular space or necrosis. It is also temporal: treatment and disease progression can change the composition between examinations. Thus, a biomarker measured on one scan is a snapshot, not a permanent property.

#### Relevance to the project

The project focuses on intratumoral diffusion variation as a possible way to map heterogeneity. The aim is not to reconstruct all tumour biology from MRI. It is to identify one candidate spatial feature that may be useful for exploratory planning.

**Separate viable tumour from necrotic and oedematous compartments where possible.**

Record whether images were acquired before treatment or after treatment.

<!-- Source PDF page 28 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 02 | BRAIN TUMOUR HETEROGENEITY AND CELLULARITY**

**TOPIC 2.2**

## 2.2 Tumour cellularity and its measurement

Define the biology behind the imaging hypothesis

#### Definition

Tumour cellularity describes the amount or density of tumour cells in a specified tissue volume. It can be expressed qualitatively by pathology or quantitatively as cell counts, cell fraction or related histological measures. The unit and method matter: a pathology-derived cell count is not identical to MRI signal intensity.

#### Why cellularity matters

Higher cellular density can reduce extracellular space and influence water mobility. It may also correlate with some aggressive histological features. But cellularity alone does not fully determine tumour grade, prognosis or radiosensitivity. Oxygen status, DNA repair, genetic alterations, proliferation, microenvironment and dose fractionation also affect response.

#### Ground truth

Histopathology from spatially localised biopsies is the strongest direct evidence for local cell density. A public MRI dataset with radiological tumour masks generally does not contain spatial histological cellularity labels. Therefore, a prototype based on ADC segmentation can only claim identification of imaging-defined low-ADC habitats.

**Do not describe ADC as a direct cell counter.**

Do not equate high cellularity with proven radioresistance.

<!-- Source PDF page 29 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 02 | BRAIN TUMOUR HETEROGENEITY AND CELLULARITY**

**TOPIC 2.3**

## 2.3 Necrosis, oedema and viable tumour

Avoid biologically misleading segmentation

#### Necrosis

Necrosis consists of non-viable tissue and can have diffusion and signal characteristics different from viable tumour. A low-ADC candidate target should not automatically include necrotic tissue merely because it lies inside the outer lesion boundary.

#### Oedema and infiltration

Peritumoral FLAIR hyperintensity can reflect oedema, infiltrating tumour or a mixture. These tissues may be included in some radiological segmentation labels, but their biological role is different from the enhancing or solid tumour core.

#### Implication for masks

Dataset labels must be understood before using them as a whole-tumour mask. For a glioblastoma experiment, distinguish whole tumour, tumour core and enhancing tumour if the label convention supports these classes. The ADC habitat analysis should operate on a declared mask, not an ambiguous combination of labels.

#### Practical check

Visualise the segmentation over T1ce, T2/FLAIR and ADC. Inspect whether candidate low-ADC clusters are inside plausible tumour tissue and whether they overlap obvious non-viable or artefactual regions.

**Record the exact label-to-region mapping from each dataset.**

Avoid assuming BraTS and clinical GTV contours mean the same thing.

<!-- Source PDF page 30 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 02 | BRAIN TUMOUR HETEROGENEITY AND CELLULARITY**

**TOPIC 2.4**

## 2.4 Glioblastoma as the initial prototype population

Why a narrower cohort helps

#### Cohort rationale

Much of the directly relevant ADC-guided dose-painting literature concerns glioblastoma. Using a narrower tumour population reduces biological and planning variation compared with mixing glioblastoma, low-grade glioma, meningioma and metastases.

#### Limits of the choice

Glioblastoma itself is heterogeneous. Molecular subtype, IDH status, resection status, treatment state and recurrence can influence MRI patterns and radiotherapy context. A public dataset may include cases that are not perfectly matched to the intended experiment.

#### Prototype decision

Use a clearly labelled adult glioma or glioblastoma subset, and record the inclusion rules. If the chosen dataset cannot support a homogeneous cohort, describe the broader cohort honestly and stratify analyses rather than overstate comparability.

#### Generalisation

A model trained on one dataset is not automatically generalisable to ORCI or to other scanner protocols. Local external validation would be needed before applying the model to a Tanzanian clinical dataset.

**Lock the initial tumour type before training.**

Report cohort composition and treatment status.

<!-- Source PDF page 31 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 02 | BRAIN TUMOUR HETEROGENEITY AND CELLULARITY**

**TOPIC 2.5**

## 2.5 Translating pathology into imaging hypotheses

Separate measurable imaging features from biological claims

#### Imaging hypothesis

Dense cellular packing can restrict water mobility, so some viable high-cellularity tumour regions may show lower ADC. This is an association supported by biopsy-correlated studies, not a deterministic rule. The strength of the relationship varies by tumour setting and acquisition.

#### Alternative causes

Restricted diffusion may also occur with ischaemia, hypercellular non-neoplastic tissue, haemorrhage or other processes. Conversely, high cellularity may not always produce extremely low ADC. Necrosis, extracellular matrix, fluid and partial-volume effects can alter values.

#### Prototype framing

The software should label the region as “low-ADC candidate habitat”. An interpretation panel can state that the region may be associated with increased cellularity, while warning that this is not histologically confirmed.

#### Validation path

If image-guided pathology data become available, use spatially matched biopsy coordinates to evaluate the association. Account for tissue deformation and registration uncertainty. Do not claim cellularity validation from ordinary tumour segmentation metrics.

**Use ADC as an imaging biomarker, not a direct biological measurement.**

Keep the interpretation visible in exported reports.

<!-- Source PDF page 32 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 03 | MRI FOUNDATIONS AND ANATOMICAL SEQUENCES**

**TOPIC 3.1**

## 3.1 MRI as a spatial measurement system

Signal, contrast and geometry

#### MRI signal

MRI produces image contrast from tissue-dependent signal behaviour under applied magnetic-field gradients and radiofrequency pulses. T1, T2, proton-density and diffusion-sensitive sequences emphasise different tissue properties. A sequence is not a direct photograph of anatomy; it is a measurement shaped by acquisition settings.

#### Spatial data

An MRI volume consists of voxels defined by dimensions, spacing, orientation and a physical origin. These properties determine where a voxel lies in patient coordinates. They must be preserved when loading, resampling, rotating or exporting a segmentation.

#### Project implication

A visually plausible overlay may still be spatially wrong if orientation or origin is lost. Geometry validation is a core requirement before any BTV is transferred to CT or dose grids.

**Treat each image as an array plus spatial metadata.**

Keep voxel values separate from display window/level settings.

<!-- Source PDF page 33 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 03 | MRI FOUNDATIONS AND ANATOMICAL SEQUENCES**

**TOPIC 3.2**

## 3.2 T1-weighted and post-contrast T1

Anatomical and enhancement information

#### T1-weighted imaging

T1-weighted MRI provides anatomical contrast and helps identify tissue boundaries and structural relationships. It can be useful for brain anatomy and for understanding lesion location, but unenhanced T1 alone is not a complete tumour map.

#### Contrast-enhanced T1

Post-gadolinium T1 images can reveal regions with blood-brain barrier disruption and contrast enhancement. Enhancing tumour is an important radiological component in many glioblastoma datasets. Enhancement is not identical to all viable tumour: infiltrative non-enhancing disease can extend beyond it.

#### Model input

T1 and T1ce are commonly included in multiparametric glioma segmentation. The model must be trained using the same channel definitions and consistent channel ordering. Missing-sequence handling must be explicit; do not silently fill absent sequences with arbitrary zero images.

#### Quality review

Check whether the post-contrast sequence is actually post-contrast, whether registration to other modalities is adequate, and whether motion or artefact obscures the lesion.

**T1ce and T1 are different channels.**

Enhancement is not a complete boundary of infiltrative disease.

<!-- Source PDF page 34 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 03 | MRI FOUNDATIONS AND ANATOMICAL SEQUENCES**

**TOPIC 3.3**

## 3.3 T2 and FLAIR

Oedema, infiltrative signal and non-enhancing abnormality

#### T2-weighted imaging

T2-weighted images show tissue with longer T2 relaxation as relatively bright. Tumour-associated abnormalities, fluid and oedema can therefore be conspicuous, but the appearance is not specific to tumour cells.

#### FLAIR

Fluid-attenuated inversion recovery suppresses much of the free-fluid signal and helps display peritumoral hyperintensity. In glioma, FLAIR abnormalities may include oedema and infiltrating tumour, so they require careful interpretation.

#### Segmentation implication

Many public glioma datasets include a peritumoral oedema or whole-tumour compartment based partly on T2/FLAIR. A segmentation model learns the dataset’s label convention. It does not learn a universal histological boundary unless that is what the labels represent.

#### Display implication

In the React viewer, allow sequence switching and linked slice positions so the researcher can inspect the same physical location across T1ce, T2, FLAIR and ADC.

**Do not treat FLAIR hyperintensity as a pure tumour-cell mask.**

Use linked crosshair positions across all registered sequences.

<!-- Source PDF page 35 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 03 | MRI FOUNDATIONS AND ANATOMICAL SEQUENCES**

**TOPIC 3.4**

## 3.4 DWI and ADC are not interchangeable

Distinguish raw diffusion-weighted signal from quantitative maps

#### DWI

Diffusion-weighted imaging applies gradients that make the signal sensitive to microscopic water displacement. Signal intensity depends on diffusion sensitivity and sequence parameters. A high-b-value DWI image is not itself an ADC map.

#### ADC

The apparent diffusion coefficient is estimated from diffusion-weighted measurements at specified b-values. It provides a quantitative diffusivity estimate and is conventionally represented in mm²/s. ADC values need calibration or scale conversion when stored as integer pixels or dataset-specific scaled values.

#### Input strategy

For habitat analysis, use a calibrated ADC volume rather than raw DWI signal if ADC is available. If ADC must be calculated from DWI, retain b-values, acquisition metadata and the fitting method. The project must document how the map was generated.

#### Data check

Inspect ADC histograms and units before applying thresholds. A scale factor error can change the numerical values by orders of magnitude while the displayed map still looks plausible.

**DWI signal is not a substitute for calibrated ADC.**

Record b-values and ADC scaling metadata where available.

<!-- Source PDF page 36 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 03 | MRI FOUNDATIONS AND ANATOMICAL SEQUENCES**

**TOPIC 3.5**

## 3.5 Multiparametric MRI and registration

Bring the image channels into one coordinate system

#### Multiparametric rationale

Combining T1, T1ce, T2, FLAIR and ADC can provide complementary information. Anatomical channels help define the lesion; diffusion provides a quantitative map of water mobility. Additional sequences can be included only if available consistently and justified.

#### Registration

The sequences may be acquired with different voxel sizes, orientations and patient positioning. Registration maps one image into another coordinate system. Rigid registration may be sufficient for images from the same session, while more complex distortions may require additional correction.

#### Resampling

Resampling places images on a shared voxel grid. Interpolation changes voxel values and can affect quantitative ADC measurements. Use suitable interpolation for each data type: continuous intensity maps versus discrete segmentation labels.

#### Acceptance

Before AI inference, verify dimensions, orientation, affine matrices, physical overlap and visual alignment. Preserve the original volumes and save transforms so preprocessing is reproducible.

**Use linear or higher-order interpolation for intensity volumes as justified.**

Use nearest-neighbour interpolation for labelmaps.

<!-- Source PDF page 37 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 04 | DIFFUSION-WEIGHTED IMAGING PHYSICS AND ADC**

**TOPIC 4.1**

## 4.1 Brownian motion in biological tissue

The physical basis of diffusion MRI

#### Random molecular motion

Water molecules undergo random thermal motion. In unrestricted water, diffusion can be described using statistical models. In tissue, membranes, organelles, extracellular matrix and microstructure modify the effective displacement of water molecules.

#### Restricted and hindered diffusion

Cellularly dense tissue can reduce the space available for water movement and can increase membrane encounters. This may lower the measured ADC. Hindered diffusion and restricted diffusion are not identical physical phenomena, but both influence the apparent diffusion measurement.

#### Clinical meaning

DWI provides sensitivity to microstructural differences that may not be obvious from anatomical images. Its interpretation must account for perfusion effects at low b-values, susceptibility artefact, EPI distortion and tissue composition.

**Think of ADC as an effective tissue measurement, not a direct molecular microscope.**

Acquisition settings influence the value.

<!-- Source PDF page 38 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 04 | DIFFUSION-WEIGHTED IMAGING PHYSICS AND ADC**

**TOPIC 4.2**

## 4.2 The b-value and diffusion sensitivity

How DWI acquisition influences signal

#### b-value

The b-value summarises the strength and timing of diffusion sensitisation. Larger b-values increase diffusion weighting, generally reducing signal from freely diffusing water more strongly. The signal also falls due to T2 effects, noise and other acquisition factors.

#### ADC fitting

In a simplified mono-exponential model, signal decay across b-values is used to estimate ADC. The fitted value depends on the chosen b-values and assumptions. A multi-point fit can behave differently from a two-point calculation.

#### Data documentation

When raw DWI is used, store the b-values, gradient directions if relevant, acquisition protocol and conversion method. If a dataset supplies ADC maps, examine its documentation and scale factors before analysis.

#### Quality concerns

High b-value images can have lower signal-to-noise ratio. Motion between diffusion directions can create inconsistent estimates. EPI distortion can cause misregistration relative to anatomical MRI.

**Do not compare ADC numbers across datasets without checking scale and acquisition.**

Check signal-to-noise and artefacts.

<!-- Source PDF page 39 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 04 | DIFFUSION-WEIGHTED IMAGING PHYSICS AND ADC**

**TOPIC 4.3**

## 4.3 The apparent diffusion coefficient

Definition, units and interpretation

#### Definition

ADC is the apparent diffusion coefficient estimated from diffusion-weighted MRI signal attenuation. The usual physical unit is mm²/s. The term “apparent” signals that tissue water motion is complex and the value depends on the model and imaging acquisition.

#### Relationship to cellularity

Lower ADC is often associated with denser cellular packing in some tumours because water mobility is reduced. However, ADC is influenced by extracellular space, necrosis, haemorrhage, ischaemia, microstructure, acquisition and partial-volume effects.

#### Project use

Within a calibrated tumour mask, compute a voxel-level ADC distribution. The project can identify a relatively low-ADC habitat, such as the lower quartile or one cluster of a prespecified clustering algorithm. This should be labelled as candidate restricted-diffusion tissue.

#### Unit discipline

Store ADC in physical units. If a dataset stores integer-scaled values, apply the documented conversion factor once, record it, and avoid applying a second normalisation to the quantitative analysis copy.

#### Summary table

| Quantity | Meaning | Use |
| --- | --- | --- |
| ADC | Apparent water diffusivity | Habitat analysis |
| b-value | Diffusion weighting strength | Acquisition documentation |
| mm²/s | ADC physical unit | Cross-case calibration |

<!-- Source PDF page 40 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 04 | DIFFUSION-WEIGHTED IMAGING PHYSICS AND ADC**

**TOPIC 4.4**

## 4.4 ADC calculation and calibration

Preserve the meaning of numerical values

#### Scaling

Some datasets store ADC maps with scale factors that convert pixel values to mm²/s. TCIA’s UCSF-PDGM collection added per-exam scale factors in November 2026 and noted substantial variation due to scanner/acquisition differences [R14]. This is a critical project-specific data issue.

#### Calibration pipeline

Read the source documentation, identify whether data are physical floats or scaled integers, apply the conversion once, and verify the resulting histogram is plausible. Store both original and calibrated images and record units in the case manifest.

#### Normalisation distinction

Neural networks often benefit from intensity normalisation. Do not overwrite the calibrated ADC volume with a z-scored or min-max-normalised version. Keep a separate network-input representation and a separate quantitative ADC representation.

#### Quality tests

Check finite values, zero/negative values, extreme outliers, spatial consistency and histogram changes after conversion. Flag cases with missing or implausible ADC rather than producing a misleading BTV.

**Never compute ADC quartiles from an uncalibrated volume.**

Preserve an immutable copy of source pixel values and conversion metadata.

<!-- Source PDF page 41 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 04 | DIFFUSION-WEIGHTED IMAGING PHYSICS AND ADC**

**TOPIC 4.5**

## 4.5 Sources of diffusion measurement error

Understand why apparent restriction can mislead

#### Biological confounders

Low ADC can occur in conditions other than densely cellular viable tumour, including acute ischaemia and some haemorrhagic or inflammatory processes. Necrotic and cystic compartments may have higher ADC, but complex mixtures and partial volume can produce atypical values.

#### Technical confounders

Susceptibility distortion, motion, low signal-to-noise ratio, eddy currents, gradient nonlinearity, scanner vendor and protocol differences can influence ADC. Registration errors can cause ADC values to be sampled from the wrong anatomical tissue.

#### Algorithmic response

The prototype should include quality flags, exclude non-finite values and use tumour-mask constraints. A radiology review or a rule-based exclusion mask may be needed for necrosis, haemorrhage or obvious artefact where relevant labels are available.

#### Interpretation

A low-ADC habitat is a candidate biomarker region. It must not be described as a confirmed high-cellularity compartment or as a region proven to be radioresistant.

**Flag uncertain or corrupted ADC maps.**

Document limitations per dataset and per case.

<!-- Source PDF page 42 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 05 | ADC, CELLULARITY AND BIOLOGICAL INFERENCE**

**TOPIC 5.1**

## 5.1 What ADC can and cannot tell us

Interpret correlation without turning it into causation

#### Association

Biopsy-correlated studies have reported inverse relationships between ADC and glioblastoma cellularity. Chang et al. used 91 radiographically localised biopsies from 36 patients and reported an ADC-cellularity correlation of approximately -0.63 [R4]. That supports ADC as an informative imaging feature in that cohort.

#### Not one-to-one

A correlation does not mean every low-ADC voxel has more tumour cells than every high-ADC voxel. There is overlap, confounding and measurement uncertainty. The relationship can vary with histology, treatment state and acquisition.

#### Prototype terminology

Use “low-ADC region”, “restricted-diffusion habitat” or “candidate higher-cellularity region”. If the AI only reproduces ADC threshold masks, call it ADC-habitat segmentation rather than histological cellularity prediction.

#### Research implication

A strong report states both the biological motivation and the limits of the surrogate. This makes the result more credible than presenting an overconfident label.

**Use the Chang study as biological rationale, not as universal calibration.**

Distinguish association from causation.

<!-- Source PDF page 43 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 05 | ADC, CELLULARITY AND BIOLOGICAL INFERENCE**

**TOPIC 5.2**

## 5.2 Multiparametric evidence

Why one MRI channel may not be enough

#### Complementary signals

T1ce, FLAIR and ADC measure different tissue properties. Chang et al. reported that a combined multiparametric model correlated more strongly with cellularity than individual imaging features in their biopsy cohort [R4]. This motivates multiparametric context for tumour segmentation.

#### Avoid overclaiming

A multiparametric model’s better correlation in one cohort does not guarantee improved prediction for a new dataset. Differences in scanners, acquisition, tumour population, segmentation masks and pathology sampling affect transportability.

#### Practical model design

Use multiparametric MRI as channels for the whole-tumour model if they are consistently available. Keep ADC calibration and habitat extraction as an explicit quantitative pathway so that the physical value remains interpretable.

#### Ablation experiment

Compare a baseline model using T1/T1ce/T2/FLAIR with a carefully controlled variant that includes ADC. This tests whether ADC improves tumour segmentation under the selected labels. It does not test cellularity validity by itself.

**Use ablation only when case cohorts and labels are matched.**

Record which channels were actually available per case.

<!-- Source PDF page 44 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 05 | ADC, CELLULARITY AND BIOLOGICAL INFERENCE**

**TOPIC 5.3**

## 5.3 Radio-pathomic maps and histological validation

What stronger biological validation requires

#### Radio-pathomics

Radio-pathomic approaches combine MRI features and machine learning to estimate tissue characteristics such as cellularity. Their value depends on reliable correspondence between image voxels and histological samples.

#### Nocera et al.

Nocera et al. (2025) independently evaluated MR-derived tumour-cell-density maps using image-guided biopsies [R5]. Their findings show that performance depends on the subgroup and that MRI-derived maps do not universally outperform ADC. This is an important caution against assuming AI automatically adds biological truth.

#### Spatial matching challenge

Biopsy samples represent small tissue volumes. Between imaging and sampling, brain shift, resection, deformation and coordinate uncertainty can affect registration. A validation study must report how samples are localised and matched to MRI.

#### Prototype implication

Without histological labels, focus on image segmentation and planning feasibility. Create an extension point in the data model for future pathology labels, but do not fabricate them from MRI masks.

**Use a separate “histological validation” status field.**

Do not claim pathology validation where none exists.

<!-- Source PDF page 45 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 05 | ADC, CELLULARITY AND BIOLOGICAL INFERENCE**

**TOPIC 5.4**

## 5.4 Treatment-naive versus recurrent tumours

Why treatment history changes interpretation

#### Treatment effects

Radiation, surgery, chemotherapy and tumour progression can change perfusion, cellularity, necrosis, oedema and diffusion. A model trained on treatment-naive images may not perform similarly on recurrent or post-treatment disease.

#### Validation evidence

Nocera et al. reported differences in the relationship between MRI-derived cellularity estimates and histology across clinical subgroups, including weaker findings in recurrent tumours [R5]. This supports stratifying cases by treatment context where metadata allow.

#### Cohort policy

For the first model, prioritise a single consistent time point and treatment-naive cohort where possible. Retain a separate recurrent cohort for exploratory robustness assessment rather than mixing it indiscriminately into training.

#### Reporting

State acquisition time relative to surgery and treatment. If it is unknown, record it as unknown; do not infer treatment-naive status from imaging appearance.

**Stratify or exclude cases with unclear treatment history.**

Avoid unqualified cross-cohort cellularity claims.

<!-- Source PDF page 46 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 05 | ADC, CELLULARITY AND BIOLOGICAL INFERENCE**

**TOPIC 5.5**

## 5.5 Hypothesis, assumptions and falsifiable tests

Make the biology testable

#### Primary hypothesis

Within the selected tumour mask, low-ADC habitats can be identified reproducibly and mapped into a candidate BTV. The BTV can then be used to define a simulated boost scenario for dosimetric evaluation.

#### Secondary biological hypothesis

The candidate low-ADC habitat may be associated with increased tumour cellularity in glioma. This remains a literature-supported hypothesis unless spatial pathology is available in the study data.

#### Falsifiable tests

The low-ADC region may be too small, unstable, contaminated by artefact or located near critical structures. The modified plan may fail to meet constraints or may not improve target coverage meaningfully. These outcomes are valid research findings.

#### Sensitivity

Repeat the habitat definition using more than one relative threshold or clustering configuration. Quantify how BTV volume and location change. Report parameter sensitivity rather than selecting the setting that produces the most attractive image.

**Predefine hypotheses and primary metrics before comparing models.**

Include negative and infeasible cases in the report.

<!-- Source PDF page 47 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 06 | RADIOTHERAPY FOUNDATIONS AND TARGET VOLUMES**

**TOPIC 6.1**

## 6.1 External-beam radiotherapy basics

Where dose comes from and what is being optimised

#### Treatment modality

External-beam radiotherapy delivers ionising radiation from a treatment machine such as a medical linear accelerator. Photon beams deposit energy in tissue and create spatial dose distributions determined by beam geometry, energy, patient anatomy and modulation.

#### Dose

Absorbed dose is energy imparted per unit mass, measured in gray (Gy), where 1 Gy equals 1 joule per kilogram. A plan distributes dose over a course of fractions. Total dose and fractionation both matter for biological effect.

#### Planning objective

A treatment plan aims to provide appropriate coverage of prescribed target volumes while limiting dose to organs at risk. Optimisation is a constrained, multi-objective problem; improving one target metric can worsen another.

#### Project boundary

AI-LATS evaluates simulated planning scenarios. It does not recommend a clinical dose or replace a treatment-planning system’s commissioning and quality assurance.

**Distinguish physical dose, fractionation and biological effect.**

Do not assume a dose map is deliverable solely because it looks smooth.

<!-- Source PDF page 48 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 06 | RADIOTHERAPY FOUNDATIONS AND TARGET VOLUMES**

**TOPIC 6.2**

## 6.2 GTV, CTV, PTV and organs at risk

Understand the structures used in plan evaluation

#### GTV

Gross Tumour Volume is the demonstrable tumour extent based on examination and imaging. In a retrospective dataset, a supplied GTV mask may follow a study-specific contouring rule and should be interpreted from its metadata.

#### CTV

Clinical Target Volume includes the GTV plus tissue considered at risk of microscopic disease, according to the clinical protocol. It is not simply a geometric expansion in all cases.

#### PTV

Planning Target Volume is a geometrical concept used to account for positioning and delivery uncertainties. The margin depends on the treatment technique, immobilisation and institutional practice.

#### OAR

Organs at risk are normal structures whose radiation exposure must be controlled. In brain radiotherapy these can include brainstem, optic nerves, optic chiasm, eyes and other critical structures, depending on tumour location.

#### Project use

Store each structure with a clear name, source, coordinate frame and contouring provenance. Do not assume every public RTSTRUCT has identical labels or conventions.

#### Summary table

| Structure | Purpose | Prototype handling |
| --- | --- | --- |
| GTV | Visible tumour | Import or review reference contour |
| CTV | Clinical microscopic-risk target | Retain protocol provenance |
| PTV | Geometric uncertainty margin | Use supplied margin/record method |
| OAR | Normal-tissue protection | Preserve and apply constraints |

<!-- Source PDF page 49 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 06 | RADIOTHERAPY FOUNDATIONS AND TARGET VOLUMES**

**TOPIC 6.3**

## 6.3 Planning CT and MRI fusion

Why MRI alone is not enough for photon dose calculation

#### Planning CT

Photon dose calculation requires anatomical geometry and information related to tissue density/electron density. Planning CT is commonly calibrated to support this conversion. ADC MRI provides diffusion information, not the electron-density map required for conventional photon planning.

#### MRI contribution

MRI provides superior soft-tissue contrast for tumour delineation. It is commonly registered to the planning CT so structures defined on MRI can be interpreted in the coordinate space used for dose calculation.

#### Fusion quality

Registration errors can displace the BTV relative to CT, OAR structures and the dose grid. The workflow should retain the transform and allow visual review in multiple planes.

#### Prototype rule

A patient-specific simulated boost requires a compatible CT, target/OAR structures, beam parameters and dose engine. If only MRI and ADC exist, the interface can demonstrate BTV segmentation but must not label a synthetic heatmap as a calculated treatment dose.

**Never calculate a clinically meaningful photon dose from ADC alone.**

Store CT-to-MRI registration provenance.

<!-- Source PDF page 50 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 06 | RADIOTHERAPY FOUNDATIONS AND TARGET VOLUMES**

**TOPIC 6.4**

## 6.4 Treatment-planning systems and inverse planning

How an optimiser converts objectives into beam settings

#### Forward calculation

A dose engine estimates dose in the patient for a given beam configuration and fluence. It uses a machine/beam model and the patient’s geometry and material representation.

#### Inverse planning

Inverse planning adjusts fluence or other delivery parameters to better satisfy dose objectives and constraints for targets and OARs. The resulting plan is a compromise among competing objectives.

#### Objective function

A mathematical objective may penalise target underdose, target overdose or OAR exposure. Weights and constraints determine trade-offs. A low-ADC boost structure can be added as a separate target with its own objective, but must not override safety constraints.

#### Plan quality

Evaluate dose coverage, conformity, homogeneity, gradients, OAR doses and deliverability. A planning algorithm’s objective value alone does not establish clinical acceptability.

**Record objective weights, constraints and optimiser version.**

Keep reference and modified plans otherwise comparable.

<!-- Source PDF page 51 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 06 | RADIOTHERAPY FOUNDATIONS AND TARGET VOLUMES**

**TOPIC 6.5**

## 6.5 Baseline plan as experimental control

Create a fair comparison

#### Paired comparison

For each planning case, compare a reference plan and a modified plan using the same CT, structures, beam model, prescription context and dose engine where possible. This paired design reduces variation due to anatomy and planning setup.

#### Reference definition

The baseline should represent the available conventional plan or a reproducible reference plan built from an explicit standard target objective. State whether the plan is imported or reconstructed.

#### Modified definition

The modified scenario adds a candidate BTV boost objective. Other planning settings should be held constant where feasible so that the impact of target-directed escalation can be isolated.

#### Fairness

Do not compare a carefully optimised boosted plan against a deliberately weak baseline. Use the same optimisation effort and document any necessary differences.

#### Interpretation

A better BTV D95 may coexist with increased normal brain exposure, worse conformity or constraints being exceeded. The result must be interpreted as a multi-objective trade-off.

**Use matched paired plans.**

Prespecify what counts as an acceptable plan within the research scenario.

<!-- Source PDF page 52 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 07 | DOSE PAINTING AND SIMULTANEOUS INTEGRATED BOOST**

**TOPIC 7.1**

## 7.1 Biological dose painting concepts

Use spatial biology to modify a dose distribution

#### Dose painting

Dose painting intentionally varies the prescribed dose across a tumour using biological or functional imaging information. It differs from a uniform prescription to a conventional target, although real plans already exhibit spatial dose variation from beam geometry and optimisation.

#### Dose painting by contours

A biological target volume is delineated and assigned a distinct prescription or optimisation objective. This is easier to manage than a fully voxel-by-voxel prescription and is the approach most consistent with the proposed first prototype.

#### Dose painting by numbers

A voxel-level map assigns dose values according to a quantitative imaging biomarker. This approach can be technically demanding because it requires robust mapping, prescription conversion and delivery verification.

#### Prototype choice

Begin with a BTV contour and a simulated integrated boost. Treat dose-painting-by-numbers as an advanced extension after the basic pipeline is validated.

**Distinguish dose painting by contours from dose painting by numbers.**

Use a clearly versioned BTV definition.

<!-- Source PDF page 53 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 07 | DOSE PAINTING AND SIMULTANEOUS INTEGRATED BOOST**

**TOPIC 7.2**

## 7.2 Simultaneous integrated boost

Different target prescriptions within one treatment course

#### Concept

A simultaneous integrated boost delivers a higher dose per fraction to a selected subvolume while delivering a lower prescribed dose to a broader target during the same treatment course. It differs from a sequential boost delivered after the initial course.

#### Illustrative arithmetic

If a hypothetical reference prescription is 60 Gy in 30 fractions, the nominal average is 2 Gy per fraction. A hypothetical BTV boost may use a higher dose per fraction or a different dose objective, but any example must be labelled illustrative and evaluated by a qualified planner.

#### Not a recommendation

This handbook does not prescribe a dose such as 66 Gy. A prototype slider can allow research scenarios, but the interface must identify them as experimental values and not display them as a safe clinical range.

#### Planning constraints

The BTV may be near critical structures, may overlap other targets or may be smaller than the dose grid resolution. The optimisation must account for dose gradients, margins and geometry.

**Store total dose and number of fractions together.**

Do not interpret a requested prescription as proof of achievable coverage.

<!-- Source PDF page 54 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 07 | DOSE PAINTING AND SIMULTANEOUS INTEGRATED BOOST**

**TOPIC 7.3**

## 7.3 Isotoxic escalation and normal tissue protection

The boost must be constrained by anatomy and dose limits

#### Isotoxic principle

Isotoxic escalation seeks to increase tumour dose while maintaining specified normal-tissue tolerance constraints. The concept emphasises that the maximum allowable dose is often determined by nearby organs at risk.

#### Anatomical feasibility

A tumour in the frontal lobe may permit a different boost geometry from one abutting the optic apparatus or brainstem. The same low-ADC volume can be more or less boostable depending on location.

#### Prototype evaluation

The optimiser should report which OAR constraints are satisfied or violated. Do not hide infeasible scenarios; label them as infeasible and show the constraint causing failure.

#### Constraint sources

Use dose constraints specified by the study protocol or qualified clinical reviewers. Do not invent universal OAR limits for all fractionation schedules and anatomical contexts.

**Report maximum and mean OAR doses as appropriate.**

Include a constraint status table beside the DVH.

<!-- Source PDF page 55 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 07 | DOSE PAINTING AND SIMULTANEOUS INTEGRATED BOOST**

**TOPIC 7.4**

## 7.4 Evidence for ADC-guided dose painting

What previous work has already demonstrated

#### Orlandi et al. (2016)

A small feasibility study examined voxel-based dose painting guided by ADC in five recurrent glioblastoma cases. Three of the five cases met the study’s critical-organ constraints. The work supports technical exploration but also demonstrates that anatomical location can make escalation infeasible [R1].

#### Pang et al. (2023)

An in-silico study of ten glioblastoma patients used ADC-derived cellularity estimates and voxel-level TCP modelling to define biological targets and simulate a simultaneous integrated boost. The reported mean TCP increase of 8.44% was model-derived, not a measured clinical outcome [R2].

#### GLIORAD (2026)

A technical pipeline in recurrent glioblastoma investigated ADC-guided dose painting by numbers and reported plan deliverability and quality-assurance results. It provides a contemporary technical precedent, not proof of survival benefit [R3].

#### Research gap

The original concept of ADC-guided dose painting is not new. The project’s contribution should be an integrated, reproducible AI-assisted workflow and a transparent comparison of segmentation methods and planning consequences.

**Cite prior ADC-guided dose painting studies accurately.**

Do not claim the broad concept is unprecedented.

<!-- Source PDF page 56 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 07 | DOSE PAINTING AND SIMULTANEOUS INTEGRATED BOOST**

**TOPIC 7.5**

## 7.5 Dose-gradient spill, discretisation and robustness

Why the delivered dose differs from the ideal target mask

#### Dose gradients

Radiation dose changes continuously across space. A boost to a small BTV will produce dose outside its contour due to beam geometry and optimisation limits. This is not necessarily an error, but it must be measured.

#### Discretisation

A fine-grained voxel prescription may need to be grouped into a manageable number of dose levels or converted into contours. Discretisation can alter the original map and should be evaluated for coverage and conformity.

#### Geometric robustness

Registration uncertainty, motion, setup variation and dose-grid resolution can affect whether the intended BTV receives the planned boost. The prototype should retain spatial margins and support scenario analysis where the planning engine permits.

#### Interpretation

A target that is mathematically selected may be too small, fragmented or adjacent to an OAR. The system should show connected-component statistics and warn when the target is not suitable for the chosen planning approach.

**Display planned boost volume and dose spill separately.**

Do not assume exact voxelwise dose delivery.

<!-- Source PDF page 57 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 08 | RADIOBIOLOGY: LQ, TCP AND NTCP**

**TOPIC 8.1**

## 8.1 Radiation effect and cell survival

Why physical dose is not the full biological story

#### Biological response

Ionising radiation causes direct and indirect damage to cellular structures, including DNA. The probability of cell survival depends on dose, dose per fraction, radiosensitivity, oxygenation, cell-cycle state, repair capacity and microenvironment.

#### Dose metrics

Physical dose in Gy describes absorbed energy per unit mass. Biological effect depends on dose distribution and fractionation. Two regimens with the same total physical dose can have different biological effects if their fraction sizes differ.

#### Project role

The prototype can calculate physical dose metrics and, separately, use a radiobiological model to estimate cell survival or tumour control under declared assumptions. These outputs should never be combined into one unexplained “effectiveness score”.

**Keep physical dose outputs separate from biological-effect outputs.**

Report fraction size and total fractions.

<!-- Source PDF page 58 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 08 | RADIOBIOLOGY: LQ, TCP AND NTCP**

**TOPIC 8.2**

## 8.2 Linear-quadratic model

A simplified model for fractionated radiation response

#### Model form

The linear-quadratic (LQ) model represents log cell kill using alpha and beta terms. For one fraction of dose d, the surviving fraction is commonly expressed as SF = exp[-(alpha d + beta d²)]. The alpha/beta ratio characterises the relative importance of the linear and quadratic components.

#### Fractionated course

For n equal fractions of dose d, under assumptions of complete repair between fractions and constant radiosensitivity, the total exponent becomes -n(alpha d + beta d²). More detailed models may account for repopulation, incomplete repair or changing radiosensitivity.

#### Assumptions

The LQ model is a simplification. Its parameters are tissue- or tumour-dependent and uncertain. Extrapolation to unusual fraction sizes should be treated cautiously.

#### Implementation

Store alpha, beta or alpha/beta, fraction count, dose per fraction and model variant in the experiment record. Do not hardcode one universal set of parameters for every patient or tumour.

#### Summary table

| Symbol | Meaning |
| --- | --- |
| alpha | Linear radiosensitivity parameter |
| beta | Quadratic radiosensitivity parameter |
| d | Dose per fraction |
| n | Number of fractions |
| SF | Modelled surviving fraction |

<!-- Source PDF page 59 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 08 | RADIOBIOLOGY: LQ, TCP AND NTCP**

**TOPIC 8.3**

## 8.3 Tumour control probability

From cell survival to a probability estimate

#### TCP concept

Tumour Control Probability estimates the probability that treatment sterilises the clonogenic tumour-cell population under a specified model. It depends on the dose distribution, number of clonogens, radiosensitivity and model assumptions.

#### Poisson-style model

A common conceptual approach assumes clonogenic cell survival follows a Poisson process. If the expected number of surviving clonogens is N, a simplified TCP is exp(-N). A voxel or tumour-level implementation must define how N is estimated and how dose is integrated spatially.

#### Heterogeneity

If different voxels have different doses or biological parameters, a spatially resolved model may compute local expected surviving clonogens and aggregate them. Correlations between regions, migration, repopulation and uncertainty complicate interpretation.

#### Project use

The prototype may compare baseline and boosted TCP estimates using one explicitly selected published framework, such as the approach described by Pang et al. It should show parameter provenance and uncertainty, not simply output a percentage.

**A predicted TCP is not an observed clinical control rate.**

State the model, parameter set and assumptions beside the result.

<!-- Source PDF page 60 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 08 | RADIOBIOLOGY: LQ, TCP AND NTCP**

**TOPIC 8.4**

## 8.4 Normal tissue complication probability

Quantify the other side of the trade-off

#### NTCP concept

Normal Tissue Complication Probability estimates the risk of a defined complication in normal tissue as a function of dose-volume exposure and biological parameters. Different organs and endpoints require different models.

#### Dose-volume models

Some NTCP models use dose-volume histogram summaries, such as mean dose or equivalent uniform dose, while others use spatial or endpoint-specific information. Model choice must match the organ and toxicity endpoint.

#### Prototype scope

NTCP can be included only if an appropriate model and parameter source are available for the organ, endpoint and fractionation. Otherwise report OAR dose constraints and label NTCP as a future extension.

#### Safety display

Present OAR constraint status clearly. A plan that increases TCP but violates a selected OAR constraint must not be described as a successful optimisation.

**Do not invent NTCP parameter values.**

A constraint pass is not identical to zero complication risk.

<!-- Source PDF page 61 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 08 | RADIOBIOLOGY: LQ, TCP AND NTCP**

**TOPIC 8.5**

## 8.5 Sensitivity and uncertainty in TCP

Make model uncertainty visible

#### Parameter uncertainty

Alpha, beta, clonogen number, cellularity scaling and spatial correlation may be uncertain. A single TCP value can give false precision if these parameters are poorly known.

#### Scenario analysis

Evaluate low, central and high plausible parameter sets drawn from literature or a clearly stated assumption range. The prototype can show a TCP interval or sensitivity curve rather than one headline value.

#### Comparative analysis

For each plan, calculate TCP under the same parameter assumptions. Report the paired difference between boost and reference plans. This isolates the effect of the dose distribution under the selected model.

#### Communication

Use wording such as “model-estimated TCP under the specified LQ/Poisson assumptions”. Avoid “probability of cure” unless a clinically validated model justifies that phrase in the exact context.

**Use paired assumptions for reference and boost plans.**

Report uncertainty bands or sensitivity tables when feasible.

<!-- Source PDF page 62 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 09 | RESEARCH DESIGN AND IN-SILICO PROTOTYPE**

**TOPIC 9.1**

## 9.1 Study design

Define the type of investigation

#### Design

The initial project is a retrospective computational/in-silico prototype study using publicly available brain MRI and, where available, radiotherapy planning datasets. It includes a technical development component and a paired dosimetric comparison component.

#### Unit of analysis

The patient case is the primary independent unit. Slices or voxels from the same patient are correlated and must not be treated as independent subjects for data splitting or statistical inference.

#### Work packages

Objective 1 covers imaging preparation, tumour segmentation, ADC habitat generation and segmentation evaluation. Objective 2 covers BTV-to-plan integration, reference/boost planning, DVH evaluation and exploratory radiobiology.

#### Research outputs

The project should maintain a reproducible record for each case: source dataset, modality availability, preprocessing, model version, segmentation, BTV rule, planning parameters and result metrics.

**Separate development data from held-out evaluation data.**

Keep one integrated case manifest across all modules.

<!-- Source PDF page 63 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 09 | RESEARCH DESIGN AND IN-SILICO PROTOTYPE**

**TOPIC 9.2**

## 9.2 Public-data prototype versus ORCI validation

The prototype does not need ORCI data at this stage

#### Prototype stage

Public data can support software construction and initial experiments. This allows the team to demonstrate the workflow without waiting for local hospital data. Data usage terms and citations still apply.

#### ORCI stage

A later local validation study may test whether the system handles local scanners, acquisition protocols, tumour populations and planning workflows. It would require institutional permission, ethics approval and a data-protection plan.

#### What public data cannot establish

A public-data prototype cannot establish performance in ORCI patients, compatibility with ORCI TPS protocols, local clinical utility or local safety. Those require dedicated validation.

#### Reporting

State which results came from which public collection. Do not imply that TCIA data were acquired at ORCI or that the current prototype has been tested on ORCI cases.

**Use external datasets transparently.**

Describe local clinical application as future work.

<!-- Source PDF page 64 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 09 | RESEARCH DESIGN AND IN-SILICO PROTOTYPE**

**TOPIC 9.3**

## 9.3 Inclusion and exclusion criteria

Select cases consistently

#### Potential inclusion criteria

Adult glioma or glioblastoma cases with a defined time point, suitable anatomical MRI, ADC map where ADC habitat analysis is intended, and usable tumour reference annotation. Radiotherapy cases additionally require planning CT and compatible structures/dose or sufficient inputs for a research planning engine.

#### Potential exclusions

Severe motion or susceptibility artefact, corrupted or missing required modalities, unresolvable image geometry, incomplete ADC scaling metadata, ambiguous tumour labels or unavailable treatment context may justify exclusion from a particular analysis.

#### Do not exclude silently

Keep an exclusion log with the reason. Missing ADC may exclude a case from the BTV analysis but not necessarily from whole-tumour segmentation benchmarking.

#### Cohort strata

Record treatment-naive versus recurrent, pre- versus post-treatment, grade/molecular subtype where available, and scanner/protocol information. Do not infer missing variables.

**Define case eligibility separately for each module.**

Maintain a data-flow diagram showing included and excluded cases.

<!-- Source PDF page 65 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 09 | RESEARCH DESIGN AND IN-SILICO PROTOTYPE**

**TOPIC 9.4**

## 9.4 Primary and secondary endpoints

Predefine what the project measures

#### Objective 1 endpoints

Primary segmentation endpoints may include whole-tumour Dice and HD95 on a held-out patient-level test set. Secondary endpoints can include class-specific Dice, sensitivity, specificity, volume error, inference time and habitat repeatability.

#### Objective 2 endpoints

Primary dosimetric endpoints may include BTV D95/D98 and selected OAR constraint status. Secondary endpoints may include whole-target coverage, normal brain Vx/mean dose, conformity, homogeneity and model-estimated TCP change.

#### Endpoint selection

Choose a small set of primary metrics before running experiments. Too many outcome metrics encourage selective reporting. Use consistent structure names and dose units across all cases.

#### Feasibility outcomes

A case can be classified as successful, limited or infeasible according to prespecified rules. Report all cases, including those where the boost cannot be achieved safely under the selected constraints.

#### Summary table

| Objective | Candidate primary endpoint | Important companion |
| --- | --- | --- |
| 1 | Whole-tumour Dice | HD95 and volume error |
| 1 | Low-ADC BTV overlap if reference exists | Habitat stability |
| 2 | BTV D95/D98 | OAR constraint status |
| 2 | Model TCP difference | Sensitivity analysis |

<!-- Source PDF page 66 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 09 | RESEARCH DESIGN AND IN-SILICO PROTOTYPE**

**TOPIC 9.5**

## 9.5 Reproducibility and experiment governance

Make each result traceable

#### Experiment identity

Assign each run a unique identifier. Record the case ID, source file hashes, software versions, model checkpoint hash, preprocessing parameters, ADC habitat rule, planning engine version, dose grid and all user-configured objectives.

#### Immutable inputs

Preserve source data. Derived images and masks should be stored as new artefacts, never silently overwrite source volumes. Track parent artefacts and transformations.

#### Run status

Record queued, running, completed, failed and cancelled states, along with timestamps and error messages. A failed run must not be presented as a completed result.

#### Reproduction

A researcher should be able to reopen a completed experiment and retrieve the exact inputs, configuration, metrics and visual overlays. This is a core platform capability, not an optional convenience.

**Version models, configs and input data.**

Keep a human-readable experiment report and machine-readable manifest.

<!-- Source PDF page 67 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 10 | LITERATURE EVIDENCE AND RESEARCH GAP**

**TOPIC 10.1**

## 10.1 Early ADC-guided dose painting: Orlandi et al.

Technical feasibility is not the same as universal feasibility

#### Study

Orlandi et al. (2016) investigated voxel-based dose painting in recurrent glioblastoma guided by DWI-derived ADC. The reported cohort contained five patients and the study examined hypofractionated retreatment plans [R1].

#### Reported lesson

Only three of the five cases met the critical-organ constraints used in the study. This demonstrates that geometry and nearby organs at risk can determine whether an ADC-guided boost is achievable.

#### Implication

The prototype must preserve OAR structures and report infeasible scenarios. It should not show the BTV as automatically boostable simply because it can be segmented.

#### Limitation

The study was small and addressed recurrent glioblastoma reirradiation. It should not be treated as a universal initial-treatment dose prescription.

**Use the paper as a dose-painting feasibility precedent.**

Do not transplant its dose schedule into the prototype as a clinical recommendation.

<!-- Source PDF page 68 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 10 | LITERATURE EVIDENCE AND RESEARCH GAP**

**TOPIC 10.2**

## 10.2 ADC-derived cellularity and TCP: Pang et al.

The closest methodological precedent for Objective 2

#### Study

Pang et al. (2023) used DWI/ADC-derived information to estimate cellular density in ten glioblastoma cases, constructed voxel-level TCP maps, identified low-TCP biological target volumes and simulated SIB dose escalation [R2].

#### Methodological contribution

The paper connects ADC-derived cellularity estimates with a radiobiological model and a boost-target definition. It offers a published pathway for building an exploratory BTV and evaluating dose escalation.

#### Reported result

The authors reported a mean modelled TCP increase of 8.44% in their in-silico analysis. This is not a measured improvement in patient outcome. Their work depends on the assumed cellularity relationship and radiobiological model.

#### Prototype implication

Implement a simplified transparent BTV method first, then optionally reproduce the published TCP-guided selection strategy if parameters and data are sufficiently documented. Compare the resulting BTV definitions rather than claiming a new dose-painting concept.

**Cite the published 8.44% as a model result only.**

Record model assumptions before comparing outputs.

<!-- Source PDF page 69 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 10 | LITERATURE EVIDENCE AND RESEARCH GAP**

**TOPIC 10.3**

## 10.3 Histological validation: Chang and Nocera

Evidence for and limits of the ADC-cellularity relationship

#### Chang et al. (2017)

The study used radiographically localised biopsies in glioblastoma and reported inverse association between ADC and histological cellularity. A multiparametric model performed more strongly than individual imaging features in that cohort [R4].

#### Nocera et al. (2025)

The independent validation study examined MRI-derived cellularity maps using image-guided biopsies. It found that performance varied by subgroup and cautioned against assuming that machine-learning cellularity estimates are uniformly accurate [R5].

#### Synthesis

Together, these studies justify investigating ADC and multiparametric MRI, while making clear that image-based labels cannot substitute for histology. The project can measure segmentation agreement and planning feasibility without claiming direct cellularity validation.

#### Design action

Include an evidence statement in the report that distinguishes radiological reference masks, pseudo-labels, expert-reviewed habitat masks and histological samples.

**Use biopsy evidence as biological rationale.**

State exactly which reference standard was used.

<!-- Source PDF page 70 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 10 | LITERATURE EVIDENCE AND RESEARCH GAP**

**TOPIC 10.4**

## 10.4 Clinical and technical dose-escalation evidence

A promising pilot and a technical delivery pipeline

#### Akbari et al. (2026)

A prospective pilot investigated machine-learning-guided dose escalation to MRI-derived high-risk infiltration regions in newly diagnosed glioblastoma. The study reported promising comparisons with historical controls but also a substantially higher rate of radiation necrosis; its results require randomised validation [R6].

#### GLIORAD (2026)

The GLIORAD pipeline explored ADC-guided dose painting by numbers in recurrent glioblastoma and reported technical plan-deliverability and quality-assurance outcomes [R3]. It is an important technical precedent but not proof of better survival.

#### Lesson

AI-directed target selection and deliverable dose plans do not automatically produce clinical benefit. Normal-tissue injury, model validity and patient selection remain central.

#### Prototype action

Include a visible safety panel and report plan constraint violations. Do not frame the project as a clinical efficacy trial.

**Present the Akbari study with its toxicity result and historical-control design.**

Present GLIORAD as technical feasibility evidence.

<!-- Source PDF page 71 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 10 | LITERATURE EVIDENCE AND RESEARCH GAP**

**TOPIC 10.5**

## 10.5 SPECTRO-GLIO, research gap and novelty

Avoid overstating what is new

#### Related clinical evidence

SPECTRO-GLIO investigated a biologically guided dose boost using MR spectroscopy imaging, not ADC. Its phase III results did not demonstrate a significant overall-survival benefit from the tested escalation strategy [R7]. This is relevant context but is not a direct test of the proposed ADC-guided method.

#### Research landscape

ADC-based dose painting, ADC-derived BTVs and machine-learning-guided radiation escalation have all been explored. Therefore, the broad idea of applying AI or diffusion imaging to boost a tumour region should not be claimed as unprecedented.

#### Defensible gap

A focused contribution is to develop a reproducible integrated prototype that links AI tumour segmentation, transparent ADC habitat extraction, BTV generation, planning-engine integration, and paired dosimetric/radiobiological evaluation.

#### Novelty evidence

A formal systematic or scoping review would be needed before claiming no equivalent integrated system exists. For this project, describe the contribution as an implementation and evaluation of an integrated workflow, not the first-ever ADC-guided treatment approach.

**Do not conflate spectroscopy-guided and ADC-guided studies.**

Make novelty claims proportional to the literature review.

<!-- Source PDF page 72 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 11 | PUBLIC DATASETS AND CASE SELECTION**

**TOPIC 11.1**

## 11.1 Dataset strategy

Use separate collections for separate prototype tasks

#### No single perfect collection

Public neuro-oncology datasets vary in MRI channels, ADC availability, annotations and radiotherapy planning artefacts. It is usually more practical to select one source for robust segmentation development and another for integration or planning tests.

#### Primary strategy

Use UCSF-PDGM or a compatible BraTS collection for anatomical tumour segmentation. Use CFB-GBM cases with matched ADC, CT, RTDOSE and structures where possible to test MRI-to-dose integration. Use Burdenko only when authorised access is available for full DICOM-RT planning tests.

#### Case-level matching

The number of cases with each modality separately does not equal the number of cases containing every required modality. Build a per-subject availability matrix and take the intersection required for each experiment.

#### Dataset provenance

For every source, record collection name, version/date, citation DOI, license/data-use terms and preprocessing applied by the data submitter.

#### Summary table

| Collection | Strongest potential use | Caution |
| --- | --- | --- |
| UCSF-PDGM | Multiparametric MRI and ADC segmentation work | Per-exam ADC scale factors |
| CFB-GBM | MRI, ADC subset and RTDOSE linkage | Modality overlap varies by case |
| Burdenko-GBM-Progression | Full DICOM RT planning files | Controlled access due to facial re-identification risk |
| QIN-GBM | Repeatability / test-retest imaging | Access and protocol-specific review |

<!-- Source PDF page 73 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 11 | PUBLIC DATASETS AND CASE SELECTION**

**TOPIC 11.2**

## 11.2 UCSF-PDGM

A strong MRI and tumour-annotation source

#### Collection

UCSF-PDGM contains approximately 495 diffuse-glioma subjects and includes multiparametric MRI, diffusion-related files and tumour annotations [R14]. It is useful for tumour segmentation research and for inspecting ADC in a larger research cohort.

#### ADC update

The TCIA collection added a per-exam list of scale factors in November 2026 to convert ADC pixel values to physical units. The submitters noted variation across the cohort due to scanner/acquisition differences [R14]. This update must be included in the preprocessing plan.

#### Limitations

Not every case necessarily contains every sequence in the exact format required by the chosen network. The collection is large, and download/storage requirements are substantial. Check data access terms and the latest collection version.

#### Use in AI-LATS

Use the dataset for whole-tumour segmentation and as an ADC-habitat development cohort where valid ADC data and masks align. It does not automatically provide original radiotherapy planning structures and plans for every patient.

**Create a modality manifest before training.**

Apply the correct per-exam ADC conversion factor.

<!-- Source PDF page 74 -->

**CHAPTER 11 | PUBLIC DATASETS AND CASE SELECTION**

## 11.3 CFB-GBM: modality availability and dose-data role

Use the collection as a bridge between MRI, ADC and radiotherapy data, but select cases by patient-level overlap.

Cohort and time point The TCIA CFB-GBM collection contains 264 glioblastoma patients. The figures below are baseline (T0) availability counts from the collection metadata; they are marginal counts, not a count of patients who have every modality.

| T0 modality / annotation | Available cases | AI-LATS use |
| --- | --- | --- |
| T1Gd | 264 | Anatomical / contrast-enhanced MRI input where protocol-compatible |
| T1 gradient echo (T1-GE) | 215 | Potential anatomical input; verify exact sequence role |
| T2-FLAIR | 255 | Tumour-associated signal / oedema context |
| T2* | 241 | Optional additional sequence; not required for the first model |
| ADC | 129 | Quantitative diffusion analysis after unit/scaling verification |
| T2 anatomical | 125 | Potential model channel only if consistently available |
| CT | 195 | Potential planning CT for dose calculations |
| RTDOSE | 194 | Existing dose-grid inspection and dose-distribution analysis |
| MASK | 264 | Collection-provided segmentation/mask; inspect semantics |
| GTV | 261 | Gross tumour-volume reference/contour information; inspect format and definition |

#### Appropriate use

CFB-GBM is useful for testing whether a candidate BTV can be registered to matched CT and existing RTDOSE data. Its ADC subset can support habitat analysis for eligible cases. Use the accompanying availability spreadsheets to construct the exact T0 patient intersection before selecting cases.

Important limitation An RTDOSE file allows dose inspection; it does not by itself provide all beam, machine, structure and optimisation information needed to recreate or re-optimise the original plan. Do not assume that RTPLAN and RTSTRUCT are present for every case. Do not combine different patients’ modalities.

Source: TCIA CFB-GBM collection, version 4 updated 11 September 2026; see the modality-availability tables and data dictionary [R15].

<!-- Source PDF page 75 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 11 | PUBLIC DATASETS AND CASE SELECTION**

**TOPIC 11.4**

## 11.4 Burdenko and QIN-GBM

Specialist datasets for planning and repeatability

#### Burdenko

The Burdenko Glioblastoma Progression dataset contains 180 cases with planning CT, four MRI sequences and associated RTSTRUCT, RTPLAN and RTDOSE files. It is useful for testing a complete DICOM-RT workflow, subject to controlled access requirements [R16].

#### Controlled-access issue

Some collection images may permit facial reconstruction, so access is controlled under the dataset’s data-access policy. A research team should request and use this dataset only after reviewing the requirements.

#### QIN-GBM

The QIN-GBM treatment-response collection contains repeat imaging intended to examine test-retest characteristics of advanced MRI, including diffusion measures. This can support exploratory repeatability work if access and image pairing are verified [R17].

#### Use cases

Burdenko tests RT structures/plans/doses. QIN-GBM tests whether ADC habitats are stable across repeat acquisitions. Neither should be assumed to be interchangeable with the primary segmentation cohort.

**Check controlled-access obligations before downloading.**

Use repeat-scan pairs to study stability, not to inflate training sample size.

<!-- Source PDF page 76 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 11 | PUBLIC DATASETS AND CASE SELECTION**

**TOPIC 11.5**

## 11.5 Data licensing and cohort manifest

Make dataset selection auditable

#### Licensing

Publicly accessible does not mean unrestricted. Verify collection license, attribution, data usage policy, controlled-access requirements and whether derivative sharing is allowed. Keep citation metadata with the dataset record.

#### Manifest schema

For each subject, record pseudonymous case ID, collection/version, time point, MRI sequences, ADC availability and scale factor, segmentation availability, CT availability, RTSTRUCT/RTPLAN/RTDOSE availability, treatment status and eligibility per experiment.

#### Missingness

Represent missing modalities explicitly. A missing ADC map is not a zero ADC map. A missing RTPLAN is not a plan with zero fields. Do not create placeholder data that can be mistaken for actual measurements.

#### Reproducibility

Freeze the cohort manifest for each experiment and record changes. If a collection is updated, state the version and whether the model was retrained or reevaluated.

**Store license and DOI for each collection.**

Use a data manifest as the source of truth for case eligibility.

<!-- Source PDF page 77 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 12 | IMAGE ENGINEERING, DICOM/NIFTI AND REGISTRATION**

**TOPIC 12.1**

## 12.1 DICOM and NIfTI

Medical image file formats and roles

#### DICOM

DICOM stores medical images and metadata in a standardised format. It may include patient/study/series identifiers, geometry, acquisition information and modality-specific attributes. Radiotherapy uses additional DICOM objects such as RTSTRUCT, RTPLAN and RTDOSE.

#### NIfTI

NIfTI is a common neuroimaging volume format. It stores image arrays and spatial transforms in a compact file, often .nii or .nii.gz. It is convenient for AI pipelines but may not preserve every DICOM acquisition attribute needed for full radiotherapy workflow.

#### Interoperability

A robust pipeline should support importing public DICOM and NIfTI data, convert only when necessary and retain provenance. If conversion is performed, record the converter, version, command/configuration and output geometry.

#### Application design

The case record should distinguish source format, canonical processing format and display format. The browser viewer should receive data in a form compatible with its loader and volume model.

#### Summary table

| Format | Typical role | Caution |
| --- | --- | --- |
| DICOM MR/CT | Clinical imaging source | Metadata and geometry must be preserved |
| NIfTI | AI volume processing | Check affine and voxel units |
| RTSTRUCT | RT contours | Coordinate frame and contour semantics |
| RTPLAN | Treatment plan | Beam/technique parameters |
| RTDOSE | Dose grid | Grid scaling and reference geometry |

<!-- Source PDF page 78 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 12 | IMAGE ENGINEERING, DICOM/NIFTI AND REGISTRATION**

**TOPIC 12.2**

## 12.2 Voxel geometry and coordinate systems

The most important data-integrity requirement

#### Voxel-to-world mapping

A voxel index (i,j,k) maps to a physical location through the image affine or DICOM geometry. Spacing, direction cosines and origin define the coordinate system. The same array shape does not guarantee the same physical orientation.

#### Coordinate conventions

Neuroimaging often uses RAS or LPS conventions. DICOM patient coordinates are commonly LPS. Conversion errors can flip left/right or rotate data. The pipeline must be explicit about coordinate systems and test transformations.

#### Mask alignment

A tumour mask must share the same physical space as the MRI it overlays. A BTV transferred to CT must be transformed through the saved MRI-to-CT registration, not simply resized to the CT array dimensions.

#### Validation

Check affine matrices, orientation labels, bounding boxes, physical landmarks and overlay appearance in axial, sagittal and coronal planes. Automated geometric assertions should be included in the backend.

**Never align medical images by array shape alone.**

Preserve source and derived affines/transforms.

<!-- Source PDF page 79 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 12 | IMAGE ENGINEERING, DICOM/NIFTI AND REGISTRATION**

**TOPIC 12.3**

## 12.3 Registration and resampling

Move volumes into a shared physical space

#### Registration

Rigid registration estimates translation and rotation. Affine registration can also account for scale and shear. Deformable registration estimates spatially varying transformations but may distort local geometry and must be used cautiously for quantitative maps.

#### Within-session alignment

T1, T1ce, T2, FLAIR and DWI/ADC acquired during one examination may still differ in position, resolution or distortion. Registration should be assessed visually and quantitatively, particularly for EPI-based diffusion imaging.

#### Resampling choices

Continuous image intensity uses interpolation such as linear or B-spline where appropriate. Discrete labelmaps require nearest-neighbour interpolation to avoid creating fractional labels. ADC should be resampled once using a documented interpolation method.

#### Transform provenance

Store the transform direction, reference image, moving image, method, parameters and quality assessment. If transform inversion is required for export, verify it with landmarks and overlays.

**Do not use linear interpolation for discrete masks.**

Inspect DWI distortion before relying on voxel-level ADC targeting.

<!-- Source PDF page 80 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 12 | IMAGE ENGINEERING, DICOM/NIFTI AND REGISTRATION**

**TOPIC 12.4**

## 12.4 Intensity normalisation and ADC calibration

Keep physical measurement separate from network scaling

#### MRI intensity

Conventional MRI intensities are usually relative and vary by scanner and acquisition. Normalisation can improve model training. Common approaches include foreground z-score normalisation or robust percentile scaling.

#### ADC quantitative scale

ADC is intended to retain physical units. A network may receive a normalised ADC channel, but habitat thresholds and reported ADC statistics should use a calibrated physical copy.

#### Dual representation

Store source ADC, calibrated ADC in mm²/s and optional network-input ADC. Each version should have a distinct artefact ID, checksum, units and transformation record.

#### Quality control

Check for missing scale factors, unexpected negative values, non-finite voxels, outliers and scanner-dependent distributions. A case with unresolved scaling should be excluded from quantitative habitat thresholds or flagged as non-comparable.

**Never overwrite calibrated ADC with z-score normalisation.**

Retain conversion factors per exam.

<!-- Source PDF page 81 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 12 | IMAGE ENGINEERING, DICOM/NIFTI AND REGISTRATION**

**TOPIC 12.5**

## 12.5 Image preprocessing pipeline

A reproducible sequence of transformations

#### Recommended stages

Load and validate images; inspect metadata; convert to a common format if needed; select reference geometry; register sequences; resample with appropriate interpolation; normalise network input channels; calibrate ADC; verify mask alignment; save a processing manifest.

#### Ordering

Registration should precede voxelwise multimodal fusion. ADC calibration should precede quantitative statistics. Label resampling should occur after the target grid is defined. The order and parameters can change measured habitat volumes, so they must be fixed or studied as sensitivity factors.

#### Data augmentation

Training augmentation may include spatial flips/rotations where anatomically acceptable, intensity perturbations and noise. Augmentation must not corrupt orientation semantics or create physically implausible ADC values in the quantitative output.

#### Pipeline testing

Use synthetic geometric phantoms or known landmarks to test orientation, spacing and transformation logic. Keep a small set of manually inspected gold-standard cases for regression testing.

**Save preprocessing configuration with each case.**

Use consistent interpolation and image grid policies.

<!-- Source PDF page 82 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 13 | GROUND TRUTH, ANNOTATION AND QUALITY CONTROL**

**TOPIC 13.1**

## 13.1 Reference labels for tumour segmentation

Understand what the model is learning

#### Reference annotation

Supervised segmentation requires a target mask. Public datasets may provide expert-edited or consensus tumour labels, but the label convention can differ across collections. Read each dataset’s annotation guide before training.

#### BraTS compartments

Common glioma labels include enhancing tumour, necrotic/non-enhancing core and peritumoral oedema. Whole tumour and tumour core are derived combinations of these labels. The exact class indices and definitions must be verified for the chosen dataset release.

#### Clinical target structures

GTV, CTV and PTV in radiotherapy datasets are not interchangeable with BraTS radiological compartments. A model trained on one type of label learns that definition and should not be evaluated against another without a mapping rationale.

#### Label metadata

Store annotator, source, version, review status and label semantics. If annotations are not expert-verified, describe them as dataset reference labels rather than perfect ground truth.

**Write a label dictionary for each dataset.**

Do not mix anatomical masks and planning structures without an explicit mapping.

<!-- Source PDF page 83 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 13 | GROUND TRUTH, ANNOTATION AND QUALITY CONTROL**

**TOPIC 13.2**

## 13.2 Low-ADC reference masks

What is the ground truth for the second segmentation?

#### The label gap

Most public glioma segmentation datasets do not provide histologically validated low-ADC BTV masks. A whole-tumour label does not tell the AI which intratumoral voxels are low ADC or high cellularity.

#### Algorithmic reference

A deterministic threshold or K-means habitat can create a reproducible pseudo-reference mask. It is useful for testing the data pipeline and inter-method agreement, but it is not independent biological ground truth.

#### Expert reference

A radiologist or appropriately qualified specialist may review candidate low-ADC maps and annotate plausible restricted-diffusion regions. This supports expert agreement analysis, but still does not prove histological cellularity.

#### Histology reference

Spatially matched biopsy labels are required for direct cellularity validation. This is likely a future validation stage, not a requirement for the software prototype.

**Report the reference standard for every metric.**

Do not call pseudo-label overlap “cellularity accuracy”.

<!-- Source PDF page 84 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 13 | GROUND TRUTH, ANNOTATION AND QUALITY CONTROL**

**TOPIC 13.3**

## 13.3 Human review and annotation workflow

Use clinical expertise without hiding uncertainty

#### Reviewer role

A radiologist or neuroradiologist can review tumour boundaries and diffusion findings. A radiation oncologist and medical physicist can review candidate BTV relevance and planning structures. The required reviewers depend on the task and local governance.

#### Annotation interface

3D Slicer or MONAI Label can support segmentation review. A user should see all relevant MRI channels, the predicted mask, the ADC habitat and uncertainty/quality flags.

#### Corrections

Human corrections should be saved as a new version, not overwrite the model output. Record the reviewer, timestamp, reason, affected structures and whether the correction is part of training or evaluation data.

#### Blinding

For an unbiased evaluation subset, reviewers should ideally assess images without seeing the model’s predicted result first, or the evaluation should otherwise document review order and potential bias.

**Keep model output and expert edits as separate artefacts.**

Record reviewer provenance.

<!-- Source PDF page 85 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 13 | GROUND TRUTH, ANNOTATION AND QUALITY CONTROL**

**TOPIC 13.4**

## 13.4 Inter-rater and intra-rater variation

Quantify the uncertainty in manual reference labels

#### Inter-rater variation

Different experts may draw slightly different tumour or low-ADC boundaries. A model cannot be expected to match every individual contour perfectly when experts themselves disagree.

#### Intra-rater variation

The same reviewer may produce different contours on separate occasions. Repeat annotation of a subset can estimate this source of variability.

#### Metrics

Dice and surface distance can be used to quantify agreement between readers. For categorical or quantitative judgments, use appropriate agreement statistics. The metric should match the data type and sampling design.

#### Interpretation

Model performance should be compared with human-human agreement where feasible. This gives context to a Dice score and helps distinguish model error from ambiguous boundaries.

**Use a small double-annotated subset if resources permit.**

Report uncertainty, not only one gold-standard mask.

<!-- Source PDF page 86 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 13 | GROUND TRUTH, ANNOTATION AND QUALITY CONTROL**

**TOPIC 13.5**

## 13.5 Annotation quality assurance

Catch label errors before training

#### Visual QA

Overlay masks on all relevant sequences and inspect slices throughout the volume. Check for disconnected artefacts, missing tumour portions, implausible contours and off-by-one slice errors.

#### Geometry QA

Confirm the mask affine, dimensions and spacing match the intended reference image. Check label values and ensure there are no unexpected intermediate values.

#### Statistical QA

Summarise label volumes and class proportions. Extremely small or large masks may indicate annotation or conversion errors. Outliers need review, not automatic deletion.

#### Versioning

Each corrected label should have a new version identifier and a short change note. Training and test labels should be protected from accidental editing after the evaluation split is frozen.

**Run automated label checks before each training run.**

Freeze test annotations before evaluating the final model.

<!-- Source PDF page 87 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 14 | AI ARCHITECTURE AND MODEL SELECTION**

**TOPIC 14.1**

## 14.1 Segmentation as a supervised learning problem

Define inputs, outputs and loss

#### Input tensor

A multiparametric MRI case can be represented as a tensor with channels for T1, T1ce, T2 and FLAIR, each spatially aligned on a common 3D grid. ADC may be an additional channel in a controlled experiment, but must be consistently available and calibrated.

#### Output tensor

A segmentation network predicts per-voxel class probabilities or labels. The model learns the dataset’s anatomical label convention, not direct histological truth unless histology-derived masks are training targets.

#### Loss

Common segmentation objectives include Dice loss, cross-entropy and combinations. Class imbalance is important because tumour subregions and especially small enhancing components may occupy a small fraction of the volume.

#### Inference

At inference, the model produces a probability map, which is converted to labels using a documented decision rule. The saved output must preserve the source geometry and class mapping.

**Document tensor channel order.**

Use a loss appropriate to multi-class segmentation and class imbalance.

<!-- Source PDF page 88 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 14 | AI ARCHITECTURE AND MODEL SELECTION**

**TOPIC 14.2**

## 14.2 U-Net and 3D U-Net

Why encoder-decoder networks fit volumetric segmentation

#### Encoder

The encoder progressively extracts features at multiple spatial scales. Early layers preserve fine edges and textures; deeper layers capture broader context.

#### Decoder

The decoder upsamples feature maps and combines them with encoder information through skip connections. This supports localisation of boundaries while retaining contextual representations.

#### 2D versus 3D

2D models process slices independently and can be memory efficient. 3D models use volumetric neighbourhoods and can learn inter-slice continuity, but consume more memory and may require patch-based training.

#### 2.5D compromise

A 2.5D model can stack adjacent slices as channels. It may capture limited through-plane context without full 3D memory cost. The chosen method should be justified by image spacing and hardware.

**Use physical spacing to judge whether 3D kernels are sensible.**

Evaluate 2D/2.5D only as a controlled alternative.

<!-- Source PDF page 89 -->

**CHAPTER 14 | AI ARCHITECTURE AND MODEL SELECTION**

## 14.3 nnU-Net V2: training-data contract

The model needs paired MRI channels and reference tumour labels, not unlabelled image files alone.

What each training case contains For supervised segmentation, each case has one or more input MRI channels and a corresponding expert/dataset reference mask. Channels must be aligned in the same physical space, with consistent channel numbering across all cases. The label mask must use a documented class dictionary.

`nnUNet_raw/` `Dataset501_Glioma/` `dataset.json` `imagesTr/` `CASE001_0000.nii.gz` `CASE001_0001.nii.gz` `CASE001_0002.nii.gz` `CASE001_0003.nii.gz` `labelsTr/` `CASE001.nii.gz` `imagesTs/ # optional inference/test inputs`

| File / field | Requirement |
| --- | --- |
| imagesTr | Training MRI channels; one file per channel using CASEID_XXXX.nii.gz naming. |
| labelsTr | Corresponding integer-valued segmentation mask for each training case. |
| imagesTs | Optional images for inference/testing; these are not training labels. |
| dataset.json | Defines channel_names, labels, number of training cases and file_ending. |
| Geometry | All channels and labels for a case must share the same grid and be co-registered. |

#### Channel strategy for this project

T1, T1ce, T2 and FLAIR may be used as four channels only for cases where all are available, correctly mapped and registered. ADC should first be preserved as a calibrated quantitative volume. Adding ADC as a neural-network channel is a separate experiment, not a reason to mix cases with incompatible channel sets.

Do not confuse image labels Tumour-compartment masks train anatomical tumour segmentation. They do not supply low-ADC or histologically validated high-cellularity masks. ADC habitat analysis is a separate downstream step unless a separately reviewed BTV label set is created.

The nnU-Net V2 data-format reference specifies DatasetXXX_Name, imagesTr, labelsTr, optional imagesTs and dataset.json; keep the inference channel order identical to training [R20].

<!-- Source PDF page 90 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 14 | AI ARCHITECTURE AND MODEL SELECTION**

**TOPIC 14.4**

## 14.4 MONAI-native alternatives: DynUNet and SegResNet

Use alternatives for controlled comparison

#### DynUNet

MONAI DynUNet is a configurable dynamic U-Net architecture that can be adapted to 2D or 3D segmentation problems. It supports different downsampling/upsampling configurations and deep supervision options.

#### SegResNet

SegResNet uses residual blocks and is a useful MONAI-native 3D segmentation baseline. It can be configured for multi-class volumetric segmentation.

#### Comparison design

Use the same patient splits, preprocessing, input channels and evaluation protocol. Record training time, GPU memory, inference time and metric distributions. A single high score on one small split is not enough to establish superiority.

#### Model selection

Choose the model that meets the research need with reproducible performance and manageable complexity. Do not select a model solely because it is the newest or most complex.

**Use nnU-Net V2 as the first baseline.**

Add SegResNet or DynUNet as a controlled benchmark.

<!-- Source PDF page 91 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 14 | AI ARCHITECTURE AND MODEL SELECTION**

**TOPIC 14.5**

## 14.5 Transformers and advanced architectures

A future experiment, not the first implementation

#### SwinUNETR

SwinUNETR combines a hierarchical transformer encoder with a U-shaped decoder for volumetric segmentation. It can model broader contextual relationships but can require substantial data and GPU resources.

#### VISTA-3D and generalist models

Universal or interactive segmentation models may provide useful transfer or annotation assistance. Their outputs still require task-specific validation and may not map neatly to the dataset’s tumour label scheme.

#### Why defer

The initial objective is to develop an integrated research prototype. Training several large architectures before the data pipeline and BTV definition are stable risks spending effort on model tuning rather than the scientific question.

#### Extension criteria

Consider a transformer or universal model only after a stable baseline exists, independent testing is available, and the proposed model addresses a demonstrated limitation of the baseline.

**Keep advanced architectures as later experiments.**

Compare on the same held-out cases and metrics.

<!-- Source PDF page 92 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 15 | MONAI CORE 1.6.2 AND NNU-NET V2**

**TOPIC 15.1**

## 15.1 MONAI as the medical-imaging AI framework

Framework versus model

#### Role

MONAI is a PyTorch-based ecosystem for medical imaging research and development. It provides domain-specific transforms, data utilities, neural-network building blocks, losses, metrics and model packaging. It is not itself the trained AI model.

#### Why use it

Medical volumes require spatially aware loading, orientation handling, resampling, cropping and post-processing. MONAI provides components designed for these workflows and integrates with the wider PyTorch ecosystem.

#### AI-LATS use

Use MONAI Core 1.6.2 for preprocessing transforms, training utilities, model components, inference and segmentation metrics. Use nnU-Net V2 as the primary baseline through the supported integration or an isolated nnU-Net environment.

#### Version pinning

Pin MONAI and PyTorch versions, store the environment specification and record GPU/CUDA details. A model checkpoint without its configuration and software provenance is not fully reproducible.

**MONAI is the framework; nnU-Net V2/DynUNet/SegResNet are model pipelines or architectures.**

Keep framework version and model version separate.

<!-- Source PDF page 93 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 15 | MONAI CORE 1.6.2 AND NNU-NET V2**

**TOPIC 15.2**

## 15.2 MONAI 1.6.2 release baseline

Version-sensitive engineering decisions

#### Release identity

PyPI lists MONAI 1.6.2 as released on 18 November 2026 and requires Python 3.10 or later [R18]. The project should use the exact pinned release if this is the declared baseline.

#### Release-note precision

Do not attribute every architecture or MONAI ecosystem capability to release 1.6.2. Some components were introduced in earlier releases and remain available in 1.6.2. Consult the tagged changelog for changes specific to the pinned release.

#### Security note

The 1.6.2 release notes include security-related fixes around handling of algorithm score imports and literal data in BundleGen mappings [R19]. Read configuration and bundles only from trusted, reviewed sources.

#### Environment validation

Install a compatible PyTorch build first, then MONAI 1.6.2. Verify Python, PyTorch, MONAI, CUDA visibility and GPU model with a small smoke test before downloading the complete dataset.

**Use the official tagged documentation for 1.6.2.**

Do not blindly execute third-party bundle configuration.

<!-- Source PDF page 94 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 15 | MONAI CORE 1.6.2 AND NNU-NET V2**

**TOPIC 15.3**

## 15.3 MONAI data transforms and datasets

Build a reproducible image pipeline

#### Loading

MONAI provides loaders and metadata-aware image workflows for medical volumes. Use appropriate readers for NIfTI and DICOM inputs. Keep a consistent representation across the training and inference pipeline.

#### Spatial transforms

Orientation, spacing, affine, crop, pad and resampling operations affect physical geometry. Use metadata-aware transforms and preserve the affine/spacing information required to restore predictions to the original volume.

#### Intensity transforms

Normalisation and intensity augmentation should be applied consistently to training data and deterministically at inference. Do not apply random transforms during final evaluation.

#### Cache strategy

Caching deterministic preprocessing can speed up experiments. Avoid caching large datasets into memory if system RAM is limited; use persistent cache or staged processing when appropriate.

**Separate deterministic preprocessing from random augmentation.**

Validate inverse transforms on a test volume.

<!-- Source PDF page 95 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 15 | MONAI CORE 1.6.2 AND NNU-NET V2**

**TOPIC 15.4**

## 15.4 nnUNetV2Runner integration

Connect MONAI with the nnU-Net V2 workflow

#### Documented interface

MONAI 1.6.2 documents monai.apps.nnunet.nnUNetV2Runner as an interface to use nnU-Net V2 for analysing, training and evaluating segmentation networks. The documented dependency requires nnunetv2 higher than 2.2 [R18].

#### Capabilities

The runner can execute a complete pipeline or expose individual stages. Outputs include converted nnU-Net-format datasets, data analysis, checkpoints, fold validation results and test predictions, depending on configuration.

#### Integration strategy

For the first prototype, invoke nnU-Net training/inference as a controlled backend job. Keep it separate from FastAPI request handling. Verify the actual installed interface signature and supported configuration against the 1.6.2 docs.

#### Interoperability

The model output must be converted back into the canonical NIfTI labelmap with correct geometry. Record class indices and any post-processing. A web viewer should receive a derived artefact, not an internal training directory.

**Pin nnunetv2 version explicitly.**

Test model-output geometry after conversion.

<!-- Source PDF page 96 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 15 | MONAI CORE 1.6.2 AND NNU-NET V2**

**TOPIC 15.5**

## 15.5 Model bundles and reproducible packaging

Package weights with the information needed to use them

#### Bundle concept

A model bundle packages weights, network configuration, inference transforms, metadata and related artefacts in a reproducible structure. MONAI Bundle conventions support sharing and deploying model workflows across environments.

#### AI-LATS bundle content

Include model architecture, input channels, label definitions, preprocessing transforms, checkpoint, software versions, training dataset identifiers, intended use, limitations, evaluation summary and inference instructions.

#### Security

Treat imported bundles and configuration as executable/untrusted until reviewed. Avoid evaluating arbitrary imports or unsafe expressions. Store checksums and identify the bundle source.

#### Release

Version each model independently from the web application. The application should display the model ID and version used for each segmentation run.

**A checkpoint alone is not a reproducible model release.**

Store training provenance and intended-use limitations.

<!-- Source PDF page 97 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 16 | TRAINING, OPTIMISATION AND REPRODUCIBILITY**

**TOPIC 16.1**

## 16.1 Dataset split and leakage prevention

Partition at patient level

#### Patient-level split

All images, time points and slices belonging to one patient must remain within one partition for a given experiment. Splitting slices randomly can put nearly identical anatomy in training and testing and inflate performance.

#### Train/validation/test

Training data fit parameters; validation data support model selection and tuning; test data provide a final estimate after model choices are frozen. Cross-validation can be useful when the cohort is modest, but the patient grouping must be maintained.

#### External validation

A separate collection can test robustness to different acquisition settings. Differences in scanner, institution and preprocessing can create domain shift. Do not claim external validation merely because a second dataset was used for a different module.

#### Protocol

Record the split seed, group identifiers, stratification variables and data version. Freeze the test cohort and do not use its labels to tune the model.

**Never split by slice.**

Use patient grouping and record the split file.

<!-- Source PDF page 98 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 16 | TRAINING, OPTIMISATION AND REPRODUCIBILITY**

**TOPIC 16.2**

## 16.2 Training loop and optimisation

The basic supervised learning process

#### Training cycle

Load a batch of aligned channels and labelmaps, apply training transforms, run the model forward pass, calculate a segmentation loss, backpropagate gradients, update parameters and record training/validation metrics.

#### Loss design

Dice-based losses help address class imbalance; cross-entropy provides voxelwise classification supervision. Combined losses are common. The choice should be fixed before final model comparison or tuned only on validation data.

#### Optimiser

Adam or AdamW are common starting optimisers. Learning rate, scheduler, weight decay, batch size and patch size should be selected with validation evidence and recorded. Avoid tuning on the held-out test cohort.

#### Checkpoint selection

Select checkpoints using a predefined validation metric or composite rule. Keep the best checkpoint and the training log. Store the exact epoch and configuration used for the final inference model.

**Track train and validation curves.**

Use validation data for model selection, not final performance claims.

<!-- Source PDF page 99 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 16 | TRAINING, OPTIMISATION AND REPRODUCIBILITY**

**TOPIC 16.3**

## 16.3 GPU memory and 3D training

Make volumetric training practical

#### Memory demand

3D networks process volumetric patches and feature maps. Memory use rises with patch size, channel count, feature width, batch size and network depth. Full-volume training may not fit on a moderate GPU.

#### Patch training

Patch-based training samples smaller 3D regions. nnU-Net configures patch size and batch size according to dataset geometry and available resources. MONAI-native models need explicit patch and sampling decisions.

#### Mixed precision

Automatic mixed precision can reduce memory and improve throughput on compatible GPUs. It requires numerical stability checks and reproducible configuration.

#### Fallback

If GPU memory is limited, use smaller patches, lower batch size, gradient accumulation or a 2.5D design. Report the chosen configuration and do not imply full 3D context if using 2D slices.

**Measure actual GPU RAM before finalising model choice.**

Keep input channel count minimal and justified.

<!-- Source PDF page 100 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 16 | TRAINING, OPTIMISATION AND REPRODUCIBILITY**

**TOPIC 16.4**

## 16.4 Data augmentation and domain variation

Improve robustness without corrupting the physics

#### Spatial augmentation

Flips, rotations, scaling and elastic deformation may improve segmentation generalisation, but must preserve valid anatomy and label alignment. Laterality labels and physical orientation should not be silently changed in ways that alter interpretation.

#### Intensity augmentation

MRI intensity shifts, noise and contrast changes can mimic scanner variability. Apply only to network inputs, not to the calibrated ADC values used for quantitative habitat analysis.

#### Modality dropout

If some MRI sequences are missing in real use, a deliberate modality-dropout or separate channel-availability strategy may be tested. Do not replace missing data with zero without training and validating that representation.

#### Robustness experiment

Evaluate performance by sequence availability, scanner, acquisition protocol and tumour subgroup where sample sizes permit. Small subgroup counts should be reported descriptively rather than used for strong statistical claims.

**Augment the network representation, not the physical ADC source.**

Report scanner and modality availability.

<!-- Source PDF page 101 -->

**CHAPTER 16 | TRAINING, OPTIMISATION AND REPRODUCIBILITY**

## 16.5 Training experiments and reproducibility

Separate the tumour-segmentation experiment from ADC-habitat analysis and radiotherapy integration.

| Experiment | Method | Question / output |
| --- | --- | --- |
| E1 - primary segmentation | Train nnU-Net V2 on a compatible TCIA cohort such as UCSF-PDGM using expert/dataset tumour masks. | Establish baseline class-wise segmentation and boundary performance. |
| E2 - architecture comparison | Train MONAI SegResNet using the same cases, input channels, patient splits and evaluation protocol. | Compare Dice, HD95, inference time, memory use and class-wise errors. |
| E3 - ADC habitat analysis | Inside the predicted tumour mask, compare relative ADC thresholding (e.g., Q25) with 3-cluster K-means. | Measure target volume, spatial consistency and agreement with expert-reviewed candidate BTVs where available. |
| E4 - external / integration test | Use a second public collection only where input channels, labels, geometry and acquisition definitions are compatible. Use CFB-GBM for matched ADC/CT/RTDOSE integration where available. | Assess domain shift and test the MRI-to-dose workflow; do not call a modality-mismatched test external validation. |

#### Reproducibility record

For every run, record collection version and patient manifest, train/validation/test IDs, random seed, channel mapping, preprocessing transforms, model and framework versions, optimizer, learning rate, patch/batch size, epochs, checkpoint hash, GPU/CUDA details and evaluation scripts.

Validation rule Keep every time point and slice from one patient inside a single data partition. Do not tune the final test set. An ADC threshold/K-means pseudo-mask can test algorithmic consistency, but it is not histological ground truth.

<!-- Source PDF page 102 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 17 | ADC HABITATS AND BTV GENERATION**

**TOPIC 17.1**

## 17.1 Tumour mask as the ADC analysis domain

Restrict habitat analysis to a defensible region

#### Domain mask

ADC habitat analysis should be performed inside a defined tumour mask. The mask could be a whole-tumour label, tumour core or clinically reviewed GTV. The choice changes the ADC distribution and the final BTV.

#### Mask semantics

A BraTS whole-tumour mask may include oedema and other compartments, while a clinical GTV may represent a different contouring concept. The chosen mask and rationale must be documented.

#### Preprocessing

The tumour mask must be registered to the calibrated ADC volume. Apply nearest-neighbour interpolation if resampling a discrete label. Exclude non-finite ADC voxels and handle zeros according to the dataset’s acquisition/processing convention.

#### Output

Generate a masked ADC volume or summary distribution for review. Retain the unmasked ADC volume for visual inspection and QC.

**Choose and name the tumour domain explicitly.**

Do not assume “whole tumour” means the same thing in all datasets.

<!-- Source PDF page 103 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 17 | ADC HABITATS AND BTV GENERATION**

**TOPIC 17.2**

## 17.2 Relative ADC thresholding

A transparent baseline for candidate low-ADC regions

#### Method

Calculate a percentile threshold within the accepted tumour domain. A simple candidate mask may select voxels with ADC at or below the 25th percentile, provided the exact threshold rule is fixed and reported.

#### Advantages

Relative thresholding adapts to the within-case ADC distribution and is simple to explain. It provides a reproducible baseline and avoids applying one arbitrary absolute threshold across scanners.

#### Limitations

A fixed quartile always selects approximately one quarter of the eligible voxels before filtering, even when the tumour has a narrow or noisy ADC distribution. It may include artefacts, necrosis boundaries or non-tumour components if the mask is poorly defined.

#### Sensitivity

Test more than one percentile, such as 10th, 20th and 25th, as a sensitivity analysis. Do not select the percentile after seeing which produces the most favourable radiotherapy result.

#### Summary table

| Rule | Definition | Interpretation |
| --- | --- | --- |
| Q10 | ADC <= 10th percentile | Smallest low-ADC habitat |
| Q20 | ADC <= 20th percentile | Alternative candidate habitat |
| Q25 | ADC <= 25th percentile | Quartile-style candidate habitat |

<!-- Source PDF page 104 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 17 | ADC HABITATS AND BTV GENERATION**

**TOPIC 17.3**

## 17.3 K-means ADC habitat clustering

Unsupervised classification of intratumoral diffusion

#### Concept

K-means partitions feature vectors into k clusters by minimising within-cluster squared distance. For ADC-only clustering, each eligible voxel is represented by its calibrated ADC value; the cluster with the lowest centroid is labelled low-ADC.

#### Implementation

Initialise the algorithm reproducibly, select k (for example 3), fit only to eligible tumour voxels, order clusters by centroid and map labels back to the original 3D grid. Apply spatial connected-component review after clustering.

#### Strength

K-means can reveal multiple ADC habitats without requiring voxel-level expert labels. It is useful as an exploratory and reproducible image-analysis method.

#### Limitations

K-means ignores spatial neighbourhood unless spatial features are added. It is sensitive to outliers, scale, initialisation and k. Clusters are mathematical groups, not pathology classes. The low centroid does not prove high cell density.

**Use fixed random seeds and report k.**

Call clusters ADC habitats, not validated cellularity classes.

<!-- Source PDF page 105 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 17 | ADC HABITATS AND BTV GENERATION**

**TOPIC 17.4**

## 17.4 Combining thresholds and habitat clustering

Create a candidate BTV with explicit rules

#### Hybrid rule

One option is to use the lower ADC cluster and intersect it with a lower-percentile threshold. This may reduce a diffuse cluster boundary, but it is a design choice that must be tested rather than assumed superior.

#### Morphology

Small isolated components may be artefacts or small meaningful regions. Apply minimum-volume or connected-component filtering only with an explicit justification. Record pre- and post-filter volumes.

#### Exclusion masks

Where available, exclude necrosis, cystic regions or obvious non-viable compartments from the candidate boost target. Such exclusions require reliable labels and expert review.

#### BTV object

The final BTV is a labelmap with spatial geometry, method name, parameter configuration, volume, mean/median ADC, percentile threshold and provenance. Preserve the original habitat map as a separate artefact.

**Never discard components without recording the rule.**

Keep original and post-processed BTV masks.

<!-- Source PDF page 106 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 17 | ADC HABITATS AND BTV GENERATION**

**TOPIC 17.5**

## 17.5 BTV geometry and transfer to radiotherapy

Create a spatially valid target for planning

#### Geometry

A BTV includes voxel indices, physical spacing, orientation, origin and coordinate frame. It must be transformed to the planning CT coordinate space through a stored MRI-to-CT registration.

#### Margins

A candidate biological target may be expanded or contracted for planning reasons, but any margin is an explicit experimental parameter and needs clinical/physics oversight. Do not silently apply a default margin.

#### Export

Export a labelmap in NIfTI for analysis and, where compatible, convert the contour to a DICOM RTSTRUCT through a validated conversion workflow. Verify contour location in the planning system.

#### Acceptance

The BTV must overlap the intended tumour domain, remain within expected anatomical bounds and appear correctly aligned in three planes. Record any resampling or contour simplification.

**A visually correct BTV on MRI may still be misplaced on CT.**

Verify the exported contour in the planning environment.

<!-- Source PDF page 107 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 18 | SEGMENTATION VALIDATION AND PERFORMANCE METRICS**

**TOPIC 18.1**

## 18.1 Dice and intersection over union

Measure overlap between predicted and reference masks

#### Dice coefficient

Dice measures twice the size of the intersection divided by the sum of predicted and reference volumes. It ranges from zero (no overlap) to one (perfect overlap). It is widely used for segmentation evaluation.

#### IoU

Intersection over Union divides the intersection by the union of the two masks. It also ranges from zero to one and penalises disagreement differently from Dice.

#### Interpretation

Dice is sensitive to region size. A large whole-tumour region can have a high Dice score while a small subregion remains poorly segmented. Report class-specific and case-specific metrics.

#### BTV limitation

Dice for low-ADC masks is meaningful only against an identified reference mask. If the reference is generated by the same thresholding algorithm, it measures implementation agreement rather than independent accuracy.

#### Summary table

| Metric | Formula | Range |
| --- | --- | --- |
| Dice | 2\|A∩B\|/(\|A\|+\|B\|) | 0 to 1 |
| IoU | \|A∩B\|/\|A∪B\| | 0 to 1 |

<!-- Source PDF page 108 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 18 | SEGMENTATION VALIDATION AND PERFORMANCE METRICS**

**TOPIC 18.2**

## 18.2 Sensitivity, specificity and precision

Evaluate different error types

#### Sensitivity

Sensitivity measures the proportion of reference-positive voxels correctly identified. Low sensitivity means the model misses parts of the reference target.

#### Specificity

Specificity measures the proportion of reference-negative voxels correctly excluded. In large image volumes, a high specificity can coexist with many false-positive tumour voxels because background is much larger than tumour.

#### Precision

Precision measures the proportion of predicted-positive voxels that are truly positive in the reference. It helps describe false-positive burden.

#### Reporting

Report voxel-level metrics carefully and supplement them with overlap and boundary metrics. State whether metrics are macro-averaged per case, pooled across voxels or averaged across classes.

**Do not report accuracy alone for highly imbalanced segmentation.**

Define the positive class for each metric.

<!-- Source PDF page 109 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 18 | SEGMENTATION VALIDATION AND PERFORMANCE METRICS**

**TOPIC 18.3**

## 18.3 Surface distance and HD95

Boundary accuracy matters for target transfer

#### Hausdorff distance

Hausdorff distance measures the maximum nearest-surface distance between two boundaries. It can be dominated by a single outlier voxel or small disconnected component.

#### HD95

The 95th percentile Hausdorff distance reduces sensitivity to extreme outliers while retaining information about boundary disagreement. Its interpretation depends on whether distances are computed in physical millimetres.

#### Surface Dice

Surface Dice measures the proportion of boundary points within a specified tolerance. It can be more clinically interpretable when an agreed tolerance is available.

#### MONAI implementation

MONAI provides metrics such as HausdorffDistanceMetric and surface-distance metrics. Verify spacing is supplied correctly so a distance is reported in physical units rather than raw voxels [R21].

**Report HD95 in millimetres where possible.**

Specify the surface tolerance used for Surface Dice.

<!-- Source PDF page 110 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 18 | SEGMENTATION VALIDATION AND PERFORMANCE METRICS**

**TOPIC 18.4**

## 18.4 Calibration, uncertainty and repeatability

Evaluate more than a single hard mask

#### Probability maps

Segmentation models can output per-voxel class probabilities. Confidence maps can help identify uncertain boundaries, but high confidence does not guarantee correctness.

#### Uncertainty

Test-time augmentation, ensembles or model-based uncertainty estimates can highlight regions where predictions vary. Treat these as uncertainty indicators requiring validation.

#### Repeatability

Where repeat DWI/ADC examinations exist, compare the habitat masks between acquisitions. Account for registration, biological change and acquisition differences.

#### Calibration

If probabilities are used for downstream decisions, assess calibration with appropriate methods. Do not interpret softmax probability as a validated clinical confidence score without calibration analysis.

**Separate predictive uncertainty from data-quality problems.**

Use repeat scans only with careful temporal interpretation.

<!-- Source PDF page 111 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 18 | SEGMENTATION VALIDATION AND PERFORMANCE METRICS**

**TOPIC 18.5**

## 18.5 Reporting standards and final validation

Make the AI study reproducible and transparent

#### CLAIM

The Checklist for Artificial Intelligence in Medical Imaging (CLAIM) provides reporting guidance for medical-imaging AI studies [R22]. It encourages transparent reporting of data sources, reference standards, partitions, model development, evaluation and limitations.

#### Cohort diagram

Show how many subjects were available, excluded, used for training, validation and testing, and used for radiotherapy analysis. Distinguish patient counts from scan and slice counts.

#### Final model evaluation

Freeze the final model and test protocol. Report confidence intervals or case-level distributions where feasible. Include failure examples and not just successful visual cases.

#### Prototype conclusion

Conclude only what the measurements support: segmentation agreement, robustness, workflow performance, spatial integration and dosimetric feasibility within tested scenarios.

**Use CLAIM as a reporting checklist.**

Report failures, exclusions and data limitations.

<!-- Source PDF page 112 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 19 | AI-LATS APPLICATION ARCHITECTURE**

**TOPIC 19.1**

## 19.1 System requirements and design principles

A research workstation rather than a static dashboard

#### Purpose

The application gives researchers one consistent workspace for case selection, MRI review, AI segmentation, ADC habitat analysis, radiotherapy simulation and results comparison. It must make the computational stages traceable and allow the same research case to move through the workflow without losing spatial metadata.

#### Design principles

Separate presentation from scientific computation; preserve source data; use case-level identifiers; run heavy calculations asynchronously; version models and configurations; visualise uncertainty and constraint status; make all generated outputs reproducible.

#### Technology baseline

Frontend: React + Vite + TypeScript. API: Python FastAPI. AI: MONAI Core 1.6.2 and nnU-Net V2. Image analysis: NumPy, SciPy and scikit-learn. Visualisation: Cornerstone3D, VTK.js and Plotly.js. Planning: a separately integrated research engine such as matRad; SlicerRT/3D Slicer for RT data visualisation and analysis.

#### No clinical deployment

The first build is for public research datasets and local prototype experimentation. It does not need authentication and enterprise infrastructure beyond what is required for safe research handling, but it must still prevent accidental exposure of data.

**Keep computation on the Python backend.**

Treat the case as the central unit of work.

<!-- Source PDF page 113 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 19 | AI-LATS APPLICATION ARCHITECTURE**

**TOPIC 19.2**

## 19.2 Frontend application structure

React pages and reusable modules

#### Research overview

A dashboard can show case counts, queued jobs, completed analyses and plan comparisons. These are workflow indicators, not clinical outcome indicators. Empty or unavailable metrics should display as unavailable rather than zero.

#### Core pages

A sensible navigation model includes Research Overview, Cases, MRI and Segmentation, ADC Habitat Analysis, Radiotherapy Simulation, Results and Experiment Reports. Each page should operate on a selected case and expose the relevant artefacts.

#### Component boundaries

Separate MRI viewer components, segmentation overlay controls, habitat configuration, radiotherapy scenario forms, DVH charts, OAR tables and result export. Keep scientific state (selected case, image series, segmentation version, BTV, plan run) separate from purely visual UI state.

#### TypeScript contracts

Define types for Case, ImageVolume, Segmentation, BTV, PlanScenario, DoseGrid, DVHSeries, Job and Experiment. Avoid passing unvalidated arbitrary JSON between components.

**Use a shared case context or state store.**

Make the selected experiment visible in each module.

<!-- Source PDF page 114 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 19 | AI-LATS APPLICATION ARCHITECTURE**

**TOPIC 19.3**

## 19.3 Backend service boundaries

Keep API orchestration distinct from scientific engines

#### FastAPI

FastAPI exposes endpoints for cases, image metadata, segmentation jobs, ADC analysis, simulation jobs, results and reports. It validates requests and coordinates services; it should not execute long-running training or dose optimisation inside a request handler.

#### Scientific services

Keep image preprocessing, model inference, ADC habitat generation, radiotherapy planning adapters, DVH calculation and TCP modelling in distinct service modules with defined input/output contracts.

#### Worker process

A worker consumes queued jobs, loads data from storage, executes the relevant computational service, saves outputs and updates job state. Heavy tasks may require process isolation because GPU memory and MATLAB runtime state are not equivalent to ordinary API tasks.

#### Adapter design

The radiotherapy engine should be called through an adapter that accepts validated case structures and plan objectives and returns dose, plan metadata and logs. This avoids coupling the frontend to MATLAB or a particular planning engine.

**Do not run MONAI inference inside a synchronous API route.**

Use adapters for external planning software.

<!-- Source PDF page 115 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 19 | AI-LATS APPLICATION ARCHITECTURE**

**TOPIC 19.4**

## 19.4 Data storage and experiment persistence

Keep large images and structured metadata in appropriate stores

#### Large artefacts

NIfTI, DICOM, labelmaps, dose grids and model checkpoints are large binary files. In the first prototype they can be stored in a controlled local filesystem. A later deployment may use object storage. Do not store binary volume data as base64 blobs in PostgreSQL rows.

#### Metadata

PostgreSQL can store case metadata, artefact references, job states, model versions, experiment settings, reviewer actions and metric summaries. The database record points to a binary object and includes its checksum.

#### Temporary outputs

Workers may create temporary conversion files and optimiser workspaces. Define retention and cleanup rules so failed runs do not silently consume storage or overwrite prior results.

#### Provenance

Each derived artefact should identify parent artefacts, software version, configuration, creator job and spatial reference. This allows a BTV to be traced back to its source ADC and tumour mask.

**Separate binary volume storage from relational metadata.**

Hash input and output files for provenance.

<!-- Source PDF page 116 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 19 | AI-LATS APPLICATION ARCHITECTURE**

**TOPIC 19.5**

## 19.5 Security, access and research safeguards

Protect data even in a prototype

#### Data minimisation

Use public de-identified datasets first. If local data are introduced later, remove direct identifiers and follow institutional approval and data-protection policy. Imaging headers can contain identifiers even when filenames are pseudonymous.

#### Upload validation

Limit file types and sizes, inspect decompression, reject malformed archives and prevent path traversal. Do not trust filenames or metadata supplied by an upload.

#### Access controls

If several researchers use the prototype, implement basic user authentication and case access rules. Audit who uploads, views, edits and exports data. Avoid public exposure of MRI files.

#### Disclaimer

Every screen and report should say “research prototype / simulated result - not for clinical treatment decisions”. Never present a plan as approved for treatment.

**Public datasets still have license and data-use terms.**

Add a persistent research-only warning.

<!-- Source PDF page 117 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 20 | FASTAPI, ASYNCHRONOUS JOBS AND STORAGE**

**TOPIC 20.1**

## 20.1 API design and versioning

A stable contract between React and Python

#### REST style

Use resource-oriented paths such as /api/v1/cases, /cases/{case_id}/images, /cases/{case_id}/segmentations and /experiments. Keep request and response objects explicit. Use standard status codes for validation failures, missing resources and accepted asynchronous jobs.

#### Versioning

Prefix the API with /api/v1. Breaking changes to payloads should be introduced with a new API version or a documented migration. The frontend should not depend on internal Python class structures.

#### Validation

Use typed request schemas for model selection, ADC habitat parameters and planning scenarios. Validate numeric ranges, required structures, units and supported data combinations before queueing a job.

#### Errors

Return an error code, safe message and job/case context. Keep full stack traces in server logs rather than exposing them to the browser.

#### Summary table

| Endpoint | Purpose |
| --- | --- |
| POST /cases | Create/import case |
| POST /cases/{id}/segmentation | Queue AI inference |
| POST /cases/{id}/adc-analysis | Queue habitat analysis |
| POST /cases/{id}/dose-simulation | Queue planning simulation |
| GET /jobs/{id} | Read job status |
| GET /results/{id} | Read result metadata |

<!-- Source PDF page 118 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 20 | FASTAPI, ASYNCHRONOUS JOBS AND STORAGE**

**TOPIC 20.2**

## 20.2 Asynchronous jobs and workers

Protect the API from long-running scientific computation

#### Why async

3D MRI inference, multi-case processing, dose calculation and optimisation can take much longer than a normal HTTP request. A route should validate the job, persist it and return a job ID rather than hold a connection open.

#### Job lifecycle

Use states such as queued, running, completed, failed and cancelled. Record progress when available, start/end timestamps, worker identity and a structured error. Do not mark a job completed until output files and metadata are safely persisted.

#### Queue

A lightweight queue with Redis and a Python worker can coordinate jobs. For a small local prototype, a simple durable job table and worker loop may be enough. Choose the least complex mechanism that meets reliability needs.

#### GPU concurrency

A single GPU may only support a limited number of simultaneous inference jobs. Use a worker concurrency limit and record GPU memory/runtime. Avoid starting several large MONAI models concurrently on the same device.

**Return 202 Accepted and a job ID for queued tasks.**

Limit worker concurrency according to GPU resources.

<!-- Source PDF page 119 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 20 | FASTAPI, ASYNCHRONOUS JOBS AND STORAGE**

**TOPIC 20.3**

## 20.3 File ingestion and format validation

Make imports safe and predictable

#### Accepted inputs

Specify supported inputs explicitly: NIfTI volumes, DICOM series and permitted DICOM-RT objects. Do not accept every archive format without inspection. Provide a clear upload manifest for multi-sequence cases.

#### Validation stages

Check file type, decompression, volume readability, image dimensions, spacing, orientation, affine, finite pixel values and required metadata. For ADC, verify units or a documented scale factor.

#### Series grouping

DICOM files should be grouped into series using metadata and image geometry rather than filenames alone. A case may contain many series; the user should be able to confirm which series correspond to T1, T1ce, T2, FLAIR, DWI and ADC.

#### Storage layout

Use a case-scoped directory with immutable raw inputs, processed images, labels, model outputs, BTVs, planning objects and reports. Never trust the original uploaded path when writing outputs.

**Validate geometry before showing the case as ready.**

Keep raw upload separate from derived outputs.

<!-- Source PDF page 120 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 20 | FASTAPI, ASYNCHRONOUS JOBS AND STORAGE**

**TOPIC 20.4**

## 20.4 Job result schema and provenance

Return artefacts the frontend can display

#### Result record

A completed segmentation job should return identifiers for tumour mask, probability map if retained, model version, input channel list, metrics and QC flags. An ADC analysis job should return habitat mask, threshold/centroids, statistics and BTV artefact.

#### Plan result

A planning job should return reference and modified plan identifiers, dose grids, structure references, DVH data, optimiser parameters, constraint status, engine version and log summary.

#### Artefact access

Use authenticated download routes or short-lived local URLs in a controlled prototype. The frontend should fetch volume metadata and binary payload separately. Large medical volumes should not be embedded as huge JSON arrays.

#### Provenance link

Every output should reference input artefact IDs and parent jobs. The result page should let a researcher navigate from a DVH curve to its plan, then to BTV and source MRI.

**Return metadata first, then retrieve large files efficiently.**

Do not lose parent-child artefact relationships.

<!-- Source PDF page 121 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 20 | FASTAPI, ASYNCHRONOUS JOBS AND STORAGE**

**TOPIC 20.5**

## 20.5 Operational monitoring and failure handling

Make long-running jobs understandable

#### Progress

Report meaningful stages such as validation, preprocessing, inference, post-processing, dose calculation, optimisation and report generation. Do not invent a precise percentage when the underlying engine cannot provide one.

#### Cancellation

Some jobs can be cancelled safely; others may only stop after a current computational step. The worker should write a cancellation state and clean temporary files without deleting source inputs.

#### Failure

Record a structured failure reason such as missing ADC scale, registration failure, insufficient structures, unavailable planning engine or out-of-memory. The interface should explain the reason and the corrective action.

#### Logging

Use structured logs with case and job IDs. Avoid including patient identifiers or full image data in logs. Preserve enough information to debug the pipeline.

#### Testing

Simulate worker crash, invalid file, missing modality, GPU failure and optimiser infeasibility. Confirm that the interface shows failure rather than a stale result.

**A failed run must not leave a misleading completed result.**

Make errors actionable and privacy-conscious.

<!-- Source PDF page 122 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 21 | REACT, VITE AND TYPESCRIPT INTERFACE**

**TOPIC 21.1**

## 21.1 Frontend framework and project setup

A modular interface for scientific workflows

#### React

React provides component-based rendering and state management. It is suitable for building a multi-page research workstation with reusable viewer controls, tables, forms and result panels.

#### Vite

Vite supplies the development server and build tool. It supports fast iteration and TypeScript-based React projects. Keep build-time configuration separate from runtime scientific parameters.

#### TypeScript

TypeScript provides compile-time contracts for cases, image metadata, jobs, segmentation results, BTVs and dose comparisons. This reduces accidental confusion between units, identifiers and optional data.

#### Project convention

Use feature-oriented folders: cases, MRI viewer, segmentation, ADC habitat, radiotherapy, results and shared layout. Keep network calls in services and visual state in hooks/stores.

**Use TypeScript from the first commit.**

Keep medical computation out of React components.

<!-- Source PDF page 123 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 21 | REACT, VITE AND TYPESCRIPT INTERFACE**

**TOPIC 21.2**

## 21.2 Navigation and researcher workflow

Organise the application around one case lifecycle

#### Workflow

The researcher selects or imports a case, verifies its modalities, opens MRI analysis, runs segmentation, reviews the tumour mask, runs ADC habitat analysis, approves or revises the candidate BTV, opens radiotherapy simulation and compares results.

#### Navigation

A persistent case header should show case ID, dataset source, selected timepoint and data-readiness status. Navigation tabs should be disabled only when a required upstream artefact is missing, with the reason shown.

#### Research overview

Display queued/running/completed jobs and recent experiments. Do not present counts as clinical statistics. The dashboard should help the researcher understand workflow state.

#### Case-centric design

All pages should reference the same canonical case object. Avoid duplicating patient details across pages or allowing a result from one case to be shown over another case’s MRI.

**Make the case context persistent across modules.**

Show missing data requirements before starting a job.

<!-- Source PDF page 124 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 21 | REACT, VITE AND TYPESCRIPT INTERFACE**

**TOPIC 21.3**

## 21.3 State management and data contracts

Prevent stale or mismatched scientific outputs

#### UI state

Store current page, selected viewport, slice position, selected sequence and visibility toggles as UI state. Store case, artefact, job and experiment identifiers as application data state.

#### Job state

A job can be queued or running while the user navigates away. Keep job state centrally or fetch it again on page entry. Do not rely on an ephemeral component state as the only record.

#### Version linking

A result must identify the exact segmentation and BTV versions used for its plan. When the user edits a mask, the previous plan should be labelled as based on the previous BTV version and should not silently update.

#### Type design

Use discriminated unions or explicit status enums. Represent missing values as null/undefined intentionally, not as empty strings or zero. Include units in names or metadata for ADC and dose quantities.

**Treat artefacts as immutable versions.**

Do not let edited BTVs silently alter old plans.

<!-- Source PDF page 125 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 21 | REACT, VITE AND TYPESCRIPT INTERFACE**

**TOPIC 21.4**

## 21.4 Scientific interaction patterns

Build controls that support inspection, not just decoration

#### MRI controls

Provide sequence selection, linked crosshair, slice slider, zoom, pan, window/level and overlay opacity. Preserve a reset-to-default action and show orientation and voxel spacing.

#### Segmentation review

Allow toggling tumour classes, colour overlays, opacity and 3D surface visibility. If editing is included, save a new reviewer-approved mask version with user and timestamp.

#### Habitat controls

Show selected algorithm, k or percentile, histogram, centroid/threshold values and habitat volume. Any parameter change should mark downstream BTV and planning results as stale until recalculated.

#### Dose controls

Show baseline and modified plan side by side. Parameter inputs should be clearly labelled as research scenarios, with unit and fractionation fields. The application should show constraints and failed feasibility checks.

**Every visual control should map to a documented data operation.**

Mark dependent results stale after input changes.

<!-- Source PDF page 126 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 21 | REACT, VITE AND TYPESCRIPT INTERFACE**

**TOPIC 21.5**

## 21.5 Reporting, accessibility and maintainability

Make research outputs usable beyond the browser

#### Reports

Export a PDF/CSV report containing case source, input modalities, model version, BTV rule, planning engine, constraints, DVH metrics, TCP assumptions and limitations. Include visual figures only when they are tied to the corresponding artefact IDs.

#### Accessibility

Use keyboard-accessible controls, readable contrast, clear units and non-colour-only status indicators. A low-ADC region should not be represented by colour alone; include a legend and numeric summary.

#### Maintainability

Keep components small, APIs typed, errors surfaced, and scientific calculations on the backend. Add automated tests for data contracts, job state and visualisation assumptions.

#### No fake data in conclusions

A development demo may use synthetic data or placeholders, but label it “synthetic demonstration”. Do not allow placeholder metrics to appear in a formal research report as measured results.

**Export reproducible experiment reports.**

Use explicit demo/synthetic labels for mock cases.

<!-- Source PDF page 127 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 22 | CORNERSTONE3D, VTK.JS AND VISUAL ANALYTICS**

**TOPIC 22.1**

## 22.1 Cornerstone3D as the primary MRI viewer

Multiplanar medical-image review in the browser

#### Role

Cornerstone3D is the primary web medical-imaging viewer. It supports volume viewports and multiplanar reconstruction so the researcher can inspect axial, sagittal and coronal MRI planes.

#### Features

The interface should support slice navigation, linked crosshairs, zoom, pan, window/level, image stack or volume selection, segmentation overlays and basic measurement tools where appropriate.

#### Integration

Use the official Cornerstone3D package ecosystem and follow the current React/Vite examples. Keep the viewer in a dedicated component with lifecycle-aware initialisation and cleanup.

#### Data source

The viewer should receive properly decoded volumes and associated geometry from the backend or a controlled local loader. Do not send raw array values inside ordinary API JSON responses.

**Use Cornerstone3D for clinical-image style inspection.**

Keep viewer lifecycle and event listeners isolated.

<!-- Source PDF page 128 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 22 | CORNERSTONE3D, VTK.JS AND VISUAL ANALYTICS**

**TOPIC 22.2**

## 22.2 Segmentation overlays and linked navigation

Display model outputs in the correct space

#### Overlay

Render the tumour mask and BTV as separate overlay layers. Allow independent visibility and opacity control. Maintain a clear colour legend and label each region using the same class names as the model output.

#### Linked crosshair

A crosshair selected in one orthogonal view should update the corresponding slices in other views using physical coordinates. Do not synchronise only by slice index when volumes have different spacing or orientation.

#### Probability map

If probability outputs are retained, display them as an optional heatmap and distinguish them from the final hard segmentation. Probability maps should not be described as biological certainty.

#### Review state

A user correction should be saved as a new mask version. The viewer should identify whether an overlay is original, AI-predicted or expert-edited.

**Use physical coordinates for synchronised views.**

Distinguish raw prediction from edited reference.

<!-- Source PDF page 129 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 22 | CORNERSTONE3D, VTK.JS AND VISUAL ANALYTICS**

**TOPIC 22.3**

## 22.3 VTK.js for 3D volume and surface rendering

Complement the MRI viewer with scientific visualisation

#### Role

VTK.js supports web-based scientific visualisation, including image data, volume rendering, transfer functions and surface representations. It is useful for the 3D tumour, BTV and dose visualisation components.

#### Tumour surface

A segmentation labelmap can be converted into a surface mesh using a documented extraction method. Smooth only if justified; aggressive smoothing can alter volume and boundaries.

#### Dose volume

A dose grid can be rendered with a transfer function or isodose surfaces. The legend must reflect dose in Gy and the dose reference/fractionation. Do not use a generic heatmap scale without physical units.

#### Performance

Large volumes can be expensive to render in the browser. Use appropriate downsampling for display only, keep full-resolution source data on the backend and avoid confusing visual decimation with scientific resampling.

**Keep display mesh separate from original voxel mask.**

Include dose scale and units in every 3D dose view.

<!-- Source PDF page 130 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 22 | CORNERSTONE3D, VTK.JS AND VISUAL ANALYTICS**

**TOPIC 22.4**

## 22.4 Plotly.js and quantitative charts

Make comparisons inspectable and exportable

#### DVH plot

Plot cumulative dose-volume histograms for PTV/GTV/BTV and OAR structures. The x-axis is dose in Gy; the y-axis is volume percentage or absolute volume, clearly labelled. Reference and boost plans should use consistent axes.

#### ADC histogram

Display the ADC distribution inside the tumour mask and mark the selected percentile threshold or K-means cluster centroids. Show the number of voxels and units used.

#### Metric comparisons

Use paired tables or dot plots for D95, D98, Dmean, OAR maximum/mean dose, conformity and modelled TCP. Include units and whether metrics are per-patient or cohort summaries.

#### Interaction

Hover information should show structure, plan, metric and exact value. Export underlying data as CSV/JSON so plots are not the only record of results.

**Label cumulative versus differential DVH.**

Use the same axis range for paired plan plots.

<!-- Source PDF page 131 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 22 | CORNERSTONE3D, VTK.JS AND VISUAL ANALYTICS**

**TOPIC 22.5**

## 22.5 Visualisation quality and accessibility

Prevent misleading graphics

#### Colour semantics

Use consistent colours for tumour classes, candidate BTV, normal tissue and dose levels. Provide labels and numeric values so meaning is not dependent on colour perception.

#### Projection

A 3D view may hide internal regions or overlap critical structures. Always provide 2D orthogonal views and the ability to inspect the actual voxel mask.

#### Scale

Display physical dimensions, voxel spacing and orientation. Use accurate aspect ratio; do not stretch a volume to fill a viewport without indicating that it is a display transformation.

#### Warnings

Highlight missing modality, uncertain registration, uncalibrated ADC, synthetic planning scenario and constraint violations. A polished view must not conceal uncertainty or data-quality failures.

**2D slices remain the primary inspection route.**

Every visual should be traceable to a data artefact.

<!-- Source PDF page 132 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 23 | RADIOTHERAPY ENGINE INTEGRATION: MATRAD AND SLICERRT**

**TOPIC 23.1**

## 23.1 matRad as a research planning engine

A separate MATLAB-based calculation and optimisation system

#### Role

matRad is an open-source research and educational radiotherapy treatment-planning system written in MATLAB. Its documentation describes intensity-modulated photon and particle therapy planning and includes dose calculation, fluence optimisation, sequencing and plan analysis [R23].

#### Not a Python library

The React/FastAPI application cannot import matRad as if it were a Python module. Integration requires a controlled MATLAB execution environment or another documented adapter, with defined inputs and outputs.

#### Planning tasks

The engine can provide a research planning workflow: load anatomy and structures, configure radiation mode and beam geometry, calculate dose, optimise objectives and produce dose/DVH results. The exact supported inputs and export path should be tested with the selected version.

#### Boundary

matRad is a research tool and is not automatically a clinically commissioned TPS. The prototype must not label its output as clinically approved treatment.

**Use an adapter process for MATLAB execution.**

Pin and report the matRad release.

<!-- Source PDF page 133 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 23 | RADIOTHERAPY ENGINE INTEGRATION: MATRAD AND SLICERRT**

**TOPIC 23.2**

## 23.2 SlicerRT and 3D Slicer

DICOM-RT import, display and analysis

#### Role

SlicerRT is a 3D Slicer extension for radiotherapy research workflows. It supports DICOM-RT structures and dose visualisation/analysis, including dose-volume histogram calculation. It is not interchangeable with matRad.

#### Dose volume histogram

The SlicerRT DVH module computes and displays DVH curves from a dose volume and structure set and can report volume and dose metrics [R24].

#### Use in AI-LATS

Use SlicerRT for inspecting imported RTDOSE/RTSTRUCT and validating geometry or comparing dose artefacts. It may also support planning modules depending on installed extensions, but do not assume it replaces a commissioned commercial TPS.

#### Integration

A practical first workflow may export BTV and dose files, open them in 3D Slicer/SlicerRT for independent visual review, then import summary metrics back into the AI-LATS experiment record.

**SlicerRT is a separate 3D Slicer extension.**

Verify all module availability and versions locally.

<!-- Source PDF page 134 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 23 | RADIOTHERAPY ENGINE INTEGRATION: MATRAD AND SLICERRT**

**TOPIC 23.3**

## 23.3 Required radiotherapy input contract

What an actual dose calculation needs

#### Anatomy

For photon dose calculation, the planning system needs CT geometry and an appropriate density/electron-density representation, or another validated material model. MRI/ADC alone is insufficient for a standard CT-based photon dose calculation.

#### Structures

The planning system needs target structures and OAR contours in a compatible coordinate frame. Structure semantics, contouring source and margins must be documented.

#### Beam and machine data

Dose computation needs a beam model and delivery parameters appropriate to the selected machine/technique. Beam geometry, energy, fluence/control points and calibration information affect dose.

#### Prescription and fractionation

The scenario must specify dose, fractions and objective/constraint values. The prototype UI should use experimental settings and prevent an example from being mistaken for a clinical prescription.

#### Output

The engine should return a 3D dose grid, plan metadata, structure-specific DVH and optimiser logs. The result must include dose units and geometry.

**A coloured overlay without beam/CT physics is not a calculated RT plan.**

Validate dose grid scaling and coordinate alignment.

<!-- Source PDF page 135 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 23 | RADIOTHERAPY ENGINE INTEGRATION: MATRAD AND SLICERRT**

**TOPIC 23.4**

## 23.4 Adapter architecture and file interchange

Connect Python services to planning software safely

#### Adapter pattern

The FastAPI backend calls a radiotherapy adapter. The adapter creates an isolated working directory, writes validated input files, runs the external engine, checks exit status and output files, parses results and returns a structured result record.

#### Input package

Include CT, RT structures, BTV, prescription scenario, beam geometry, machine model identifier, objectives, constraints and a unique experiment ID. Hash inputs before execution.

#### Output package

Include dose grid, plan object if available, DVH data, plan-quality metrics, constraint status, engine version, logs and warnings. Do not mark the job complete if expected outputs are missing.

#### Reproducibility

The same inputs and software version should produce the same or explainably similar result. If the engine uses stochastic methods, record random seeds and uncertainty settings.

**Keep MATLAB workspaces isolated per job.**

Do not write to shared files from simultaneous plan runs.

<!-- Source PDF page 136 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 23 | RADIOTHERAPY ENGINE INTEGRATION: MATRAD AND SLICERRT**

**TOPIC 23.5**

## 23.5 Dose verification and limitations

Research calculations require independent checks

#### Engine validation

Use documented test cases, phantoms or known example plans to verify the dose engine. Compare selected results with a trusted reference or published benchmark where available.

#### Numerical checks

Inspect dose units, grid spacing, maximum and minimum values, energy conservation where applicable, and consistency between the dose grid and structures.

#### Plan quality assurance

A research plan calculation is not equivalent to patient-specific delivery QA. Clinical QA includes additional measurement and commissioning procedures outside the initial prototype.

#### Conclusion

Report the dose engine, version, calculation algorithm, grid resolution, beam model, optimisation settings and verification status. Use the phrase “research-planning simulation” unless clinical commissioning has been performed.

**Never claim clinical deliverability from a software screenshot alone.**

Separate calculation verification from patient-specific delivery QA.

<!-- Source PDF page 137 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 24 | DVH, TCP AND NTCP CALCULATIONS**

**TOPIC 24.1**

## 24.1 DVH fundamentals

Summarise a three-dimensional dose distribution

#### Definition

A dose-volume histogram summarises how much of a structure receives at least a given dose. The cumulative DVH is commonly plotted as dose on the x-axis and volume receiving that dose or more on the y-axis.

#### Dose grid

A DVH is computed by sampling dose values within a structure mask. The dose grid and structure geometry must be aligned; interpolation and voxel inclusion rules affect the result.

#### Cumulative and differential

A cumulative DVH reports the fraction or volume receiving at least dose D. A differential DVH reports the volume within a dose bin. Clearly label which type is shown.

#### Project use

Use DVHs to compare reference and boost plans for whole tumour targets, BTV and normal structures. A single DVH is not sufficient to describe spatial location; pair it with dose overlays and structure review.

**State whether y-axis is percent or cubic centimetres.**

Use consistent dose binning for plan comparisons.

<!-- Source PDF page 138 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 24 | DVH, TCP AND NTCP CALCULATIONS**

**TOPIC 24.2**

## 24.2 Common DVH metrics

Read D98, D95, D50, D2, Dmean and Vx

#### Dx

D95 is the dose received by at least 95% of the specified structure; D98 is a near-minimum dose measure; D50 is the median dose; D2 is often used as a near-maximum metric. Confirm software conventions.

#### Dmean

Mean dose is the volume-weighted average dose in a structure. It can hide a small high-dose region, so it should not replace near-maximum metrics for sensitive OARs.

#### Vx

Vx is the structure volume receiving at least x Gy. It can be expressed as a percentage or absolute volume. The report must state which units are used.

#### Interpretation

For the candidate BTV, compare coverage and dose escalation. For OARs, use metrics relevant to the selected protocol and fractionation. Do not apply one universal threshold to all settings.

#### Summary table

| Metric | Interpretation |
| --- | --- |
| D98 | Dose received by at least 98% of volume |
| D95 | Dose received by at least 95% of volume |
| D50 | Median dose |
| D2 | Near-maximum dose metric |
| Dmean | Mean dose |
| Vx | Volume receiving at least x Gy |

<!-- Source PDF page 139 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 24 | DVH, TCP AND NTCP CALCULATIONS**

**TOPIC 24.3**

## 24.3 Comparing reference and boost plans

Use paired metrics and constraint status

#### Paired analysis

For each case, calculate metrics for both plans using the same structure set. Compute absolute and relative differences for target coverage, BTV coverage and OAR exposure.

#### Target trade-off

A boosted plan may improve BTV D95 while changing whole-target coverage or increasing high-dose volume. Report the full relevant metric set rather than one favourable endpoint.

#### Normal tissue

Report OAR doses and whether each predefined constraint passes. Include a summary of the limiting constraint and the closest OAR if the planned BTV is near sensitive anatomy.

#### Visual analysis

Display overlaid cumulative DVHs with consistent axis ranges and a table beside the chart. Provide a linked slice view to understand where the dose distribution changes spatially.

**Use per-case paired differences.**

Show both benefit and cost metrics.

<!-- Source PDF page 140 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 24 | DVH, TCP AND NTCP CALCULATIONS**

**TOPIC 24.4**

## 24.4 TCP computation and reporting

Turn dose into a transparent model estimate

#### Model inputs

A TCP model may need dose per fraction, number of fractions, radiosensitivity parameters, clonogen number or density, and spatial aggregation assumptions. ADC-derived cellularity may enter only through a published or explicitly justified relationship.

#### Implementation

Compute TCP for reference and boost plans under identical parameter assumptions. Store the formula, source, units and parameter version. The result page should include a link to the model settings.

#### Sensitivity analysis

Vary uncertain model parameters across a defensible range. Plot TCP change against alpha/beta, cell density or other parameters as appropriate. Avoid false precision from a single assumed value.

#### Language

The correct label is “model-estimated TCP”. It must not be called a measured response, cure probability or survival estimate unless the model has been validated for that specific endpoint and population.

**Use identical assumptions for both plans.**

Make the model and parameter provenance visible.

<!-- Source PDF page 141 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 24 | DVH, TCP AND NTCP CALCULATIONS**

**TOPIC 24.5**

## 24.5 NTCP and normal-tissue assessment

Keep safety at the centre of dose evaluation

#### Model selection

NTCP models are endpoint- and organ-specific. Do not calculate an NTCP number merely because the interface has a field for it. Select a model only when its parameters, endpoint, fractionation and population are appropriate.

#### Fallback

If a validated NTCP model is not available, report dose-volume metrics and protocol-based constraint pass/fail status without inventing an NTCP estimate.

#### Toxicity context

Machine-learning-guided dose escalation research has reported substantial radiation necrosis in a small prospective pilot, underscoring the need to assess normal tissue effects as well as tumour coverage [R6].

#### Safety panel

The interface should show OAR structures, dose metrics, constraints, status and any modelled complication estimate. A constraint violation should be visually prominent and should prevent the plan from being labelled feasible.

**No NTCP without a suitable parameterised model.**

Never hide an OAR constraint violation.

<!-- Source PDF page 142 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 25 | EXPERIMENTAL DESIGN AND STATISTICAL ANALYSIS**

**TOPIC 25.1**

## 25.1 Paired case-level comparisons

Use the patient as the independent unit

#### Paired design

Reference and boost plans are generated for the same patient anatomy, so the primary comparison is paired. Analyse case-level differences rather than treating every voxel as an independent observation.

#### Summary statistics

Report per-case values, mean and standard deviation or median and interquartile range depending on distributions. With a small cohort, show the individual data points rather than relying only on a summary bar.

#### Inference

A paired t-test may be used when assumptions are reasonable; a Wilcoxon signed-rank test may be more appropriate for some small or non-normal samples. The test should match the design and sample size.

#### Effect size

Report absolute differences and, where meaningful, relative differences with confidence intervals. A p-value alone does not indicate clinical importance or feasibility.

**Patient is the primary unit, not voxel.**

Show paired patient-level results.

<!-- Source PDF page 143 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 25 | EXPERIMENTAL DESIGN AND STATISTICAL ANALYSIS**

**TOPIC 25.2**

## 25.2 Segmentation performance statistics

Summarise across cases without hiding variation

#### Per-case metrics

Calculate Dice, HD95 and volume error for each case. Report the distribution across cases and relevant classes. The model may perform differently on small, irregular or poorly enhancing tumours.

#### Macro versus pooled

Macro-averaging gives each patient equal weight. Pooled voxel metrics give larger masks greater influence. State which method is used and consider both where appropriate.

#### Confidence intervals

Bootstrap at the patient level if confidence intervals are required. Do not bootstrap individual slices as if independent when they belong to the same patient.

#### Failure analysis

Review cases with low Dice, high HD95, missing sequences or severe artefacts. Identify systematic causes such as registration, class definitions or scanner variability.

**Report distribution, not just the cohort mean.**

Bootstrap by patient, not by voxel.

<!-- Source PDF page 144 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 25 | EXPERIMENTAL DESIGN AND STATISTICAL ANALYSIS**

**TOPIC 25.3**

## 25.3 Sensitivity analysis of ADC habitats

Test how the target changes when parameters change

#### Percentile sensitivity

Compare candidate BTVs generated by lower percentiles, for example Q10, Q20 and Q25. Report BTV volume, mean ADC, connected components and overlap between masks.

#### K-means sensitivity

Test different initialisation seeds, k values and feature definitions. If spatial features are added, report their scaling relative to ADC. A low-ADC centroid should be identified by sorting cluster means, not by assuming cluster index 0.

#### Preprocessing sensitivity

Evaluate the effect of ADC scaling, registration, interpolation and tumour-mask selection. These factors may influence the habitat more than model architecture.

#### Planning sensitivity

Test whether plan feasibility changes with BTV size, boost objective strength and constraint sets. Keep all scenarios labelled as exploratory and clinically supervised.

**Predefine primary habitat parameters.**

Report all tested parameter configurations.

<!-- Source PDF page 145 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 25 | EXPERIMENTAL DESIGN AND STATISTICAL ANALYSIS**

**TOPIC 25.4**

## 25.4 Radiobiological uncertainty

Do not report TCP as an exact fact

#### Parameter ranges

Identify literature sources for alpha, beta, alpha/beta, clonogen density and any ADC-to-cellularity conversion. If no suitable source exists for a parameter, treat it as an assumption and explore a range.

#### Model sensitivity

Calculate the difference in TCP for a set of plausible parameter combinations. A boost may increase TCP under some assumptions but have a smaller effect or different ranking under others.

#### Model comparison

If using more than one TCP framework, compare the formulas and assumptions transparently. Do not choose the model that produces the largest apparent improvement.

#### Reporting

Include a table of parameters, units, source and role. Show uncertainty in the result and state that TCP estimates have not been clinically validated for ORCI patients.

**Declare every radiobiological parameter.**

Use sensitivity analysis to expose uncertain assumptions.

<!-- Source PDF page 146 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 25 | EXPERIMENTAL DESIGN AND STATISTICAL ANALYSIS**

**TOPIC 25.5**

## 25.5 Bias, generalisation and external validation

Interpret performance in context

#### Dataset bias

Public datasets can overrepresent particular centres, scanners, tumour subtypes or acquisition protocols. Random splits within one collection may not measure performance at a new hospital.

#### Domain shift

Differences in contrast, resolution, diffusion b-values, ADC scaling and preprocessing can change model input distributions. External validation should test the intended transfer scenario.

#### Data leakage

Leakage can occur through patient overlap, repeated scans, preprocessing fitted to the full dataset, duplicate images or test-set tuning. Track patient IDs and all transformation fitting stages.

#### ORCI translation

A later ORCI validation should first measure input compatibility and image quality, then evaluate segmentation and registration, and only then examine planning use. Do not assume public-data performance transfers directly.

**Keep the external dataset independent.**

Do not use test data to tune preprocessing or thresholds.

<!-- Source PDF page 147 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 26 | IMPLEMENTATION ROADMAP, TESTING AND DELIVERABLES**

**TOPIC 26.1**

## 26.1 Milestone 1: frontend shell and MRI viewer

Start with one public case

#### Deliverable

Create the React + Vite + TypeScript shell, navigation, case context and a working Cornerstone3D MRI viewer. Load one public glioblastoma case with at least the intended anatomical sequences.

#### Viewer checks

Display axial, sagittal and coronal views. Verify slice navigation, orientation, spacing, zoom, pan and window/level. Test linked cursor behaviour using physical coordinates.

#### Data checks

Confirm the same case’s channels are correctly identified and co-registered. Show metadata such as dimensions, voxel spacing, modality and source collection.

#### Acceptance

The first milestone is complete when a researcher can select one case, inspect all available sequences and see an explicit data-readiness report. Do not start AI integration before image geometry is trustworthy.

**One valid case is more valuable than many unverified samples.**

Keep the viewer independent of the AI model.

<!-- Source PDF page 148 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 26 | IMPLEMENTATION ROADMAP, TESTING AND DELIVERABLES**

**TOPIC 26.2**

## 26.2 Milestone 2: MONAI segmentation and review

Connect the first model

#### Deliverable

Create the FastAPI endpoint and worker job for MONAI/nnU-Net V2 inference. Load a trained checkpoint, execute prediction and save the tumour labelmap with the original physical geometry.

#### Frontend

Add Run Segmentation, job status, model version, input channel list and segmentation overlay controls. Provide a visual review screen and an export of segmentation metrics.

#### Evaluation

Use a held-out patient-level test cohort with reference masks. Report class-wise Dice and HD95, along with case-level variation and failures.

#### Acceptance

The same input and model version should produce a reproducible output artefact, and the mask should overlay correctly in all three planes. A screenshot alone is not acceptance evidence.

**Do not use test labels during development.**

Keep predicted and reference masks separate.

<!-- Source PDF page 149 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 26 | IMPLEMENTATION ROADMAP, TESTING AND DELIVERABLES**

**TOPIC 26.3**

## 26.3 Milestone 3: ADC habitat and BTV

Connect quantitative diffusion analysis

#### Deliverable

Add ADC physical-unit conversion, within-mask histogram, relative thresholding and K-means habitat selection. Save low/intermediate/high habitat maps and an explicit candidate BTV.

#### Frontend

Show ADC distribution, threshold/centroids, volume and 3D habitat view. Allow the user to compare Q10/Q20/Q25 and K-means settings as separate experiments.

#### Quality gates

Check ADC scale factor, finite values, registration, tumour mask overlap, non-viable compartment exclusions where supported and 3D connected components.

#### Acceptance

A BTV must have a traceable rule, correct geometry, physical ADC statistics and a clear “candidate low-ADC habitat” label. It must not be called confirmed high-cellularity tissue.

**Preserve calibrated ADC independently of network normalisation.**

Store the habitat configuration with the BTV.

<!-- Source PDF page 150 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 26 | IMPLEMENTATION ROADMAP, TESTING AND DELIVERABLES**

**TOPIC 26.4**

## 26.4 Milestone 4: radiotherapy simulation and final report

Demonstrate Objective 2 with suitable planning data

#### Deliverable

Integrate a research planning engine through an adapter. Import appropriate CT, structures, beam data and dose references. Create a baseline and a BTV-boost scenario, then calculate and compare dose distributions.

#### Frontend

Show reference/modified plan views, dose legend, DVHs, target/OAR metrics, constraint status and model-estimated TCP where a supported model is implemented.

#### Validation

Verify dose grid geometry, units, calculation engine, beam model, optimiser objectives and outputs. Use independent inspection in 3D Slicer/SlicerRT where appropriate.

#### Final report

Document datasets, case counts, exclusions, model versions, segmentation performance, BTV parameters, planning settings, paired DVH differences, TCP assumptions, failure cases and limitations.

**A planning simulation requires proper physical inputs.**

Final output is a research feasibility report, not a clinical prescription.

<!-- Source PDF page 151 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 26 | IMPLEMENTATION ROADMAP, TESTING AND DELIVERABLES**

**TOPIC 26.5**

## 26.5 Testing strategy and acceptance matrix

Prove the prototype works as a system

#### Unit tests

Test ADC conversion, percentile extraction, cluster ordering, volume calculation, metric calculation, geometry transforms and DVH parsing independently.

#### Integration tests

Test upload to processing, segmentation job lifecycle, BTV creation, export/import into planning adapter and result retrieval. Use a small fixed test dataset with known expected outputs.

#### Visual regression

Keep reference screenshots for key viewer states and DVH comparisons. Check that overlays, labels, legends and units remain correct after frontend changes.

#### Failure tests

Test missing ADC, mismatched geometry, invalid scale, corrupted volume, worker crash, GPU out-of-memory, missing RTSTRUCT and infeasible planning objectives. The system must report failure clearly.

#### Acceptance

A module is ready when its scientific output is reproducible, correctly registered, inspectable, and linked to an experiment record.

#### Summary table

| Test area | Minimum acceptance |
| --- | --- |
| Geometry | Aligned masks and volumes in physical coordinates |
| AI | Held-out patient metrics and versioned checkpoint |
| ADC | Correct units and documented threshold/cluster |
| Planning | Verified dose grid, objectives and OAR report |
| Platform | Traceable jobs, artefacts and reproducible reports |

<!-- Source PDF page 152 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 27 | ETHICS, LIMITATIONS AND FUTURE TRANSLATION**

**TOPIC 27.1**

## 27.1 Data ethics and governance

Public prototypes still require responsible handling

#### Public data

Follow the collection’s license and data-use policy. Some datasets have controlled access because source images may contain facially identifiable information. Do not upload restricted data to public code repositories or third-party services.

#### Local data

ORCI patient data require institutional permission, ethical review and an agreed data-protection process before access or use. Remove direct identifiers and inspect DICOM headers and derived exports for hidden identifiers.

#### Data minimisation

Store only what is required for the approved experiment. Restrict access, keep audit logs and define retention/deletion procedures. Do not use patient data for unrelated model training without explicit governance.

#### Publication

Cite each dataset and follow attribution requirements. Do not share images or derived patient-level artefacts beyond the permitted terms.

**Respect dataset-specific controlled access.**

Do not assume de-identification is complete because filenames are pseudonymous.

<!-- Source PDF page 153 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 27 | ETHICS, LIMITATIONS AND FUTURE TRANSLATION**

**TOPIC 27.2**

## 27.2 Clinical safety and intended use

Keep the research-only boundary visible

#### Intended use

AI-LATS is intended for research and simulation. Its outputs are candidate imaging targets and exploratory planning analyses. It is not intended to diagnose, prescribe or direct treatment.

#### Human oversight

Radiologists review imaging interpretation; radiation oncologists define clinical targets and OARs; medical physicists supervise dose calculation and plan evaluation. The prototype cannot replace these professional responsibilities.

#### Safety logic

An infeasible plan must be flagged. An uncalibrated ADC must not generate a candidate BTV. A spatially unregistered mask must not be exported as a planning structure. A model output without known provenance must not be presented as validated.

#### Clinical translation

Moving toward clinical use would require external validation, prospective evaluation, software quality management, security, risk management, commissioning, regulatory assessment and clinical governance beyond this prototype.

**Display research-only warning on every relevant screen and report.**

No autonomous treatment decision.

<!-- Source PDF page 154 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 27 | ETHICS, LIMITATIONS AND FUTURE TRANSLATION**

**TOPIC 27.3**

## 27.3 Scientific limitations

What the prototype cannot prove

#### Biomarker limitation

Low ADC is associated with cellularity in some settings but is not a unique cellularity marker. Low ADC alone cannot prove radioresistance, aggressiveness or treatment failure.

#### Reference limitation

Public tumour masks are not histological low-ADC ground truth. Expert-reviewed imaging masks validate imaging agreement, not cancer-cell counts.

#### Dataset limitation

Public data may not represent ORCI scanners, acquisition parameters, tumour populations or clinical planning workflows. Modality availability and quality differ across cases.

#### Model limitation

nnU-Net performance can be affected by domain shift, label definitions, registration and data leakage. A good Dice score does not establish biological validity.

#### Radiobiology limitation

TCP/NTCP outputs depend on model parameters and assumptions. They are exploratory estimates rather than patient outcome predictions.

**List limitations next to the conclusion, not only in an appendix.**

Do not generalise beyond the tested cohort.

<!-- Source PDF page 155 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 27 | ETHICS, LIMITATIONS AND FUTURE TRANSLATION**

**TOPIC 27.4**

## 27.4 Future work

A staged path beyond the prototype

#### Biological validation

Add spatially matched histology where available to evaluate whether candidate low-ADC habitats correspond to cell-density differences. This requires careful spatial mapping and expert pathology collaboration.

#### Model improvement

Evaluate multimodal models, missing-modality handling, uncertainty estimation, domain adaptation and external validation using separate institutions or scanner settings.

#### Planning improvement

Extend from contour-based SIB to voxel-based dose painting only after a robust BTV pipeline and planning adapter exist. Include robustness analysis and delivery QA in collaboration with medical physics teams.

#### Local translation

After public-data testing, seek ORCI approval for a local validation cohort. Evaluate sequence availability, ADC scale, image registration, segmentation performance and compatibility with the local treatment-planning workflow.

#### Clinical evidence

Any claim of improved tumour control or survival would require prospective clinical evaluation, not merely a simulation or retrospective plan comparison.

**Expand only when the prior stage has passed validation.**

Treat local and clinical validation as separate future projects.

<!-- Source PDF page 156 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**CHAPTER 27 | ETHICS, LIMITATIONS AND FUTURE TRANSLATION**

**TOPIC 27.5**

## 27.5 Final synthesis and defensible conclusion

What the project should be able to say

#### Scientific conclusion

The prototype investigates whether multiparametric MRI and calibrated ADC data can support automated tumour segmentation and reproducible identification of candidate low-ADC habitats in glioma.

#### Engineering conclusion

The platform demonstrates a traceable workflow from MRI import through MONAI inference, ADC habitat analysis, BTV creation and web-based visualisation using React/Vite, Cornerstone3D and VTK.js.

#### Medical physics conclusion

Where compatible planning CT, structures, beam data and a research dose engine are available, the platform compares reference and boost plans using DVH metrics, OAR constraints and exploratory radiobiological modelling.

#### Boundary

Results establish only the technical and dosimetric behaviour observed in the tested datasets and scenarios. They do not establish histological truth or clinical improvement.

#### Final statement

The contribution is an integrated, reproducible research prototype connecting MRI-derived tumour heterogeneity to simulated radiotherapy dose evaluation. Its value lies in transparent workflow integration, careful validation and explicit safety/uncertainty reporting.

**Final thesis**

Build an integrated research prototype that tests a biologically motivated planning hypothesis without claiming unproven clinical benefit.

<!-- Source PDF page 157 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**APPENDICES AND IMPLEMENTATION TEMPLATES**

**TOPIC A1**

## Appendix A. Case data dictionary and acceptance checklist

Minimum metadata required for an auditable case

#### Case identity

case_id: internal pseudonymous identifier. dataset_name and dataset_version: source collection and release. subject_id: original pseudonym from the public collection where permitted. timepoint: pre-treatment, post-treatment, follow-up or unknown. source_license: license/data-use policy reference.

#### Image metadata

For each volume store modality, series description, file path/artefact ID, format, shape, voxel spacing, orientation, affine or DICOM geometry, physical units, acquisition date/time where permitted, scanner/vendor if available, and checksum.

#### ADC fields

Store adc_present, adc_source, adc_unit, scale_factor, conversion_method, b_values if available, calibration_status, finite_voxel_fraction and QC result. A missing scale factor must be a blocking issue for quantitative percentile habitat analysis.

#### Radiotherapy fields

Store planning_ct_present, rtstruct_present, rtplan_present, rtdose_present, structure dictionary, prescription, fractions, machine/beam model, dose grid geometry, dose unit and plan timepoint.

#### Acceptance checklist

A case is ready for segmentation only when input channels and labels meet model requirements. It is ready for ADC analysis only when calibrated ADC and a spatially aligned tumour mask exist. It is ready for patient-specific planning only when CT/material model, structures, beam model and planning inputs are compatible.

#### Summary table

| Readiness | Minimum requirement |
| --- | --- |
| MRI segmentation | Valid aligned model channels + reference mask for evaluation |
| ADC BTV | Calibrated ADC + tumour domain + QC pass |
| Dose analysis | Compatible dose grid + structures + geometry |
| Re-optimisation | CT + beam model + planning structures + prescription scenario |

<!-- Source PDF page 158 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**APPENDICES AND IMPLEMENTATION TEMPLATES**

**TOPIC A2**

## Appendix B. API contracts and job lifecycle

Illustrative contracts for the React and FastAPI integration

#### Create analysis job

POST /api/v1/cases/{case_id}/segmentation accepts model_id, channel_selection and optional preprocessing_config. It returns HTTP 202 with job_id and status=queued. The job record also captures case_id, request timestamp and caller.

#### Job status

GET /api/v1/jobs/{job_id} returns status, stage, progress if known, created_at, started_at, completed_at, error_code and result_id. Progress should be omitted if the worker cannot estimate it reliably.

#### ADC analysis request

POST /api/v1/cases/{case_id}/adc-analysis accepts segmentation_id, adc_volume_id, method (percentile or kmeans), percentile or k, optional exclusions and software version. The response identifies the resulting habitat and BTV artefacts.

#### Dose simulation request

POST /api/v1/cases/{case_id}/dose-simulation references CT, RT structures, BTV, beam model, prescription scenario, optimiser objectives and constraints. The backend validates the full input contract before queuing the job.

#### Job states

queued → running → completed or failed; cancellation may be supported. Outputs become immutable artefacts. If a parent segmentation or BTV changes, downstream plan results remain linked to their original versions and are marked stale for the new branch.

#### Summary table

| Response property | Meaning |
| --- | --- |
| job_id | Stable job identifier |
| status | queued/running/completed/failed/cancelled |
| stage | Current computational stage |
| result_id | Completed result record |
| error_code | Structured failure reason |

<!-- Source PDF page 159 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**APPENDICES AND IMPLEMENTATION TEMPLATES**

**TOPIC A3**

## Appendix C. Experiment record and reproducibility template

Capture enough detail to reproduce each result

#### Study identity

Experiment ID, case ID, dataset and version, study date, operator/reviewer, module, objective and short description. Record whether the case is synthetic, public, controlled-access or local institutional data.

#### AI record

MONAI version, PyTorch version, CUDA version, model architecture, checkpoint hash, channel list, preprocessing configuration, dataset split, random seed, inference settings and output mask ID.

#### ADC record

ADC source and scale factor, units, tumour domain, habitat algorithm, percentile or k, cluster initialisation, exclusion rules, connected-component filtering and final BTV ID.

#### Planning record

Planning engine/version, CT ID, structure-set ID, BTV ID, beam model, technique, dose grid spacing, reference prescription, boost scenario, objective weights, constraints and optimisation log.

#### Results

Segmentation metrics, BTV volume and ADC summary, DVH metrics, constraint status, TCP model and parameters, uncertainty analysis, visual artefact IDs, failures, interpretation and limitations.

#### Reproducibility rule

A result report should be sufficient for a second researcher to identify the exact inputs and settings. Store both a human-readable PDF report and machine-readable JSON manifest.

**Record all parameter values, not just the final result.**

Keep file checksums and software versions.

<!-- Source PDF page 160 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**APPENDICES AND IMPLEMENTATION TEMPLATES**

**TOPIC A4**

## Appendix D. Acceptance tests, glossary and presentation checklist

Final review before supervisor demonstration

#### System acceptance

MRI loads in correct orientation; linked views follow physical coordinates; tumour masks align; ADC scaling is correct; BTV is traceable; jobs return status; dose maps use correct units and geometry; DVH curves match exported data; the report identifies assumptions and limitations.

#### Scientific acceptance

A public dataset is correctly cited; train/test split is patient-level; reference label semantics are known; BTV rules are predeclared; segmentation metrics match the reference standard; dose comparison uses paired inputs; model TCP is labelled exploratory; no unsupported biological claims appear.

#### Glossary

ADC: apparent diffusion coefficient. BTV: biological target volume. DWI: diffusion-weighted imaging. DVH: dose-volume histogram. GTV: gross tumour volume. CTV: clinical target volume. PTV: planning target volume. OAR: organ at risk. SIB: simultaneous integrated boost. TCP: tumour control probability. NTCP: normal tissue complication probability.

#### Demonstration sequence

Select a public case; inspect sequence availability; show geometry; run the AI model; inspect mask and metrics; run ADC habitat extraction; review candidate BTV; open compatible planning case; compare reference and boost scenarios; inspect DVH/OAR status; show TCP assumptions; export experiment report.

#### Presentation rule

State what was built, what was tested, what was simulated, what remains unvalidated and what would require ORCI approval. Do not imply that a web interface is a clinical treatment system.

**Demonstration standard**

Show inputs, transformations, outputs, metrics, caveats and reproducibility. Do not rely on screenshots alone.

<!-- Source PDF page 161 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**REFERENCES AND TECHNICAL SOURCES**

**REFERENCES**

## References I: scientific studies and model foundations

Bibliographic sources supporting the scientific and implementation sections.

**R1**

Orlandi M, Botti A, Sghedoni R, et al. Feasibility of voxel-based Dose Painting for recurrent Glioblastoma guided by ADC values of Diffusion-Weighted MR imaging. Physica Medica. 2016;32(12):1651-1658. doi:10.1016/j.ejmp.2016.11.106. https://pubmed.ncbi.nlm.nih.gov/27989415/

**R2**

Pang Y, Kosmin M, Li Z, et al. Isotoxic dose escalated radiotherapy for glioblastoma based on diffusion-weighted MRI and tumor control probability - an in-silico study. British Journal of Radiology. 2023;96(1146):20220384. doi:10.1259/bjr.20220384. https://pmc.ncbi.nlm.nih.gov/articles/PMC10230387/

**R3**

Botti A, Sghedoni R, Orlandi M, et al. A Pipeline for MRI-Guided dose painting by number radiation Therapy: GLIORAD - a phase I-II clinical trial in recurrent glioblastoma. Physica Medica. 2026;145:105773. doi:10.1016/j.ejmp.2026.105773. https://pubmed.ncbi.nlm.nih.gov/41903279/

**R4**

Chang PD, Malone HR, Bowden SG, et al. A Multiparametric Model for Mapping Cellularity in Glioblastoma Using Radiographically Localized Biopsies. AJNR American Journal of Neuroradiology. 2017;38(5):890-898. doi:10.3174/ajnr.A5112. https://pmc.ncbi.nlm.nih.gov/articles/PMC7960397/

**R5**

Nocera G, Sanvito F, Yao J, et al. Independent histological validation of MR-derived radio-pathomic maps of tumor cell density using image-guided biopsies in human brain tumors. Journal of Neuro-Oncology. 2025;175:111-122. doi:10.1007/s11060-025-05105-x. https://link.springer.com/article/10.1007/s11060-025-05105-x

**R6**

Akbari H, et al. Personalized machine learning-guided radiation dose escalation in newly diagnosed glioblastoma: prospective pilot study. Nature Communications. 2026;17:6413. doi:10.1038/s41467-026-72545-y. https://www.nature.com/articles/s41467-026-72545-y

**R7**

Randomized phase III trial of metabolic imaging-guided dose escalation of radio-chemotherapy in patients with newly diagnosed glioblastoma (SPECTRO-GLIO trial). PubMed PMID:37417948. MRSI-guided, not ADC-guided, boost trial. https://pubmed.ncbi.nlm.nih.gov/37417948/

**R8**

Isensee F, Jaeger PF, Kohl SAA, Petersen J, Maier-Hein KH. nnU-Net: a self-configuring method for deep learning-based biomedical image segmentation. Nature Methods. 2021;18:203-211. doi:10.1038/s41592-020-01008-z. https://www.nature.com/articles/s41592-020-01008-z

<!-- Source PDF page 162 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**REFERENCES AND TECHNICAL SOURCES**

**REFERENCES**

## References II: datasets and AI framework

Bibliographic sources supporting the scientific and implementation sections.

**R9**

MONAI Consortium. monai 1.6.2 release on PyPI. Released 18 November 2026. Python requirement and package metadata. https://pypi.org/project/monai/1.6.2/

**R10**

Project MONAI. MONAI 1.6.2 Applications documentation: nnUNetV2Runner. Documents the MONAI interface to nnU-Net V2 and dependency requirements. https://monai.readthedocs.io/en/latest/apps.html

**R11**

Project MONAI. MONAI GitHub CHANGELOG. Version-specific release notes for 1.6.2. https://github.com/Project-MONAI/MONAI/blob/dev/CHANGELOG.md

**R12**

Cornerstone. Cornerstone3D documentation. Volumetric medical-image viewing, viewports, segmentation and tools. https://www.cornerstonejs.org/docs/getting-started/overview/

**R13**

Kitware. VTK.js documentation. Web-based scientific visualisation and volume rendering. https://kitware.github.io/vtk-js/docs/

**R14**

The Cancer Imaging Archive. UCSF-PDGM collection. 495 diffuse-glioma subjects; collection update 9 November 2026 added per-exam ADC scale factors and corrected diffusion orientation metadata. Dataset DOI:10.7937/tcia.bdgf-8v37. https://www.cancerimagingarchive.net/collection/ucsf-pdgm/

**R15**

Moreau N, Leclercq A, Desmonts A, et al. Pre and post treatment MRI and radiotherapy plans of patients with glioblastoma: the CFB-GBM cohort. The Cancer Imaging Archive. Version 4, 2026. DOI:10.7937/v9pn-2f72. https://www.cancerimagingarchive.net/collection/cfb-gbm/

**R16**

Burdenko Glioblastoma Progression Dataset. The Cancer Imaging Archive. 180 primary glioblastoma cases; CT, MR, RTPLAN, RTDOSE and RTSTRUCT. DOI:10.7937/E1QP-D183. Controlled access applies to some data. https://www.cancerimagingarchive.net/collection/burdenko-gbm-progression/

<!-- Source PDF page 163 -->

**AI-LATS RESEARCH & PROTOTYPE HANDBOOK**

**REFERENCES AND TECHNICAL SOURCES**

**REFERENCES**

## References III: web platform and radiotherapy software

Bibliographic sources supporting the scientific and implementation sections.

**R17**

QIN-GBM Treatment Response. The Cancer Imaging Archive. Repeat imaging collection for glioblastoma treatment response and advanced MRI repeatability. https://www.cancerimagingarchive.net/collection/qin-gbm-treatment-response/

**R18**

DICOM Standards Committee. Digital Imaging and Communications in Medicine (DICOM), PS3.3 Information Object Definitions; image plane geometry and radiotherapy object specifications. https://www.dicomstandard.org/current

**R19**

FastAPI. Background Tasks documentation. Notes that heavy computation may benefit from a separate worker/queue system such as Celery. https://fastapi.tiangolo.com/tutorial/background-tasks/

**R20**

MIC-DKFZ. nnU-Net V2 dataset and input format reference. DatasetXXX_Name structure, imagesTr, labelsTr, imagesTs and dataset.json. https://github.com/MIC-DKFZ/nnUNet/blob/master/documentation/reference/dataset-format.md

**R21**

Project MONAI. MONAI metrics documentation: Dice, Hausdorff distance and surface-distance metrics. https://monai.readthedocs.io/en/latest/metrics.html

**R22**

Mongan J, Moy L, Kahn CE Jr. Checklist for Artificial Intelligence in Medical Imaging (CLAIM): 2024 Update. Radiology: Artificial Intelligence. 2024;6(4):e240300. doi:10.1148/ryai.240300. https://pubs.rsna.org/doi/10.1148/ryai.240300

**R23**

Krayenbuehl J, et al. matRad documentation, version 3.2.3. Open-source research and educational treatment-planning system written in MATLAB; includes dose calculation, optimisation and plan analysis. https://matrad.readthedocs.io/en/latest/

**R24**

SlicerRT project. Dose Volume Histogram module documentation. Computes and displays DVH curves and dose/volume metrics from dose volumes and structures. https://github.com/SlicerRt/SlicerRT/blob/master/Docs/user_guide/modules/DoseVolumeHistogram.md
