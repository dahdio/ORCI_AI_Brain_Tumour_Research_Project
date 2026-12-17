# Official CLAIM 2024 Checklist (44 Items — Tejani et al., Radiology: AI 2024)

- **Git Commit:** `a3bf137fae181d65a7a88948b02d77d0b2de25ec`
- **Engineering Platform Status:** COMPLETE & VERIFIED (65/65 5-tier software/data/adversarial/E2E tests)
- **Scientific Execution Status:** PENDING COLAB EXECUTION (E01/E02 GPU training, real E03 ADC cohort, matched E04a matRad)
- **Verified:** `35 / 44` | **Pending Scientific Execution:** `8 / 44` | **N/A (Stage 1):** `1 / 44`

| # | ID | Section | CLAIM 2024 Item | Status | Evidence / Applicability |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | `CLAIM-2024-01` | Title/Abstract | Identify AI/ML methodology & in-silico research prototype scope in title | **verified** | README.md, protocol_v1.md & Handbook Rev 2.1.1 explicitly identify AI-assisted MRI/ADC research prototype. |
| 2 | `CLAIM-2024-02` | Title/Abstract | Structured summary of study design, methods, results & limitations | **pending_scientific_execution** | Methods/design locked; awaiting final real-cohort E01–E04 experimental metrics. |
| 3 | `CLAIM-2024-03` | Introduction | Scientific & clinical background including intended use & clinical role | **verified** | Handbook Rev 2.1.1 & protocol_v1.md define offline in-silico research role (not clinical delivery). |
| 4 | `CLAIM-2024-04` | Introduction | Study objectives and explicit hypotheses | **verified** | E01–E04 hypotheses & evidence boundaries locked in protocol_v1.md & Diagram 11. |
| 5 | `CLAIM-2024-05` | Study Design | Prospective vs retrospective design stated | **verified** | Stage 1: Retrospective public TCIA cohorts; Stage 2: ORCI institutional validation protocol. |
| 6 | `CLAIM-2024-06` | Study Design | Study goal (feasibility/model creation vs clinical validation) | **verified** | Stage 1 strictly defined as methodological feasibility & software verification. |
| 7 | `CLAIM-2024-07` | Data | Data sources, versions, DOIs, and acquisition periods | **verified** | PostgreSQL datasets table: UCSF-PDGM v5 (495 subjects / 501 exams) & CFB-GBM v4 (264 patients). |
| 8 | `CLAIM-2024-08` | Data | Eligibility criteria (inclusion/exclusion at patient & exam level) | **verified** | Adult IDH-wt GBM WHO Grade 4 baseline only: 368 unique patients included; 127 non-GBM patients + 6 _FU exams excluded. |
| 9 | `CLAIM-2024-09` | Data | Data preprocessing steps (orientation, registration, calibration) | **verified** | Diagram 03; rigid MRI-CT registration, nearest-neighbour masks, dual-ADC physical calibration (mm^2/s). |
| 10 | `CLAIM-2024-10` | Data | Selection of subset of data if applicable (pilot vs full cohort) | **verified** | 10-case pilot operational smoke set separated from 368-patient full cohort; pilot weights discarded. |
| 11 | `CLAIM-2024-11` | Data | Definitions of data elements and label dictionaries | **verified** | Canonical UCSF-PDGM labels {0:BG, 1:NCR/NET, 2:ED, 4:ET}; necrosis_excluded_core blocked on combined NCR/NET. |
| 12 | `CLAIM-2024-12` | Data | De-identification methods and institutional privacy controls | **verified** | Stage 1 uses TCIA de-identified data; Stage-2 ORCI PS3.15 de-ID & DB/API cloud-export block verified. |
| 13 | `CLAIM-2024-13` | Data | How missing data were handled (no silent imputation) | **verified** | Geometry QC rejects missing channels without zero-fill; CFB-GBM separates dose_inspection (194), rt_reopt (0), clin_recon (0). |
| 14 | `CLAIM-2024-14` | Ground Truth | Definition of reference standard and rationale | **verified** | UCSF-PDGM expert radiological masks for E01/E02; E03 explicitly defined as inter-method agreement (not histology). |
| 15 | `CLAIM-2024-15` | Ground Truth | Rationale for choosing reference standard & limitations | **verified** | ADR-004 & protocol_v1.md document absence of stereotactic biopsy correlation for ADC habitats. |
| 16 | `CLAIM-2024-16` | Ground Truth | Source & qualifications of reference annotators | **verified** | Inherited from peer-reviewed TCIA UCSF-PDGM v5 & CFB-GBM v4 dataset provenance. |
| 17 | `CLAIM-2024-17` | Ground Truth | Annotation tools and segmentation review interface | **verified** | AI-LATS Cornerstone3D workspace supports versioned expert review & non-destructive edited child masks. |
| 18 | `CLAIM-2024-18` | Ground Truth | Measurement of inter- and intra-rater variability | **not_applicable_stage1** | Single-reference TCIA masks in Stage 1; multi-observer audit defined in Stage-2 ORCI protocol. |
| 19 | `CLAIM-2024-19` | Data Partitions | Intended sample size and power/precision justification | **verified** | Full eligible TCIA cohorts used: 368 unique UCSF-PDGM GBM patients (294 CV / 74 held-out test). |
| 20 | `CLAIM-2024-20` | Data Partitions | How data were assigned to partitions (patient-level independence) | **verified** | Grouped strictly by unique subject_id with zero leakage verified; split SHA-256=5a2b0fc796914caea17de1a3d91a3f9b927e84f86d084ae6ded5af32a856b72c. |
| 21 | `CLAIM-2024-21` | Data Partitions | Level at which partitions are disjoint (patient or higher) | **verified** | Disjoint at unique patient subject_id level across all 5 CV folds and 74-patient held-out test set. |
| 22 | `CLAIM-2024-22` | Model | Detailed model description (inputs, outputs, architecture) | **verified** | E01 nnU-Net V2 (3d_fullres, nnunetv2==2.8.1) & E02 MONAI 1.6.2 SegResNet 3D; 4 anatomical channels (ADC excluded). |
| 23 | `CLAIM-2024-23` | Model | Software libraries, frameworks, and pinned versions | **verified** | Python 3.13, PostgreSQL 19.0, Memurai 4.3.2, MONAI 1.6.2, nnunetv2 2.8.1, GNU Octave 8.4, matRad v3.2.3. |
| 24 | `CLAIM-2024-24` | Model | Initialization of model parameters | **verified** | Default random initialization from scratch on frozen splits (no pretrained weight leakage). |
| 25 | `CLAIM-2024-25` | Training | Training approach, hyperparameters, augmentation & resume | **verified** | Frozen Colab GPU notebooks with AMP, Drive checkpoint sync, --c resume & GPU/VRAM telemetry. |
| 26 | `CLAIM-2024-26` | Training | Method of selecting final model (frozen pilot/CV criteria) | **verified** | Trainer epoch budget & model selection frozen strictly from CV validation, never held-out test scores. |
| 27 | `CLAIM-2024-27` | Training | Ensembling techniques if applicable | **verified** | 5-fold nnU-Net V2 CV ensemble vs matched SegResNet baseline documented in E01/E02 protocol. |
| 28 | `CLAIM-2024-28` | Evaluation | Metrics of model performance (physical spacing & dosimetry) | **verified** | 3D Dice, IoU, HD95 (mm), Surface Dice, Sensitivity, Specificity, locked DVH, OAR compliance & sensitivity TCP. |
| 29 | `CLAIM-2024-29` | Evaluation | Statistical measures of significance & uncertainty | **verified** | Patient-level paired Wilcoxon signed-rank, paired t-test, Cohen's dz & deterministic bootstrap 95% CIs. |
| 30 | `CLAIM-2024-30` | Evaluation | Robustness & sensitivity analyses (Q10/Q20/Q25, TCP bounds, SlicerRT) | **verified** | Q10/Q20/Q25 sweep, Low/Central/High TCP bounds, E04b OAR stress track & SlicerRT DVH cross-check. |
| 31 | `CLAIM-2024-31` | Evaluation | Methods for explainability / visual interpretability | **verified** | Cornerstone3D 3-plane MPR, AI vs Reference Difference Maps, Plotly ADC histograms, VTK.js 3D & Dose-Diff maps. |
| 32 | `CLAIM-2024-32` | Evaluation | Validation or testing on external data (domain shift) | **pending_scientific_execution** | CFB-GBM v4 external domain-shift pipeline implemented; awaiting execution with trained E01/E02 checkpoints. |
| 33 | `CLAIM-2024-33` | Results: Data | Flow of participants/cases (CLAIM flow diagram) | **verified** | PostgreSQL + Fig05 document UCSF-PDGM (501->368 unique GBM) & CFB-GBM (264->194 dose insp.). |
| 34 | `CLAIM-2024-34` | Results: Data | Demographic and clinical characteristics of partitions | **pending_scientific_execution** | Subject age/sex/IDH ingested in Postgres; final partition balance table generated upon full cohort execution. |
| 35 | `CLAIM-2024-35` | Results: Data | Distribution of reference standard / tumour volumes across partitions | **pending_scientific_execution** | Pending full 368-case volume extraction after bulk TCIA staging. |
| 36 | `CLAIM-2024-36` | Results: Performance | Performance metrics on all partitions with uncertainty intervals | **pending_scientific_execution** | Awaiting Colab GPU E01/E02 training & held-out 74-patient evaluation (no fabricated scores). |
| 37 | `CLAIM-2024-37` | Results: Performance | Estimates of diagnostic/dosimetric accuracy & E03/E04 outcomes | **pending_scientific_execution** | Awaiting real-cohort E03 calibrated ADC & matched E04a matRad execution. |
| 38 | `CLAIM-2024-38` | Results: Performance | Failure analysis of incorrectly classified / OAR-violating cases | **pending_scientific_execution** | Failure-audit engine & E04b synthetic OAR violation verified; real patient failure audit awaits E01–E04 runs. |
| 39 | `CLAIM-2024-39` | Results: Performance | Comparison to baseline / standard practice (E01 vs E02; Plan A vs Plan B) | **pending_scientific_execution** | Paired comparison framework & fairness lock verified; awaiting real experimental outputs. |
| 40 | `CLAIM-2024-40` | Discussion | Study limitations including biases, generalizability & data gaps | **verified** | Explicit limitations embedded in protocol_v1.md, PDF/JSON reports & Stage-2 ORCI protocol. |
| 41 | `CLAIM-2024-41` | Discussion | Implications for clinical practice & ethical path to translation | **verified** | Stage-2 ORCI validation protocol defines ethics, de-ID, local DWI/ADC QA, Linux Redis 7 & TPS QA. |
| 42 | `CLAIM-2024-42` | Other Info | Registration number / study protocol repository | **verified** | Frozen Git repository (commit a3bf137fae181d65a7a88948b02d77d0b2de25ec) with protocol_v1.md & ADR-001..ADR-005. |
| 43 | `CLAIM-2024-43` | Other Info | Where full study protocol and code can be accessed | **verified** | Public GitHub repository https://github.com/dahdio/ORCI_AI_Brain_Tumour_Research_Project + Google Drive archive. |
| 44 | `CLAIM-2024-44` | Other Info | Sources of funding, compute resources & conflicts of interest | **verified** | Local Windows 11 development machine + Google AI Pro Colab subscription; zero commercial conflicts. |
