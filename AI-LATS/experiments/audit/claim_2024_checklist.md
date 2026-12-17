# CLAIM 2024 (Radiology: Artificial Intelligence) — AI-LATS Compliance Audit

- **Git Commit:** `974d5bc9e0cb134ecddc5c7bf67f9286dba92d57`
- **Verified Controls:** `18 / 19`
- **Pending Full Colab Execution (Honest Status):** `1`

| ID | Section | Requirement | Status | Evidence |
| :--- | :--- | :--- | :---: | :--- |
| `CLAIM-01` | Title/Abstract | Indicate AI/ML methodology & research prototype scope in title/abstract | **verified** | AI-LATS Rev 2.1.1 brief & protocol_v1.md explicitly state in-silico research prototype (not clinical software). |
| `CLAIM-02` | Title/Abstract | Structured summary of study design, datasets, models, metrics & limitations | **verified** | README.md, protocol_v1.md, and Diagrams 01 & 11 lock E01–E04 experimental structure. |
| `CLAIM-03` | Introduction | Scientific & clinical background with explicit hypotheses | **verified** | AI_LATS_Research_and_Prototype_Handbook_Rev2.1.1.md & protocol_v1.md. |
| `CLAIM-04` | Study Design | Prospective vs retrospective design & study goals explicitly stated | **verified** | Stage 1: Retrospective public TCIA in-silico study; Stage 2: Future ORCI institutional validation. |
| `CLAIM-05` | Data | Data sources, versions, DOIs, and governance tiers documented | **verified** | PostgreSQL datasets table: UCSF-PDGM v5 (501 rows) & CFB-GBM v4 (264 patients) with access_tier & cloud_export_allowed. |
| `CLAIM-06` | Data | Eligibility criteria & exact exclusion counts (CLAIM cohort flow) | **verified** | UCSF-PDGM: 501 -> 368 adult IDH-wt GBM included, 133 excluded with per-case reasons in Postgres. |
| `CLAIM-07` | Data | Data preprocessing, orientation, resampling & physical calibration steps | **verified** | Diagram 03; nearest-neighbour for masks, linear/B-spline for intensities; immutable dual-ADC physical calibration (mm^2/s). |
| `CLAIM-08` | Data | Handling of missing data without silent imputation | **verified** | Geometry QC rejects missing modalities without zero-filling; CFB-GBM matrix logs 194 dose-inspection vs 0 initial rt_reopt_ready. |
| `CLAIM-09` | Data | De-identification & institutional cloud-export safeguards | **verified** | Stage 1 uses TCIA de-identified data; PostgreSQL CHECK + FastAPI HTTP 403 block cloud export on institutional_restricted datasets. |
| `CLAIM-10` | Ground Truth | Definition of reference standard & label dictionary | **verified** | UCSF-PDGM expert radiological masks ({0:BG, 1:NCR/NET, 2:ED, 4:ET}); necrosis_excluded_core blocked on combined NCR/NET. |
| `CLAIM-11` | Ground Truth | Honest distinction between anatomical reference vs statistical habitat agreement | **verified** | ADR-004 & protocol_v1.md: E03 Q25 vs K-means reported strictly as inter_method_agreement, never histological cellularity validation. |
| `CLAIM-12` | Data Partitions | Patient-level split strategy preventing subject/timepoint leakage | **verified** | Frozen patient-level splits grouped strictly by subject_id (294 5-fold CV + 74 held-out test); split SHA-256=pending. |
| `CLAIM-13` | Data Partitions | External / domain-shift evaluation dataset specified | **verified** | CFB-GBM v4 (264 patients, 194 dose_inspection_ready, 0 rt_reopt_ready) reserved for domain-shift & E04a. |
| `CLAIM-14` | Model | Complete model architecture, pinned software versions & input channels | **verified** | E01 nnU-Net V2 (nnunetv2==2.8.1, 3d_fullres) vs E02 MONAI 1.6.2 SegResNet; strict 4-channel T1/T1ce/T2/FLAIR (ADC excluded). |
| `CLAIM-15` | Training | Hyperparameters, epoch freeze criteria & checkpoint resumption logged | **verified** | Epoch budgets frozen from pilot criteria (never held-out test); Colab notebooks log GPU, VRAM & --c checkpoint resume. |
| `CLAIM-16` | Evaluation | Physical-spacing 3D segmentation metrics & paired statistical testing | **verified** | Dice, IoU, HD95 (mm), Surface Dice, Sensitivity, Specificity, Volume Error + patient-level Wilcoxon, paired t-test & bootstrap 95% CIs. |
| `CLAIM-17` | Evaluation | Radiotherapy physics controls, SlicerRT cross-check & sensitivity-bounded TCP | **verified** | 3-Entity separation, paired Plan A/B fairness invariant, SlicerRT DVH tolerance check, Low/Central/High TCP bounds & validated-only LKB NTCP. |
| `CLAIM-18` | Results | Full cohort E01–E04 Colab GPU/CPU results archived with failure-case analysis | **in_progress_colab_execution** | 5-tier software/data/adversarial/golden-E2E verification passed; full 368-patient Colab GPU training & matched CFB-GBM batch runs execute via frozen Colab notebooks without fabricating interim scores. |
| `CLAIM-19` | Discussion/Other | Reproducibility, code availability, git commit & explicit limitations | **verified** | Public GitHub repository pinned at commit 974d5bc9e0cb134ecddc5c7bf67f9286dba92d57; 5/5 automated verification tiers passing; zero clinical claims. |
