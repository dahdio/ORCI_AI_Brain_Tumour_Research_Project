**Here is your complete, frozen \*\*10-Phase AI-LATS Development Playbook (Rev 2.1.1)\*\* — aligned with your confirmed hardware (\*\*Windows 11 Pro · i5-10210U · 16 GB RAM · Intel UHD · zero VMs/Docker/WSL2/Hyper-V\*\*), \*\*Native PostgreSQL 16\*\*, running \*\*Memurai Developer 4.3.2\*\* (`redis-py` + Redis Streams + PostgreSQL transactional outbox), \*\*Google Drive (5 TB)\*\* persistent archive, \*\*Google Colab (Google AI Pro)\*\* GPU/CPU compute, \*\*GNU Octave + `matRad v3.2.3`\*\*, and all \*\*12 draw.io diagrams\*\* in `Docs/Essential diagrams/`. No code is written.**



**---**



**### Phase 1 — Environment Verification, Protocol Lock, ADRs \& Core Blueprint Diagrams**

**\*\*Objective:\*\* Close all remaining environment/hardware unknowns and freeze the scientific \& architectural baseline before writing application code.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Disk \& Dependency Placement Check:\*\* Check `C:` vs `F:` free space (`F:` has \~4.8 GB free). Place PostgreSQL 16 `PGDATA`, Python virtualenvs, bounded viewing cache, and `node\_modules` strategy cleanly (avoid filling `F:`).**

&#x20; **2. \*\*Memurai 4.3.2 Verification:\*\* Verify `SET`/`GET`/`DEL` and Redis Streams commands (`XADD`, `XGROUP CREATE`, `XREADGROUP`, `XACK`, `XPENDING`, `XAUTOCLAIM`) against your running `localhost:6379` service.**

&#x20; **3. \*\*Native PostgreSQL 16 Setup:\*\* Install PostgreSQL 16 natively on Windows (`PGDATA` on `C:`, never on `F:` or Google Drive), create `ailats\_dev` database \& role, confirm `psql` connectivity.**

&#x20; **4. \*\*Colab Runtime Verification (Google AI Pro):\*\***

&#x20;    **- \*Colab CPU:\* Verify `lsb\_release -a`, `octave --version`, clone `https://github.com/e0404/matRad.git` (`--branch v3.2.3`), and run the official `matRad\_example2\_photons.m` TG119 photon dose-influence + IPOPT optimization workflow. (Keep MATLAB strictly as fallback if Octave/IPOPT fails.)**

&#x20;    **- \*Colab GPU:\* Verify `!nvidia-smi`, `!df -h /content`, `!free -h`, PyTorch CUDA, `monai==1.6.2`, and pin an \*\*exact\*\* tested `nnunetv2` version.**

&#x20; **5. \*\*Scientific Protocol \& Governance Lock:\*\* Finalize adult GBM pathology inclusion rules for UCSF-PDGM, CFB-GBM patient-level availability matrix spec, Burdenko controlled-access check (parallel), and approved terminology (\*"candidate low-ADC region"\*, \*"imaging-derived BTV"\*, \*"model-estimated TCP"\*).**

&#x20; **6. \*\*Create Repo Skeleton \& ADRs (`AI-LATS/`):\*\* Establish modular monorepo folders and write \*\*ADR-001 through ADR-005\*\*.**

**- \*\*Diagrams (`Docs/Essential diagrams/`):\*\* Draft \*\*Diagram 01\*\* (Research Conceptual Framework), \*\*Diagram 02\*\* (System Architecture: Local Worker + Colab Batch Runner + Postgres + Memurai + Drive), and \*\*Diagram 11\*\* (Experimental Design: E01–E03 + conditional E04a/E04b + TG119 gate).**

**- \*\*Exit Gate:\*\* `C:` space confirmed, Postgres 16 + Memurai Streams verified, Colab GPU \& Colab CPU Octave/`matRad v3.2.3` TG119 verified, ADRs 001–005 locked, Diagrams 01/02/11 reviewed.**



**---**



**### Phase 2 — PostgreSQL 16 Schema, Transactional Outbox, Memurai Worker \& Colab Manifest Bridge**

**\*\*Objective:\*\* Build the durable metadata/provenance engine and dual-execution orchestration backbone before ingesting imaging data.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*PostgreSQL 16 Schema \& Alembic Migrations (`database/`):\*\***

&#x20;    **- Implement core tables: `datasets` (with full governance columns: `access\_tier`, `license\_id`, `usage\_policy\_url`, `policy\_version`, `cloud\_export\_allowed`, `allowed\_compute\_locations`, `redistribution\_allowed`, `approval\_reference`), `subjects`, `cases` (with 5 explicit readiness flags: `segmentation\_ready`, `adc\_ready`, `dose\_inspection\_ready`, `rt\_reopt\_ready`, `clinical\_plan\_reconstruction\_ready`), `imaging\_series`, `image\_files`, `adc\_calibrations`, `model\_versions`, `segmentations`, `segmentation\_runs`, `adc\_analyses`, `habitat\_results`, `btv\_results`, `rt\_studies`, `rt\_plans`, `dose\_results`, `experiments`, `evaluation\_results`, `jobs`, `job\_outbox`, `artifacts`, and `artifact\_lineage`.**

&#x20;    **- Enforce \*\*global vs. case-scoped artifact separation\*\*: case-scoped artifacts carry `UNIQUE (case\_id, id)` referenced by \*\*composite FKs `(case\_id, artifact\_id)`\*\* (and composite junction tables) to make cross-case contamination structurally impossible.**

&#x20;    **- Store logical Drive references (`storage\_provider`, `storage\_key`, `external\_file\_id`, `sha256`) with application-level immutability; zero medical binaries in Postgres.**

&#x20; **2. \*\*Shared Python Core (`packages/python/ailats\_core/`):\*\* Domain models, Pydantic v2 contracts, geometry assertions, Google Drive API storage client (OAuth credentials outside Git/Drive), and canonical manifest packager.**

&#x20; **3. \*\*FastAPI Modular Monolith (`services/api/`):\*\* `/api/v1/health`, `/datasets`, `/cases`, `/jobs`, `/jobs/{id}/export-manifest`, `/jobs/{id}/import-result`, `/artifacts`. Generate TypeScript types from OpenAPI.**

&#x20; **4. \*\*Local Windows Worker (`services/worker/`):\*\* Custom lightweight Python worker using `redis-py` + \*\*Memurai Redis Streams\*\* + \*\*PostgreSQL transactional outbox\*\* with job leases/heartbeats, idempotent execution, outbox reconciliation after Memurai restart, retry limits, and terminal failure states.**

&#x20; **5. \*\*Authenticated Colab Manifest Exchange:\*\* Canonical `job\_manifest.json` / `result\_manifest.json` with `manifest\_schema\_version`, `job\_id`, `idempotency\_key`, `attempt\_number`, input/output `sha256`, `config\_hash`, `compute\_environment\_jsonb`, and signed authentication (`hmac\_key\_id`/`hmac\_signature` or Ed25519; secrets in Windows env \& Colab Secrets only). Enforce `cloud\_export\_allowed` server-side.**

**- \*\*Diagrams:\*\* Draft \*\*Diagram 09\*\* (PostgreSQL ERD with crow's-foot notation, global vs. case-scoped FKs, `artifact\_lineage`, `job\_outbox`) and \*\*Diagram 10\*\* (Dual-Flow Sequence Diagram: Local Outbox/Memurai Worker + Colab Manifest Exchange + Drive/Cache).**

**- \*\*Exit Gate:\*\* Both a local Redis Streams job (including crash/reconcile test) and a dummy Colab manifest export → execute → signed/idempotent import roundtrip pass end-to-end in PostgreSQL.**



**---**



**### Phase 3 — TCIA 10-Case Pilot, Modality Matrix, Source Adapters, Preprocessing \& Dual-ADC Calibration**

**\*\*Objective:\*\* Ingest, verify, calibrate, and empirically size public datasets without ever allowing misaligned or uncalibrated data downstream.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*10-Case UCSF-PDGM Pilot \& Empirical Sizing:\*\* Stage 10 cases into Google Drive (`AI-LATS/datasets/UCSF-PDGM/`) along with the official pathology metadata and Nov 9, 2026 per-exam ADC scale-factor table. Measure exact GB/case across raw, processed, calibrated ADC, `nnUNet\_preprocessed`, and checkpoints to forecast total Drive \& Colab VM needs.**

&#x20; **2. \*\*Adult GBM Cohort Filtering:\*\* Filter UCSF-PDGM (495 diffuse gliomas, WHO grades 2–4) using verified diagnosis/pathology metadata; record every exclusion reason in PostgreSQL for the CLAIM cohort flow diagram.**

&#x20; **3. \*\*CFB-GBM v4 Patient-Level Availability Matrix:\*\* Parse CFB-GBM availability spreadsheets first to compute the exact baseline T0 patient-level intersection and assign per-case `dose\_inspection\_ready`, `rt\_reopt\_ready`, and `clinical\_plan\_reconstruction\_ready` flags before pulling bulk volumes.**

&#x20; **4. \*\*Separate Source-Format Adapters (`pipelines/`):\*\***

&#x20;    **- \*UCSF-PDGM NIfTI-direct adapter\* (reads supplied NIfTI directly; never assumes raw DICOM).**

&#x20;    **- \*DICOM-source adapter\* (for CFB-GBM / Burdenko DICOM + DICOM-RT, recording converter version \& commands).**

&#x20; **5. \*\*Geometry, Registration \& Dual-ADC Calibration:\*\* Verify RAS/LPS orientation, spacing, and 4×4 affines; intra-subject co-registration (linear/B-spline for intensities, \*\*nearest-neighbour only\*\* for discrete masks); apply per-exam ADC scale factors once to produce immutable `adc\_calibrated\_mm2s` (finite-voxel \& physical-range verified), kept strictly separate from any normalized ML copy.**

&#x20; **6. \*\*QC Gate \& Synthetic Geometric Phantom:\*\* Route failed cases to PostgreSQL QC exclusion logs (never zero-fill missing channels); build one asymmetric 3D phantom NIfTI + mask for Phase 4 orientation testing.**

**- \*\*Diagram:\*\* Draft \*\*Diagram 03\*\* (Medical Imaging Data Acquisition \& Preprocessing Workflow with compatibility diamond, NIfTI vs. DICOM branches, dual-ADC split, and red QC rejection branch).**

**- \*\*Exit Gate:\*\* 10 UCSF-PDGM pilot cases + CFB-GBM availability matrix are in PostgreSQL, Drive/Colab storage forecast is logged, and automated affine/ADC-unit checks pass.**



**---**



**### Phase 4 — React Workstation Shell, Drive Artifact Streaming \& Cornerstone3D MPR Viewer (\*\*Milestone 1\*\*)**

**\*\*Objective:\*\* Deliver a fast, memory-safe, geometry-verified medical imaging workstation on your 16 GB Windows laptop.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*React + Vite + TypeScript + Tailwind Shell (`apps/web/`):\*\* Feature-oriented layout (`dashboard`, `cases`, `imaging`, `segmentation`, `adc-analysis`, `btv`, `radiotherapy`, `comparison`, `experiments`, `reports`), persistent \*\*Case Context Header\*\*, case readiness badges, honest `Unavailable` states (never fake zeros), and persistent \*\*"Research Prototype / In-Silico Simulation — Not for Clinical Treatment Decisions"\*\* banner.**

&#x20; **2. \*\*Authenticated FastAPI Artifact Retrieval Service:\*\* Fetches requested `artifact\_id` from Google Drive by `external\_file\_id` via Drive API, verifies `SHA-256`, stores in bounded local Windows LRU cache (on `C:`), and serves HTTP Range streams to the browser.**

&#x20; **3. \*\*Cornerstone3D Multiplanar Viewer (`viewers/`):\*\* Synchronized Axial/Sagittal/Coronal MPR viewports with physical-coordinate linked crosshairs, lazy-loaded sequence switching (`T1`, `T1ce`, `T2`, `FLAIR`, `Calibrated ADC`), window/level, zoom/pan/reset, reference mask overlay toggles, and strict WebGL texture disposal on unmount to protect 16 GB RAM. (Evaluate COOP/COEP header requirements carefully before enabling globally.)**

**- \*\*Diagram:\*\* Draft \*\*Diagram 12\*\* (Frontend Application Navigation / Module Map).**

**- \*\*Exit Gate (Milestone 1):\*\* Synthetic asymmetric phantom confirms zero L/R inversion across all 3 planes; real UCSF-PDGM pilot case loads smoothly from Drive through FastAPI cache into Cornerstone3D with aligned overlays.**



**---**



**### Phase 5 — Supervised AI Tumour Segmentation: MONAI 1.6.2, `nnU-Net V2` \& `SegResNet` (\*\*Milestone 2 / E01 \& E02\*\*)**

**\*\*Objective:\*\* Train, benchmark, and integrate reproducible 3D anatomical tumour segmentation using Colab GPU.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Leakage-Proof Patient-Level Splits \& `Dataset501\_Glioma`:\*\* Group strictly by `subject\_id`; freeze stratified train/val/test (or 5-fold CV + held-out test) in `experiments/splits/` and PostgreSQL. Prepare exact 4-channel inputs (`0000=T1`, `0001=T1ce`, `0002=T2`, `0003=FLAIR`); keep ADC outside baseline training.**

&#x20; **2. \*\*Colab Staging \& Training Strategy:\*\* Group NIfTI datasets into \*\*partitioned plain `.tar` archives\*\* on Google Drive → stage to `/content/work/` → verify SHA-256 → inspect runtime telemetry (`nvidia-smi`, `df -h /content`, `free -h`).**

&#x20; **3. \*\*10-Case Smoke Test → Frozen E01 \& E02 Runs:\*\***

&#x20;    **- Run short smoke training first to verify `monai.apps.nnunet.nnUNetV2Runner` (or direct pinned `nnunetv2` CLI if wrapper friction occurs), dynamic `.safetensors`/`.pth` checkpoint syncing, `--c` resume, and output-geometry roundtrip.**

&#x20;    **- Freeze trainer epoch budget strictly from pilot criteria (never from held-out test scores), then run \*\*E01 (`nnU-Net V2`)\*\* and \*\*E02 (`MONAI SegResNet`)\*\* on identical patient splits.**

&#x20;    **- Package checkpoints + configs + label dictionaries + Colab telemetry into PostgreSQL `model\_versions` \& Google Drive `checkpoints/`.**

&#x20; **4. \*\*Per-Class Evaluation \& UI Integration:\*\* Compute MONAI 1.6.2 physical-spacing metrics (`Dice`, `IoU`, `HD95` in mm, `Surface Dice`, `Sensitivity`, `Specificity`, `Volume Error`) per compartment (`WT`, `TC`, `ET`, `NCR/NET`, `ED`) plus compatible CFB-GBM domain-shift testing. Display predicted vs. reference masks in Cornerstone3D with versioned reviewer approval/edits.**

**- \*\*Diagram:\*\* Draft \*\*Diagram 04\*\* (AI Tumour Segmentation Architecture \& Workflow showing reference mask evaluation branch and parallel `SegResNet` comparison).**

**- \*\*Exit Gate (Milestone 2):\*\* Reproducible inference artifacts preserve exact source affine geometry, overlay accurately in Cornerstone3D, and log full E01 vs. E02 held-out metrics in PostgreSQL.**



**---**



**### Phase 6 — Quantitative ADC Habitat Analysis, Candidate BTV \& VTK.js 3D Views (\*\*Milestone 3 / E03\*\*)**

**\*\*Objective:\*\* Deliver the core quantitative-imaging method separating low-ADC habitat analysis from supervised anatomical segmentation.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Calibrated Intratumoral ADC Extraction (`ml/adc\_analysis/`):\*\* Server-side block if `calibration\_status != 'verified'` or affine mismatch exists. Support explicit analysis domains: \*\*`Whole Tumour (WT)`\*\*, \*\*`Tumour Core (TC = ET + NCR/NET)`\*\*, \*\*`Enhancing Tumour (ET)`\*\*, and necrosis-excluded core \*only\* where dataset labels explicitly separate necrosis from NET.**

&#x20; **2. \*\*Experiment E03 — Dual Habitat Comparison \& Sensitivity:\*\***

&#x20;    **- \*Method A:\* Relative percentile thresholding (`Q25` primary + `Q10`/`Q20` sensitivity sweep).**

&#x20;    **- \*Method B:\* 3-cluster K-means (fixed random seed, \*\*sorted by ascending centroid mean ADC\*\* → `H1` Low-ADC, `H2` Intermediate, `H3` High-ADC).**

&#x20;    **- Quantify spatial overlap (Dice/IoU), volume ($\\text{cm}^3$ \& %), centroid shifts, connected-component fragmentation, and optional QIN-GBM test-retest repeatability — explicitly reported as \*\*inter-method agreement, not histological validation\*\*.**

&#x20; **3. \*\*Candidate BTV Generation \& Spatial Validation (`ml/btv/`):\*\* Derive candidate BTV ($BTV = \\text{TumourMask} \\cap \\text{LowADCMask}$ or documented rule), preserve \*\*both pre-filter and post-filter masks/volumes\*\*, assert 100% spatial containment within tumour domain, and label everywhere as \*\*"Candidate Low-ADC Habitat / Imaging-Derived BTV"\*\*.**

&#x20; **4. \*\*Plotly.js \& VTK.js Workstation Integration:\*\* Interactive ADC histograms with threshold/centroid markers (+ CSV/JSON export), VTK.js 3D tumour + BTV surfaces using precomputed lightweight display meshes (separate from scientific voxel masks), and stale-downstream flags whenever habitat parameters change.**

**- \*\*Diagrams:\*\* Draft \*\*Diagram 05\*\* (ADC Habitat Identification Workflow) and \*\*Diagram 06\*\* (Candidate BTV Generation \& Validation).**

**- \*\*Exit Gate (Milestone 3):\*\* Analytical unit tests pass on synthetic arrays; real cases produce traceable Q25/K-means BTVs viewable in Cornerstone3D, Plotly.js, and VTK.js.**



**---**



**### Phase 7 — `matRad v3.2.3` Octave Adapter, MRI-CT Fusion \& 3-Entity E04 Planning (\*\*Milestone 4a / E04 Part 1\*\*)**

**\*\*Objective:\*\* Connect candidate BTVs to physics-based in-silico radiotherapy optimization with strict geometric and engine controls.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Representative Brain CT Computational Gate (Early in Phase 7):\*\* Test one real cropped brain CT (preserving full beam paths, body contour, targets, OARs, and transport margins) in Colab CPU Octave + `matRad v3.2.3` at an initial \*\*3 mm isotropic dose-grid baseline\*\* (plus finer-grid sensitivity check where feasible) to verify 32-bit Octave indexing and peak RAM before batch runs. (Trigger MATLAB fallback only if blocked.)**

&#x20; **2. \*\*MRI-to-CT Fusion \& BTV Transfer (`pipelines/registration/`, `export/`):\*\* Rigid MRI-to-CT registration with saved transform provenance; nearest-neighbour resampling of candidate BTV to CT grid; export DICOM RTSTRUCT for independent 3-plane verification in \*\*3D Slicer + SlicerRT\*\*.**

&#x20; **3. \*\*Validated Python-to-`.mat` Adapter (`radiotherapy/adapters/matrad/`):\*\* Python constructs validated `matRad` `.mat` (`ct`, `cst`) structures → Octave loads, validates dimensions/voxel indices/coordinates against native `matRad` examples, and executes isolated Colab batch runs via `job\_manifest.json` / `result\_manifest.json`.**

&#x20; **4. \*\*3-Entity E04a Design (Matched CFB-GBM Intersection):\*\***

&#x20;    **- \*Entity 1 — Clinical `RTDOSE` Reference:\* Retrospective alignment check \& descriptive analysis of original clinical dose received by the candidate BTV (separate from replanned comparison).**

&#x20;    **- \*Entity 2 — `Plan A` (`matRad` Conventional Reference):\* Fresh uniform anatomical PTV prescription + OAR constraints.**

&#x20;    **- \*Entity 3 — `Plan B` (`matRad` ADC-Guided SIB):\* Identical `matRad v3.2.3` CT, base structures, machine/beam model, dose grid, optimization budget, and OAR limits, adding \*only\* the experimental candidate BTV boost objective.**

&#x20; **5. \*\*E04b Optional OAR Stress-Test Track (Burdenko, If Access Approved):\*\* Kept strictly separate in PostgreSQL and thesis tables; uses a labelled synthetic BTV solely to test brainstem/chiasm/optic-nerve constraint handling and `infeasible\_oar\_violation` reporting.**

**- \*\*Diagram:\*\* Draft \*\*Diagram 07\*\* (Radiotherapy Simulation Workflow — two-branch Plan A vs. Plan B, hard input gate, labelled \*In-Silico Research Simulation\*).**

**- \*\*Exit Gate (Milestone 4a):\*\* Validated `.mat` structures run cleanly in Colab Octave/`matRad`, paired Plan A \& Plan B physical dose grids (Gy) import into PostgreSQL with verified SHA-256, and align accurately in 3D Slicer / SlicerRT.**



**---**



**### Phase 8 — DVH, OAR Constraints, Sensitivity-Bounded TCP \& Comparative Analytics (\*\*Milestone 4b / E04 Part 2\*\*)**

**\*\*Objective:\*\* Quantify paired dosimetric and radiobiological trade-offs transparently without concealing toxicity or model uncertainty.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Dosimetric Evaluation Engine (`radiotherapy/dvh/`, `dose\_analysis/`):\*\* Compute cumulative \& differential DVHs with locked binning across Plan A and Plan B (`PTV`/`BTV` `D98`, `D95`, `D50`, `Dmean`, `D2`, CI, HI, dose-gradient spill; Normal Brain `Dmean`/`Vx` with explicit `%` vs `cm³`; Brainstem, Optic Chiasm, Optic Nerves `Dmax`/`D0.03cc` + PASS/FAIL status). Cross-check DVH accuracy against \*\*SlicerRT\*\*.**

&#x20; **2. \*\*Radiobiological Engine (`radiotherapy/radiobiology/`):\*\* Implement paired LQ + Poisson TCP ($\\Delta TCP = TCP\_{\\text{boosted}} - TCP\_{\\text{conventional}}$ under identical assumptions) with mandatory \*\*low / central / high parameter sensitivity ranges\*\* and cited parameter provenance in PostgreSQL. Compute NTCP \*only\* for organs/endpoints with validated, fractionation-matched parameters (otherwise report OAR constraints + mark NTCP as future extension).**

&#x20; **3. \*\*Comparative Workstation Analytics (`apps/web/`):\*\* Plotly.js overlaid cumulative DVHs (locked axes, `%` vs `cm³` toggle), paired patient dot plots, TCP sensitivity bands, OAR violation safety banners (blocking any violating plan from being labelled "feasible"), and side-by-side Plan A vs. Plan B + dose-difference ($\\text{Plan B} - \\text{Plan A}$) visualisations.**

**- \*\*Diagram:\*\* Draft \*\*Diagram 08\*\* (DVH \& Radiobiological Evaluation Framework).**

**- \*\*Exit Gate (Milestone 4b):\*\* DVHs match SlicerRT within tolerance, OAR violations trigger prominent infeasibility flags, clinical vs. research dose origins remain cleanly separated, and TCP displays full parameter assumptions \& uncertainty intervals.**



**---**



**### Phase 9 — 5-Tier Verification, Adversarial Failure Testing \& Frozen Final Experiments (\*\*E01–E04\*\*)**

**\*\*Objective:\*\* Prove both engineering reliability and academic statistical validity on frozen cohorts.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*5-Tier Test Suite (`tests/`):\*\***

&#x20;    **- \*Unit:\* ADC scaling, Q10/Q20/Q25, K-means centroid sorting, Dice/HD95, affines, DVH binning, LQ/TCP math.**

&#x20;    **- \*Integration:\* FastAPI ↔ PostgreSQL ↔ Outbox/Memurai Streams ↔ Local Worker ↔ Drive API Cache ↔ Colab Manifest Import.**

&#x20;    **- \*Data Contracts:\* Geometry/affine/orientation/physical-unit assertions on real case fixtures.**

&#x20;    **- \*Adversarial Failure \& Governance Tests:\* Corrupted `SHA-256`, duplicate result manifest replay, Memurai restart recovery, Colab mid-epoch disconnect \& `--c` resume, missing ADC scale, Octave/IPOPT failure, infeasible OAR boost, cross-case artifact FK rejection, and blocked `institutional\_restricted` cloud export.**

&#x20;    **- \*Golden-Case E2E Regression:\* Deterministic sample case from import through report export.**

&#x20; **2. \*\*Frozen Final Experiment Execution (`experiments/e01`–`e04`):\*\* Lock git commit, dataset versions, manifests, and splits; execute final E01, E02, E03, and E04 runs.**

&#x20; **3. \*\*Patient-Level Biostatistics \& Failure Audit:\*\* Patient as sole independent unit (never slices/voxels); report distributions (mean ± SD, median + IQR), paired Wilcoxon signed-rank / paired t-tests, patient-level bootstrap 95% CIs, explicit failure-case review, and full \*\*CLAIM 2024\*\* checklist verification.**

**- \*\*Exit Gate:\*\* All 5 test tiers pass; frozen E01–E04 cohort tables and failure audits are committed in PostgreSQL and archived on Google Drive.**



**---**



**### Phase 10 — Reproducible Reporting, Thesis Packaging, Live Demo \& Stage-2 ORCI Protocol**

**\*\*Objective:\*\* Turn the verified prototype and frozen results into a thesis-ready, defense-proof package and ethical bridge to ORCI.**

**- \*\*Tasks:\*\***

&#x20; **1. \*\*Automated Reproducible Report Generator:\*\* Export paired \*\*PDF + JSON\*\* reports per case/experiment containing dataset version/DOI, modality availability, model checkpoint SHA-256, Colab compute telemetry, ADC scale factor \& habitat rule, BTV volume, planning engine version, paired DVH \& OAR status, TCP assumptions/sensitivity intervals, figures linked to `artifact\_id`, explicit limitations, and persistent research-only disclaimer.**

&#x20; **2. \*\*Finalize All 12 Draw.io Diagrams \& Authentic Results Figures:\*\* Sync all 12 diagrams in `Docs/Essential diagrams/` (`.drawio` + `.svg` + 300-DPI `.png`) to the exact implemented system; export real application results figures from Cornerstone3D, VTK.js, Plotly.js, and SlicerRT for the Results chapter.**

&#x20; **3. \*\*Supervisor 12-Step Live Demo Rehearsal (Handbook Appendix D):\*\* Rehearse the full workstation walkthrough from case selection and geometry check through AI segmentation, ADC habitats, 3D BTV, Plan A vs. B DVH/OAR/TCP comparison, and reproducible PDF/JSON export.**

&#x20; **4. \*\*Stage-2 ORCI Validation Protocol (`docs/research/orci\_validation\_protocol.md`):\*\* Document institutional/ethics approval steps, local DICOM de-identification, local MRI DWI/ADC scaling audit, clinical review workflow, Linux Redis 7 migration (replacing Memurai Developer), and local TPS interoperability requirements.**

**- \*\*Exit Gate:\*\* Reproducible startup verified, frozen E01–E04 reports exported, all 12 diagrams + authentic app figures archived in `Docs/`, and defense walkthrough complete.**



**---**



**Everything is also archived in \[ai\_lats\_10\_phase\_master\_plan.md](file:///C:/Users/HomePC/.gemini/antigravity/brain/f3e43efc-0eed-4746-a4b7-457f239f59a8/ai\_lats\_10\_phase\_master\_plan.md). Whenever you're ready to start \*\*Phase 1 Step 1\*\* (checking `C:`/`F:` drive space and running the Memurai Streams smoke test), just give the word!**

