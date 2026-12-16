---
title: "ORCI Brain Tumour Research Project Brief - Revision 2.1.1"
source: "ORCI_AI_Brain_Tumour_Research_Project_Brief_Rev2.1.1.pdf"
revision: "2.1.1"
conversion: "PDF text and table extraction"
---
# ORCI Brain Tumour Research Project Brief

**Revision 2.1.1 | 16 December 2026**

> Research prototype only - not for clinical treatment decisions.

> **Conversion note:** This Markdown file was extracted from the authoritative Rev 2.1.1 PDF. Text, headings and detected tables are preserved as Markdown. Running page headers/footers have been removed. The original page sequence is retained through source-page comments.

<!-- Source PDF page 1 -->

**RESEARCH DESIGN  |  AI ENGINEERING  |  MEDICAL PHYSICS**

#### AI-LATS | REVISION 2.1.1

# Assessment of AI-Assisted Identification of High-Cellularity Brain Tumour Regions and Radiotherapy Dose Optimization Using MRI at ORCI

ORCI research concept and public-dataset prototype brief, aligned to the AI-LATS Rev

2.1.1 architecture.

**AUTHORITATIVE BASELINE**

Public TCIA prototype first | E01-E03: verified UCSF-PDGM adult GBM subset

E04 conditional on matched planning inputs | ORCI validation is a future approved stage

Frozen architecture baseline | 16 December 2026

Research prototype only - not for clinical treatment decisions

<!-- Source PDF page 2 -->

## Revision 2.1.1 - authoritative project alignment

This update aligns the ORCI project concept brief to the frozen AI-LATS Rev 2.1.1 architecture dated 16 December 2026. It is the controlling implementation and methodology update; the original 27-page Rev 2.0 brief is retained after this insert as the academic concept source.

**Document boundary**

The research identity refers to the ORCI academic topic. The immediate prototype uses public TCIA data. ORCI patient-data validation is a separate future stage requiring institutional permission, ethics approval, data-protection controls and specialist review.

#### Academic title and prototype identity

Academic research title: Assessment of AI-Assisted Identification of High-Cellularity Brain Tumour Regions and Radiotherapy Dose Optimization Using MRI at ORCI.

Prototype name: AI-LATS - an AI-assisted low-ADC tumour subregion identification and in-silico radiotherapy research platform.

The title is retained for academic continuity. The prototype deliberately uses the phrase candidate low-ADC region because ADC is an imaging surrogate and does not independently prove high cellularity.

#### What Rev 2.1.1 changes

- Freezes the zero-VM, zero-Docker, zero-WSL2 native Windows development setup.
- Confirms native PostgreSQL 16 as the authoritative database and installed Memurai Developer 4.3.2 as the local Redis-compatible development service.

- Moves persistent research artifacts to Google Drive and uses temporary Colab `/content/work/` staging.

- Uses Colab GPU for heavy AI and Colab CPU for GNU Octave/matRad, subject to runtime checks.

- Separates clinical RTDOSE retrospective analysis from new paired matRad Plan A and Plan B.

- Adds explicit case-scoped provenance, artifact lineage and cloud-export governance.

<!-- Source PDF page 3 -->

1. Frozen project and technology baseline

| Domain | Decision | Role / limit |
| --- | --- | --- |
| Local computer | Windows 11 Pro; i5-10210U; 16 GB RAM; Intel UHD | Development, metadata, UI and lightweight local worker. No local CUDA training. |
| Virtualization | No Docker, Podman, WSL2, Hyper-V or local VMs | Keep the local environment native Windows. |
| Database | Native PostgreSQL 16 | Sole authoritative store for metadata, jobs, experiment state and provenance; no SQLite. |
| Queue | Memurai Developer 4.3.2 + redis-py / Streams | Installed and running; `PONG` verified. Streams compatibility still pending. |
| Persistent storage | Google Drive 5 TB | Logical artifact store using Drive file IDs and checksums; no `F:\ailats_data\`. |
| AI compute | Google Colab GPU via paid Google AI Pro | Dynamic premium compute; inspect actual GPU/VRAM and runtime resources every session. |
| RT compute | Colab CPU + GNU Octave + matRad v3.2.3 | Pending TG119/IPOPT and representative brain CT feasibility. |
| Local cache | Bounded Windows cache on C: | Only after disk audit; selected artifacts only. |

**Confirmed hardware and service**

Intel UHD graphics and absence of an NVIDIA CUDA GPU are confirmed. Memurai Developer 4.3.2 is installed; the Windows service is running and `PING` returned `PONG`. PostgreSQL 16 and full Memurai Streams checks are still pending.

#### Local resource constraint

F: has approximately 4.8 GB free. The former `F:\ailats_data\` data root is permanently removed. The existing project source workspace may remain on F: only after reviewing C: capacity and dependency placement. PostgreSQL data, Python environments, pnpm package store and a controlled viewer cache should be placed on C: if adequate space is available.

<!-- Source PDF page 4 -->

## 2. Research question, objectives and evidence limits

#### Research question

Can a reproducible AI-assisted MRI workflow delineate anatomical tumour compartments, identify candidate low-ADC intratumoral habitats, and evaluate whether a simulated boost to an imaging-derived candidate BTV can be planned under declared target and OAR constraints?

#### Objective 1 - AI-assisted identification

Train and evaluate supervised anatomical tumour segmentation using suitable multiparametric MRI and reference masks. Separately analyse calibrated ADC inside explicitly declared tumour domains using Q25 thresholding and three-cluster K-means. Produce a spatially validated candidate low-ADC habitat/BTV with full provenance.

#### Objective 2 - in-silico radiotherapy evaluation

For cases satisfying the planning-input contract, compare a new conventional matRad reference plan with a new ADC-guided SIB research plan using the same CT, base structures, engine, beam model, dose grid, prescription, OAR limits and optimization budget. Analyse clinical RTDOSE separately as a retrospective delivered-dose reference.

#### Evidence limitations

- Low ADC may be associated with increased cellularity but is not a direct cell count.

- Public tumour masks support anatomical segmentation, not high-cellularity labels.

- Q25/K-means Dice measures inter-method agreement, not histological validation.

- Model-estimated TCP is not an observed clinical outcome or survival benefit.

- matRad outputs are research simulations, not clinically commissioned or approved treatment plans.

**Approved reporting language**

Candidate low-ADC region; imaging-derived candidate BTV; method agreement; in-silico research simulation; model-estimated TCP; public-data prototype. Avoid confirmed high-cellularity tissue, clinical benefit or patient-treatment recommendation unless the relevant evidence and approvals exist.

<!-- Source PDF page 5 -->

3. Cohort strategy and modality eligibility

| Dataset | Use | Eligibility control |
| --- | --- | --- |
| UCSF-PDGM | E01-E03 primary dataset source. | Select verified adult GBM cases from diagnosis/pathology metadata. 495 collection subjects are diffuse gliomas, not all GBM. Use supplied NIfTI; preserve per-exam ADC scale factors. |
| CFB-GBM v4 | Conditional E04a integration cohort. | Build same-patient, same-timepoint matrix for MRI, ADC, CT, GTV, RTSTRUCT/OARs, RTDOSE and RTPLAN. |
| Burdenko-GBM-Progression | Optional E04b OAR/RT engineering test. | Controlled access and policy review; synthetic BTV only because this track does not provide the baseline ADC required for E04a. |
| QIN-GBM | Optional repeatability extension. | Include only where paired timepoints and imaging acquisition comparability are adequate. |

#### Distinct readiness flags

| Flag | Minimum inputs | Meaning |
| --- | --- | --- |
| segmentation_ready | Aligned MRI channels and valid reference-mask semantics. | Anatomical segmentation may run. |
| adc_ready | Calibrated physical ADC and aligned tumour mask. | ADC habitat analysis may run. |
| dose_inspection_ready | Clinical RTDOSE and verified spatial reference/frame/geometry. | Retrospective dose analysis may run. |
| rt_reopt_ready | Planning CT, target/OAR structures, registered BTV, density handling, beam/machine config and prescription. | Fresh paired Plan A/B may run; original RTPLAN not mandatory. |
| clinical_plan_reconstruction_ready | Original RTPLAN and associated structure/beam references. | Original plan reconstruction/inspection may run. |

A missing modality is missing, not zero. Collection-level modality counts do not prove a patient-level intersection. Cases failing required input gates must be reported with structured exclusion reasons.

<!-- Source PDF page 6 -->

## 4. E01-E03: segmentation and ADC habitat methodology

#### E01 - primary segmentation

Use nnU-Net V2 for supervised 3D tumour segmentation. The baseline channel order is T1, T1ce, T2 and FLAIR only where those sequences are present and matched. Keep quantitative ADC out of the baseline four-channel model. Split by subject, never by slice. Pin the exact tested nnU-Net version and model configuration.

#### E02 - controlled comparison

Use MONAI SegResNet as a comparison model using the same patient-level splits, input channels, preprocessing and evaluation protocol. MONAI Core 1.6.2 is the intended framework. Test its `nnUNetV2Runner` integration against the exact pinned nnU-Net release; if necessary, use the nnU-Net CLI directly while retaining MONAI for transforms, metrics and SegResNet.

#### Evaluation

Report per-class Dice, IoU, HD95 in millimetres, Surface Dice, sensitivity, specificity, precision and volume error. Include per-case distributions, not only cohort means. Model checkpoint hashes, software versions, channel order, preprocessing, random seed and compute telemetry are part of the model version record.

#### E03 - ADC habitat analysis

| Method / domain | Protocol |
| --- | --- |
| Q25 | Primary relative threshold: ADC(x) <= Q25 inside the declared domain; Q10 and Q20 are sensitivity runs. |
| K-means | Three clusters, fixed seed; sort by ascending centroid mean ADC to identify the low-ADC cluster. |
| Domains | WT, TC and ET; necrosis-excluded only where dataset labels truly distinguish necrosis from NET. |
| BTV | TumourMask intersection LowADCMask; retain pre/post-filter masks and volumes; enforce 100% containment. |
| Agreement | Compare Q25 and K-means using spatial agreement, volume difference, centroid shift and fragmentation; not histological truth. |

<!-- Source PDF page 7 -->

5. E04 radiotherapy design and matRad boundary

#### E04a has three separate entities

1.  Clinical RTDOSE: retrospective reference for spatial alignment and the dose delivered under the original clinical plan. It is not Plan A.

2. Plan A: newly optimized matRad conventional anatomical target plan.

3.  Plan B: newly optimized matRad ADC-guided SIB plan, differing from Plan A by the candidate-BTV boost objective.

Plan A and Plan B use matched CT, base contours, matRad version, beam model, beam geometry, dose grid, prescription, OAR constraints and optimization budget. If an OAR constraint fails, record `infeasible_oar_violation`; do not conceal or relabel the case.

#### matRad execution

The initial engine is matRad v3.2.3 under GNU Octave on a Colab CPU runtime, using the available compatible IPOPT interface. Phase 1 must verify the actual runtime OS and Octave release, then execute the official TG119 photon example through dose-influence calculation and fluence optimization. A successful TG119 test does not establish patient-scale brain planning feasibility.

#### Python-to-`.mat` input package

Python may prepare `ct` and `cst` input structures for Octave. The structures must be validated field-by-field and geometry-by-geometry against native matRad examples. The initial 3 mm isotropic dose grid is a research resource baseline, not a universal clinical standard. Test a representative beam-path-preserving cropped brain CT, memory/indexing limits and finer-grid sensitivity where feasible.

#### E04b separate stress-test

Burdenko is optional and subject to controlled-access conditions. Use a synthetic BTV strictly for OAR and DICOM-RT engineering stress testing. Do not combine E04b with ADC-derived E04a findings.

**Radiotherapy safety boundary**

No standard CT-based photon dose calculation from MRI/ADC alone. A compatible planning CT, density representation, structures, registration, beam/machine configuration, prescription and validated calculation path are required.

<!-- Source PDF page 8 -->

6. Local application, storage and execution model

#### Local system

Windows 11 hosts native PostgreSQL 16, Memurai Developer 4.3.2, FastAPI, the lightweight Python worker and React/Vite. There is no local Docker, Podman, WSL2, Hyper-V or VM. Memurai handles local dispatch and temporary coordination; PostgreSQL remains the durable source of truth.

#### Drive and Colab

Google Drive holds persistent artifacts. Colab stages selected data from Drive to `/content/work/`, runs the workload, then returns checksummed artifacts and a result manifest. Colab is operator-triggered batch compute, not an always-on worker connected directly to local PostgreSQL.

#### Manifest exchange
- Manifest includes job ID, schema version, idempotency key, attempt number, input hashes, config hash, parent artifact IDs, dataset access policy and runtime telemetry.
- Result manifest includes output hashes, completion state, logs, checkpoint references and compute environment.
- Authenticate result import using a canonical HMAC or asymmetric signature; keep secrets in Windows credential storage and Colab Secrets.

- Verify checksums before registering artifacts. Repeated imports must be idempotent.

#### Governance

The dataset record stores access tier, license, policy URL/version, cloud-export permission, permitted compute locations, redistribution permission and approval reference. Institutional-restricted ORCI data are blocked from personal Drive/Colab export by server-side policy.

<!-- Source PDF page 9 -->

7. Revised ten-phase roadmap

| Phase | Main activity | Gate |
| --- | --- | --- |
| 1 | Disk audit; PostgreSQL and Memurai checks; Colab GPU and Octave/matRad verification; protocol and ADRs; diagrams 01, 02, 11. | Environment evidence and research protocol locked. |
| 2 | PostgreSQL schema, outbox, Memurai Streams worker, shared core and Colab manifest bridge. | Local jobs and Colab result roundtrip pass. |
| 3 | 10-case UCSF-PDGM NIfTI pilot, adult GBM filter, ADC calibration and CFB modality matrix. | Geometry, calibration, modality and storage QC pass. |
| 4 | React workstation, Drive artifact retrieval and Cornerstone3D MPR. | Synthetic asymmetric phantom has no L/R inversion. |
| 5 | E01 nnU-Net V2 and E02 SegResNet. | Held-out metrics and reproducible predictions. |
| 6 | E03 Q25/K-means habitats and candidate BTV. | Spatial containment and provenance pass. |
| 7 | matRad adapter, MRI-CT fusion and paired E04 planning. | Paired dose grids and independent geometry checks. |
| 8 | DVH, OAR constraints and sensitivity-bounded TCP. | DVH verification and honest feasibility states. |
| 9 | Five-tier testing, frozen experiments and CLAIM 2024. | Patient-level statistics and failure audit. |
| 10 | Reports, final diagrams, supervisor demo and ORCI Stage 2 protocol. | Defense-ready public-data prototype. |

The twelve diagrams retain the register in the AI-LATS handbook: conceptual framework, system architecture, imaging preprocessing, segmentation, ADC habitats, BTV validation, radiotherapy, DVH/radiobiology, PostgreSQL ERD, job sequence, experimental design and frontend navigation. Draft before each relevant phase; finalize against verified implementation.

<!-- Source PDF page 10 -->

8. Phase 1 status and next verification actions

| Status | Item |
| --- | --- |
| Confirmed | Windows 11 Pro; Intel i5-10210U; 16 GB RAM; Intel UHD graphics; no NVIDIA CUDA. |
| Confirmed | F: drive approximately 4.8 GB free; `F:\ailats_data\` removed. |
| Confirmed | No local VMs, Docker, Podman, WSL2 or Hyper-V. |
| Confirmed | Memurai Developer 4.3.2 installed, Windows service running, `PING` returns `PONG`. |
| Pending | Check C: versus F: free space; decide dependency, PGDATA and bounded cache placement. |
| Pending | Test Memurai Streams command set, including recovery behavior. |
| Pending | Install PostgreSQL 16 natively; verify database/role and `psql` connection. |
| Pending | Colab CPU: inspect OS/Octave; run matRad v3.2.3 TG119 photon optimization through IPOPT. |
| Pending | Colab GPU: inspect actual GPU/VRAM, disk/RAM, and verify PyTorch CUDA, MONAI 1.6.2 and exact nnU-Net version. |
| Pending | Finalize adult GBM inclusion criteria and CFB-GBM patient-level availability matrix definition. |
| Pending | Write ADR-001 to ADR-005 and draft Diagrams 01, 02 and 11. |

Phase 1 must not be marked complete until pending checks are either verified or explicitly deferred with reasons and safeguards. Do not begin full-cohort downloads or full model training before the ten-case pilot, cohort rules, splits and storage estimates are complete.

#### Selected technical references

[1] TCIA UCSF-PDGM: https://www.cancerimagingarchive.net/collection/ucsf-pdgm/

[2] TCIA CFB-GBM: https://www.cancerimagingarchive.net/collection/cfb-gbm/

[3] matRad documentation and releases: https://matrad.readthedocs.io/en/latest/ and https://github.com/e0404/matRad/releases

[4] MONAI 1.6.2 applications: https://monai.readthedocs.io/en/1.6.2/apps.html

[5] nnU-Net V2 documentation: https://github.com/MIC-DKFZ/nnUNet/tree/master/documentation

[6] Redis Streams: https://redis.io/docs/latest/develop/data-types/streams/

[7] Memurai documentation: https://docs.memurai.com/

[8] Google Colab FAQ: https://research.google.com/colaboratory/faq.html

End of Rev 2.1.1 authoritative update. The original 27-page ORCI concept brief follows as preserved academic background; this update controls current implementation decisions.


---

# Part II - Original ORCI project brief material retained

The following chapters preserve the original academic concept and supporting research discussion. The Rev 2.1.1 project alignment at the beginning of this document controls where implementation details differ.

<!-- Source PDF page 11 -->

**DOCUMENT GUIDE | SCOPE AND STATUS**

## How to read this revised project brief

The original ORCI research identity is retained; the immediate implementation stage is a public-dataset prototype.

What the project investigates The work asks whether an AI-assisted MRI workflow can segment the anatomical tumour, identify candidate low-ADC intratumoral habitats and pass a spatially valid candidate biological target volume (BTV) into a simulated radiotherapy-planning comparison.

Stage 1 - current prototype Use suitable public TCIA datasets to develop and test the AI model, ADC habitat methods, React web application and research-planning workflow. Public data must be used under the collection-specific access and licensing terms.

Stage 2 - future ORCI validation ORCI patient-data evaluation is a later stage requiring institutional permission, ethics approval, anonymisation, local imaging-protocol review and clinical/medical-physics supervision. Public-data prototype results must not be described as ORCI patient results.

#### Terminology

Low ADC is the measurable imaging characteristic. Increased cellularity is a possible biological interpretation. The whole-tumour mask is an anatomical/radiological segmentation. The candidate BTV is a spatial target generated from the selected ADC rule. Dose painting is the simulated planning strategy. These terms are related but not interchangeable.

Evidence boundaries A public tumour mask supports anatomical segmentation training. A K-means or threshold-derived ADC mask supports algorithmic reproducibility. Neither, by itself, proves histological cellularity or radioresistance. A model-estimated TCP is not an observed clinical outcome.

<!-- Source PDF page 12 -->

**CONTENTS**

## Contents

The original academic concept is retained and aligned to the public-data / MONAI / web-platform prototype.

| Section | Page |
| --- | --- |
| Chapter 1. Project overview and research identity | 4 |
| Chapter 2. Tumour heterogeneity and cellularity | 5 |
| Chapter 3. Diffusion-weighted MRI and ADC | 6 |
| Chapter 4. Research problem and justification | 7 |
| Chapter 5. Aim, objectives and study boundaries | 8 |
| Chapter 6. Objective 1 - AI-assisted MRI segmentation | 9 |
| Chapter 7. Low-ADC habitat identification and BTV generation | 11 |
| Chapter 8. Objective 2 - Radiotherapy planning and dose painting | 12 |
| Chapter 9. Dosimetric evaluation and DVH | 13 |
| Chapter 10. Radiobiological evaluation: TCP and NTCP | 14 |
| Chapter 11. Proposed methodology and workflow | 15 |
| Chapter 12. Data, ethics and feasibility considerations | 16 |
| Chapter 13. Expected results and deliverables | 17 |
| Chapter 14. Illustrative numerical example | 18 |
| Chapter 15. Limitations, risks and interpretation | 19 |
| Chapter 16. Software and implementation summary | 20 |
| Chapter 17. Research defence summary | 21 |
| Appendix A. Glossary | 22 |
| Appendix B. Key equations and measures | 23 |
| Appendix C. Results-table templates | 24 |
| Appendix D. Questions before protocol submission | 25 |
| Closing summary | 26 |
| Selected technical references | 27 |

<!-- Source PDF page 13 -->

PROJECT CONCEPT BRIEF

## Chapter 1. Project overview and research identity

### 1.1 Proposed title

Assessment of AI-Assisted Identification of High-Cellularity Brain Tumour Regions and Radiotherapy Dose Optimization Using MRI at ORCI.

### 1.2 The central question

Can AI examine brain MRI and help identify the parts of a tumour that may have relatively high cellularity, and can a simulated plan deliver additional radiation to those candidate regions without exceeding normal-brain and critical-organ dose constraints?

### 1.3 Plain-language explanation

The project investigates whether information already present in diffusion-weighted MRI can be converted into a useful spatial target for radiotherapy research. A computer model assists with identifying and drawing the tumour and candidate low-ADC areas. A medical-physics simulation then investigates whether a higher dose can be directed to those areas while preserving the required treatment coverage and normal-tissue constraints.

### 1.4 What “assessment” means

The project is framed as a feasibility assessment. It is not intended to prove that the approach works for every hospital or every brain tumour. It investigates whether the proposed workflow can be implemented and evaluated in the study setting.

### 1.5 What “AI-assisted” means

AI supports image interpretation and segmentation. It does not replace the radiologist, radiation oncologist or medical physicist. Human review remains important for reference contours, interpretation, target approval and treatment-planning evaluation.

### 1.6 What “dose optimisation” means

The planning aim is to investigate a dose distribution that improves coverage of the candidate biological target while keeping normal-brain and organ-at-risk exposure within the constraints selected for the research protocol.

**One-sentence project summary**

Identify candidate low-ADC tumour subregions from MRI with AI-assisted image analysis, then compare a conventional radiotherapy plan with a simulated dose-painted plan using dosimetric and radiobiological measures.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 14 -->

PROJECT CONCEPT BRIEF

## Chapter 2. Tumour heterogeneity and cellularity

### 2.1 Brain tumours are heterogeneous

A tumour is not necessarily biologically uniform throughout its volume. Different subregions may contain different proportions of viable tumour cells, extracellular space, oedema, necrosis and other tissue components. As a result, an image that shows the tumour as one overall structure may conceal spatial variation inside it.

### 2.2 What is tumour cellularity?

Tumour cellularity refers to the density or concentration of tumour cells within a defined tissue volume. A region with relatively high cellularity contains more densely packed tumour cells than a region with lower cellularity, assuming the same tissue volume.

### 2.3 Why cellularity may matter

Cell density is one biological characteristic that may be associated with tumour behaviour. It can contribute to the interpretation of tumour heterogeneity and may be relevant when investigating whether different parts of a tumour should be considered separately in a radiotherapy-planning study.

### 2.4 Other biological factors also affect radiation response

Cellularity alone does not determine radiosensitivity. Oxygenation, genetic and molecular features, cell-cycle state, DNA damage repair, necrosis, prior treatment and microenvironmental factors can all influence radiation response. A low-ADC region should therefore be described as a candidate region of increased cellularity, not automatically as a proven radioresistant or “most dangerous” region.

### 2.5 Illustrative tumour regions

| Region | Possible tissue characteristic | Research interpretation |
| --- | --- | --- |
| Region A | Densely packed viable tumour cells | May demonstrate relatively low ADC; candidate high-cellularity region |
| Region B | Moderate tumour-cell density | May show intermediate diffusion characteristics |
| Region C | Necrosis or fluid-rich tissue | May show higher ADC; requires careful exclusion or separate interpretation |
| Region D | Peritumoral oedema or infiltrative change | May complicate tumour-boundary definition |
| Interpretation boundary The project uses low ADC as an imaging biomarker that may be associated with increased cellularity. It does not directly count tumour cells unless histopathological evidence is available. |  |  |

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 15 -->

PROJECT CONCEPT BRIEF

## Chapter 3. Diffusion-weighted MRI and ADC

### 3.1 Water diffusion in tissue

Water molecules undergo continuous random microscopic motion, commonly described as Brownian motion. In biological tissue, this movement is influenced by cell membranes, extracellular spaces, tissue structure and other microstructural features.

### 3.2 Diffusion-Weighted Imaging (DWI)

DWI is an MRI technique that makes image signal sensitive to the microscopic movement of water molecules. Diffusion weighting is commonly described using a b-value. Images acquired with different diffusion weightings can be used to estimate the apparent diffusion coefficient.

### 3.3 Apparent Diffusion Coefficient (ADC)

ADC is a quantitative estimate of water diffusivity in tissue. It is called “apparent” because tissue is complex and the measured value is an effective parameter rather than a direct measurement of unrestricted water diffusion.

The conventional unit is mm²/s. ADC maps can be inspected as grayscale or colour-coded images and quantitatively analysed if the values and scaling are correctly interpreted.

### 3.4 The general ADC–cellularity relationship

| ADC pattern | Diffusion interpretation | Possible tissue association |
| --- | --- | --- |
| Relatively low ADC | More restricted apparent water diffusion | May be associated with greater cellular density |
| Intermediate ADC | Intermediate apparent diffusion | May represent mixed or intermediate tissue characteristics |
| Relatively high ADC | Greater apparent water diffusivity | May be associated with more extracellular space, oedema or necrotic/fluid-rich tissue |

Conceptual relationship: lower ADC may be associated with higher cellularity. This is an association, not a universal one-to-one rule.

### 3.5 Illustrative ADC values from the supplied notes

| Illustrative region | ADC value | Initial interpretation in the notes |
| --- | --- | --- |
| A | 0.65 × 10⁻³ mm²/s | Marked diffusion restriction |
| B | 0.85 × 10⁻³ mm²/s | Relatively low ADC |
| C | 1.20 × 10⁻³ mm²/s | Intermediate ADC |
| D | 1.65 × 10⁻³ mm²/s | Relatively high ADC |

These values are illustrative examples from the supplied notes. They are not universal thresholds and must not be used as clinical cut-offs without protocol-specific validation.

### 3.6 Important limitations

Low ADC can be influenced by conditions other than high tumour cellularity, including ischaemia, haemorrhage, inflammation and treatment-related changes. ADC values can also vary with scanner, sequence, acquisition parameters, reconstruction, noise and calibration. The study must therefore document image quality and ADC scaling.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 16 -->

PROJECT CONCEPT BRIEF

## Chapter 4. Research problem and justification

### 4.1 Biological problem

Conventional target definition is largely anatomical. Tumour heterogeneity means that different internal regions may have different imaging and biological characteristics. The research asks whether diffusion information can add a spatially resolved biological feature to the planning investigation.

### 4.2 Clinical and workflow problem described in the notes

The supplied notes state that low-ADC maps are not routinely used to modify radiotherapy dose at ORCI and that there is no established local protocol for contouring low-ADC regions. These are local-practice statements that must be confirmed with ORCI clinicians and physicists before they are presented as established facts.

### 4.3 Manual-contouring problem

Manual delineation can require time and may vary between observers. The source notes mention 30–45 minutes per patient and 20–30% inter-observer variability. These figures should be treated as reported assumptions in the notes until supported by a local time-motion assessment or published evidence.

### 4.4 Benefit-versus-risk uncertainty

Even if a candidate low-ADC region can be identified, the dose escalation may not be deliverable within normal-tissue constraints. A higher target dose may increase dose to nearby normal brain, brainstem, optic nerves, optic chiasm or other critical structures. Simulated evaluation is therefore necessary before any clinical application is considered.

### 4.5 Consolidated research problem

**Research problem**

There is a need to investigate whether AI-assisted MRI analysis can reproducibly identify low-ADC tumour subregions and whether a simulated radiotherapy plan that boosts these regions can improve target dose coverage without exceeding specified normal-tissue constraints.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 17 -->

PROJECT CONCEPT BRIEF

## Chapter 5. Aim, objectives and study boundaries

### 5.1 Aim

To investigate the feasibility of AI-assisted identification of low-ADC tumour subregions and simulated radiotherapy dose optimisation targeting those regions.

### 5.2 Objective 1: AI-assisted identification

To develop or adapt an AI-based method for identifying and segmenting whole-tumour volumes and candidate low-ADC subregions from brain MRI datasets.

The work includes image preparation, tumour segmentation, ADC analysis, candidate low-ADC region generation and comparison with reference contours.

### 5.3 Objective 2: Simulated plan comparison

To compare conventional radiotherapy plans with simulated dose-escalation plans targeting candidate low-ADC tumour subregions using dose-volume histogram and radiobiological parameters.

The work includes definition of a biological target volume, creation or modification of a plan, dosimetric evaluation and model-based estimation of tumour control probability.

### 5.4 Research questions

1.  Can an AI-assisted method segment the whole tumour and identify candidate low-ADC subregions from the available MRI data?

2. How closely do the AI-generated segmentations agree with expert reference segmentations?

3.  Can a simulated dose-painted plan improve dose coverage of the candidate biological target volume?

4.  Can the simulated boost be achieved while respecting the selected normal-tissue and organ-at-risk constraints?

5.  How do model-estimated tumour control probabilities differ between the reference and dose-painted plans?

### 5.5 Study boundaries

- The project is a feasibility and simulation investigation.

- The prototype does not administer radiation or make treatment decisions for patients.

- AI outputs require review by qualified clinical specialists.

- TCP and NTCP outputs are model-dependent estimates, not observed clinical outcomes.
- Any use of ORCI patient data requires institutional permission, ethics approval and appropriate anonymisation.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 18 -->

**CHAPTER 6 | OBJECTIVE 1 - AI-ASSISTED MRI SEGMENTATION**

## 6.1 TCIA images, reference masks and segmentation model

The supervised model learns the dataset annotation convention from paired image volumes and label maps.

Training example = input image channels + reference mask. Unlabelled MRI volumes can be used for inference or other unsupervised analyses, but supervised U-Net training requires a corresponding target segmentation. Use volumetric NIfTI/DICOM data rather than screenshots.

| Input / label | Role in the initial segmentation model |
| --- | --- |
| T1, T1ce, T2, FLAIR | Potential multiparametric channels. Include a sequence only when it is available, consistently defined and spatially aligned for the cases used in that model. |
| Tumour reference mask | Expert-edited or dataset-provided tumour compartments; verify class definitions and label values. |
| ADC map | Preserve separately in physical units for downstream habitat analysis. Test ADC as an additional model channel only in a consistent, matched subset. |

#### Candidate TCIA collections

UCSF-PDGM: 495 available diffuse-glioma subjects. The TCIA collection provides multiparametric MRI, annotations and per-exam ADC pixel-to-physical-unit scale factors added in its November 2026 update. Verify the actual sequence/ADC availability for each case.

CFB-GBM: 264 glioblastoma patients. The baseline dataset includes variable MRI, ADC, CT, dose and tumour-mask availability. It is particularly useful for the integration stage, not as an automatic replacement for a compatible segmentation-training cohort.

Recommended architecture Use nnU-Net V2 as the primary 3D segmentation baseline. MONAI Core 1.6.2 is the medical-imaging AI framework and provides the nnUNetV2Runner integration. SegResNet can be a controlled MONAI-native comparison.

Do not assume public tumour masks are low-ADC/high-cellularity masks. They normally label radiological tumour compartments; low-ADC target labels require a separate method and reference standard.

<!-- Source PDF page 19 -->

**CHAPTER 6 | OBJECTIVE 1 - AI-ASSISTED MRI SEGMENTATION**

## 6.2 nnU-Net V2 dataset format, experiments and evaluation

The training contract must be fixed before model training.

`nnUNet_raw/` `Dataset501_Glioma/` `dataset.json` `imagesTr/ CASE001_0000.nii.gz ... CASE001_0003.nii.gz` `labelsTr/ CASE001.nii.gz` `imagesTs/ optional inference / test images`

| nnU-Net element | Rule |
| --- | --- |
| imagesTr | Separate lossless image file for each channel; channel IDs use four digits such as 0000-0003. |
| labelsTr | One matching integer-valued segmentation mask for each training case. |
| dataset.json | Defines channel_names, labels, numTraining and file_ending. |
| Geometry | All channels and label maps for one case must have matching physical geometry and be co-registered. |
| imagesTs | Optional inference/test inputs; it is not a source of training labels. |

#### Planned experiments
- E1: Train nnU-Net V2 on compatible TCIA MRI cases with expert/dataset tumour masks. • E2: Compare MONAI SegResNet using the same patient-level splits and preprocessing. • E3: Run ADC Q25 thresholding and three-cluster K-means within predicted tumour masks; review candidate BTVs. • E4: Test generalisation or MRI-to-dose integration on a second collection only where modalities, labels, time points and geometry are compatible.

Evaluation Report Dice, IoU, sensitivity, specificity, HD95 in millimetres and volume difference. Split by patient, never by slice. Use a held-out test set or patient-grouped cross-validation. A pseudo-label from ADC thresholding/K-means measures agreement with that method, not biological accuracy.

<!-- Source PDF page 20 -->

PROJECT CONCEPT BRIEF

## Chapter 7. Low-ADC habitat identification and BTV generation

### 7.1 Separate tumour segmentation from ADC analysis

The whole-tumour segmentation identifies the region in which ADC should be analysed. The ADC analysis then classifies or selects voxels inside the tumour. This separation makes the method easier to inspect and explain.

### 7.2 Relative ADC thresholding

One candidate method is to calculate a percentile threshold from ADC values inside the tumour mask. For example, the 25th percentile (Q25) can be used as a relative threshold for selecting the lower-ADC portion of the tumour.

Illustrative rule: candidate low-ADC voxel if ADC(x) ≤ Q25 of ADC values within the tumour mask.

The lowest-quartile approach is a research option, not a validated universal clinical threshold. It should be compared with other methods and reviewed for exclusions such as obvious necrosis or non-viable tissue.

### 7.3 K-means habitat clustering

K-means is an unsupervised machine-learning method that groups observations according to similarity. Applied to ADC values inside a tumour mask, it can divide voxels into three ADC habitats: relatively low, intermediate and high ADC.

| Habitat | Relative ADC pattern | Candidate interpretation |
| --- | --- | --- |
| H1 | Low ADC | Candidate region associated with restricted diffusion |
| H2 | Intermediate ADC | Intermediate diffusion habitat |
| H3 | High ADC | Greater apparent diffusivity; may include fluid-rich or oedematous tissue |

### 7.4 Is K-means deep learning?

No. K-means is an unsupervised machine-learning algorithm, not a neural network. The overall system can nevertheless be a hybrid AI workflow: supervised deep learning for tumour segmentation and unsupervised machine learning for ADC habitat identification.

### 7.5 Why not train a second U-Net immediately?

A separate low-ADC segmentation network requires suitable reference masks. Public tumour annotations usually label radiological compartments rather than high-cellularity subregions. Training on pseudo-labels generated from ADC thresholds would teach a network to reproduce those labels; it would not independently validate cellularity.

### 7.6 Biological Target Volume (BTV)

The candidate BTV is a three-dimensional labelmap produced from the selected ADC habitat or threshold rule, restricted to the tumour mask and reviewed according to the study protocol. It should include its volume, coordinates, voxel spacing, origin and orientation.

Objective 1 output: a tumour segmentation, candidate low-ADC habitat/BTV, supporting ADC statistics, spatially aligned masks and segmentation-performance results.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 21 -->

PROJECT CONCEPT BRIEF

## Chapter 8. Objective 2 - Radiotherapy planning and dose painting

### 8.1 Radiotherapy planning context

External-beam radiotherapy uses ionising radiation to damage tumour-cell DNA. Planning generally combines anatomical imaging, target delineation, a planning CT, beam geometry and dose calculation. MRI may be registered with the planning CT to support tumour delineation.

### 8.2 Target-volume terminology

| Term | Meaning |
| --- | --- |
| GTV | Gross Tumour Volume: visible or demonstrable tumour. |
| CTV | Clinical Target Volume: GTV plus tissue considered at risk of microscopic disease. |
| PTV | Planning Target Volume: a margin around the CTV to account for setup and delivery uncertainties. |
| OAR | Organ At Risk: normal structure requiring protection during planning. |
| BTV | Biological Target Volume: a region selected using biological or functional imaging information; here, a candidate low-ADC subregion. |

### 8.3 Conventional reference plan

Plan A is the reference plan. The supplied notes use 60 Gy in 30 fractions as an example and describe a conventional target prescription. The actual reference prescription and target volumes must be obtained from the selected dataset, treatment protocol or supervisor-approved simulation assumptions.

### 8.4 Dose-painted plan

Plan B retains the reference prescription to the main target and introduces an additional planned dose to the candidate low-ADC BTV. This is a form of dose painting by contours and may be represented conceptually as a simultaneous integrated boost (SIB).

| Region | Plan A - reference | Plan B - dose-painted |
| --- | --- | --- |
| Main treatment target | Reference prescription | Reference prescription retained |
| Candidate BTV | Receives reference-plan dose distribution | Receives an additional planned boost |
| Normal brain and OARs | Evaluated against selected constraints | Re-evaluated against the same constraints |

### 8.5 Why dose escalation is not automatic

The feasibility of an additional boost depends on tumour location, target size, proximity to critical organs, dose gradients, beam arrangement and planning objectives. If the BTV is adjacent to the brainstem, optic nerves or optic chiasm, the requested boost may be restricted by normal-tissue constraints.

### 8.6 Planning-system options in the supplied notes
- Clinical treatment-planning systems such as Eclipse, Monaco or RayStation, where institutional access and permissions exist.
- Research tools such as matRad or 3D Slicer with SlicerRT, subject to the scope and validation of their dose-calculation capabilities.

Planning caution: a coloured dose overlay alone is not a radiotherapy calculation. A meaningful simulated photon dose calculation requires appropriate planning CT information, electron-density handling, beam specifications, dose-calculation settings and a suitably validated planning workflow.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 22 -->

PROJECT CONCEPT BRIEF

## Chapter 9. Dosimetric evaluation and dose-volume histograms

### 9.1 What is a Dose-Volume Histogram?

A Dose-Volume Histogram (DVH) summarises how much of a structure receives a given radiation dose. It allows quantitative comparison of target coverage and normal-tissue exposure between Plan A and Plan B.

### 9.2 Common DVH parameters

| Parameter | Meaning |
| --- | --- |
| D98 | Dose received by at least 98% of the structure volume; commonly used as a near-minimum dose indicator. |
| D95 | Dose received by at least 95% of the structure volume. |
| D50 | Median dose to the structure. |
| D2 | Dose received by at least 2% of the structure volume; often used as a near-maximum indicator. |
| Dmean | Mean dose received by the structure. |
| Vx | Volume or percentage of a structure receiving at least dose x. |

### 9.3 Target evaluation

For the main target and the BTV, compare D98, D95, Dmean, D2 and relevant Vx values. The study should define in advance which parameters are primary and which are secondary. A higher dose to the BTV is not sufficient by itself; the achieved distribution and spill into surrounding tissue must also be evaluated.

### 9.4 Normal-tissue evaluation

Evaluate the normal brain and relevant organs at risk, including the brainstem, optic nerves and optic chiasm where applicable. Use constraints appropriate to the treatment context and protocol selected by the supervising clinical team. Do not treat example limits in the source notes as universally applicable.

### 9.5 Plan comparison table

| Structure / endpoint | Plan A | Plan B | Difference / interpretation |
| --- | --- | --- | --- |
| Main target D95 | Calculate | Calculate | Target coverage comparison |
| BTV D95 | Calculate | Calculate | Does the boost improve BTV coverage? |
| Normal-brain mean dose | Calculate | Calculate | Does the mean exposure change? |
| Brainstem maximum / near-maximum | Calculate | Calculate | Does it remain within the selected constraint? |
| Optic structure dose | Calculate | Calculate | Evaluate each relevant structure |

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 23 -->

PROJECT CONCEPT BRIEF

## Chapter 10. Radiobiological evaluation: TCP and NTCP

### 10.1 Tumour Control Probability (TCP)

TCP is a model-based estimate of the probability of local tumour control under specified assumptions about dose, fractionation, tumour-cell number and radiosensitivity. It is not a directly observed patient outcome in a simulation study.

### 10.2 Linear-Quadratic model

The Linear-Quadratic (LQ) model is commonly used to describe radiation-induced biological effect. Its parameters include alpha (α) and beta (β), and its use requires assumptions about fraction size and tissue or tumour response.

### 10.3 Poisson-based TCP framework

A Poisson TCP formulation estimates the probability that no clonogenic tumour cells survive the treatment. The result depends on the assumed number of clonogenic cells and their survival after the planned dose. The exact formulation and parameter values must be stated in the methodology.

### 10.4 Comparing TCP

Calculate model-estimated TCP for the reference plan and the dose-painted plan using the same documented model assumptions. The difference can be expressed as:

*ΔTCP = TCP**boosted** − TCP**conventional*

A positive ΔTCP indicates a higher model-estimated probability under the selected model. It does not prove improved survival or clinical benefit.

### 10.5 Normal Tissue Complication Probability (NTCP)

NTCP estimates the probability of a specified normal-tissue complication under a particular model. The supplied notes mention the Lyman-Kutcher-Burman model as a possible framework. Model parameters, endpoint definitions and applicability must be justified before use.

### 10.6 Joint interpretation

**Desired research comparison**

Investigate whether the dose-painted plan increases target/BTV coverage and model-estimated TCP without unacceptable increases in normal-brain or organ-at-risk doses. TCP and NTCP should be reported as model-dependent estimates with their assumptions and limitations.

### 10.7 Avoiding overclaiming

Do not state that a simulated increase in TCP means the patient is more likely to survive or be cured. A computational comparison supports a hypothesis for further investigation; clinical benefit requires clinical validation.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 24 -->

**CHAPTER 11 | PROPOSED METHODOLOGY AND WORKFLOW**

## 11.1 Two-stage development and integrated experiment

The first prototype is built with public data; local validation is a separate later stage.

Current stage - public-data prototype Use eligible TCIA MRI volumes and reference tumour masks to develop and evaluate the segmentation, ADC-habitat, web-application and research-planning modules. Record collection versions, access terms and patient-level manifests.

#### Objective 1 - AI and ADC workflow

1. Build a patient-level manifest for UCSF-PDGM, CFB-GBM and compatible benchmark cases; verify sequences, label meanings, ADC scaling, geometry and quality. 2. Prepare aligned MRI channels and tumour masks in nnU-Net V2 format; train and evaluate by patient, never by slice. 3. Apply ADC Q25 and/or K-means inside the predicted tumour mask; save a candidate BTV with its derivation rule, volume and quality flags.

#### Objective 2 - radiotherapy workflow

1. Select matched planning CT, structures and valid plan/dose inputs for the same patient.
2. Verify MRI-to-CT registration and establish the reference plan with documented assumptions.
3. Calculate a research BTV-boost scenario and compare target/OAR DVHs plus justified TCP/NTCP estimates.

Future ORCI validation Any local patient-data work requires institutional permission, ethics clearance, data governance and review by radiology, radiation oncology and medical physics. Public-data prototype results must not be reported as ORCI clinical validation.

<!-- Source PDF page 25 -->

**CHAPTER 12 | DATA, ETHICS AND FEASIBILITY CONSIDERATIONS**

## 12.1 TCIA data strategy and case-level matching

Use each collection for the task it can support; do not infer full modality overlap from cohort totals.

| Collection | Reported baseline availability / strength | Recommended role |
| --- | --- | --- |
| UCSF-PDGM | 495 available subjects; multiparametric MRI, tumour annotations, diffusion-related data and per-exam ADC scale factors. | Primary anatomical tumour segmentation cohort; ADC habitat development for cases with valid ADC and aligned masks. |
| CFB-GBM | 264 patients; T1Gd 264, T2-FLAIR 255, ADC 129, CT 195, RTDOSE 194, MASK 264 and GTV 261 at baseline. | ADC/CT/dose integration subset after patient-level intersection and time-point checks. |
| QIN-GBM | Repeat-imaging collection with diffusion/advanced MRI. | Exploratory ADC repeatability where scan pairs are suitable. |
| Burdenko GBM Progression | Full radiotherapy data including CT, RT structures, plans and dose, subject to controlled access. | Separate RT workflow test; not an ADC-guided case unless matched ADC is available. |

Case matching Build a patient-level availability matrix. Keep MRI channels co-registered and use the same channel order at training and inference. For dose studies, ADC/MRI, CT, structures and plan/dose inputs must match the same patient and treatment time point; RTDOSE alone does not reconstruct a plan.

Ethics and data governance Public data remain subject to access and attribution terms. ORCI records require institutional permission, ethics approval, anonymisation and secure storage before access. Do not put identifiable patient data into public web services.

<!-- Source PDF page 26 -->

PROJECT CONCEPT BRIEF

## Chapter 13. Expected results and deliverables

### 13.1 AI-generated segmentation outputs

Produce MRI overlays showing the whole-tumour mask and candidate low-ADC subregion. Where possible, provide axial, sagittal, coronal and 3D views.

### 13.2 Segmentation accuracy results

Report Dice, IoU, sensitivity, specificity, HD95 and volume differences for each case and as cohort summaries. Whole-tumour and low-ADC BTV results should be reported separately.

### 13.3 Conventional and dose-painted plans

Produce a reference plan and a modified plan for each eligible case. Show dose distributions and isodose views, while retaining the actual dose grid and structure geometry for quantitative evaluation.

### 13.4 Dosimetric comparison

Provide a comparison table with tumour/BTV coverage, normal brain dose and relevant organ-at-risk metrics. State which constraints were applied and whether each plan met them.

### 13.5 Radiobiological comparison

Report conventional versus boosted model-estimated TCP and, where justified, NTCP. Include model name, parameters, assumptions and sensitivity analysis.

### 13.6 Deliverable summary

| Expected deliverable | Evidence / output |
| --- | --- |
| AI segmentation images | MRI slices with whole-tumour and candidate low-ADC overlays |
| Segmentation evaluation | Per-case and aggregate metric tables |
| Dose-painted plans | Reference and modified plan visualisations and dose grids |
| Dosimetric comparison | DVHs, target coverage and OAR comparison tables |
| Radiobiological analysis | TCP estimates and optional NTCP estimates with assumptions |
| Feasibility report | Description of performance, limitations, failures and future work |

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 27 -->

PROJECT CONCEPT BRIEF

## Chapter 14. Illustrative numerical example from the supplied notes

### 14.1 Example prescription

The source notes use 60 Gy in 30 fractions as a conventional example. This corresponds to 2 Gy per fraction. It is included here to explain the planning concept, not as a prescription for a particular patient or tumour.

### 14.2 Example boost scenarios

The supplied notes list 66 Gy, 70 Gy or 72 Gy as possible illustrative boost levels for a candidate BTV. A research protocol must select and justify any simulated boost scenario based on the applicable clinical context and planning constraints. These values are not medical recommendations.

### 14.3 Example dose comparison values

| Parameter | Plan A | Plan B | Difference / note |
| --- | --- | --- | --- |
| PTV D95 | 59.2 Gy | 60.1 Gy | +0.9 Gy |
| Boost BTV D95 | 59.5 Gy | 69.2 Gy | +9.7 Gy |
| Brainstem Dmax | 52.0 Gy | 53.1 Gy | Must be judged against the selected applicable limit |
| Normal-brain mean | 18.0 Gy | 18.8 Gy | +0.8 Gy |

These values are examples reproduced from the supplied notes. They are not measured results, not an outcome from ORCI patients and not proof that the modified plan is safe.

### 14.4 Example TCP comparison

| Scenario | Illustrative TCP |
| --- | --- |
| Conventional plan | 48% |
| Dose-painted plan | 62% |

The example suggests a 14-percentage-point increase in model-estimated TCP. It is illustrative only. A valid result requires a specified TCP model, defensible parameters and actual dose distributions.

### 14.5 Interpretation discipline

**Do not present examples as findings**

Every example in this chapter must be labelled “illustrative” in presentations and reports until it has been calculated from actual research data and verified by the supervising medical physicist.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 28 -->

PROJECT CONCEPT BRIEF

## Chapter 15. Limitations, risks and responsible interpretation

### 15.1 Low ADC is not a direct cell count

ADC measures apparent water diffusivity, not the number of tumour cells. The association with cellularity is probabilistic and can be affected by other tissue characteristics and acquisition factors.

### 15.2 High cellularity does not automatically prove radioresistance

Radiation response is multifactorial. Hypoxia, repair capacity, molecular profile, fractionation and microenvironment may influence response. A low-ADC region should not automatically be called a resistant core.

### 15.3 Reference-label limitations

A high Dice score against an ADC-threshold or pseudo-label shows agreement with that reference rule, not histological validation. Claims about actual cellularity require suitable spatially corresponding pathology or another validated reference.

### 15.4 Small and heterogeneous datasets

Small cohorts can lead to unstable model performance. Different tumour types, scanners, sequences and treatment histories may introduce distribution shifts. Patient-level splits and independent testing are required.

### 15.5 Dose-planning limitations

A requested boost may be infeasible because of critical-organ proximity, dose gradients or planning constraints. A technically achievable dose distribution does not by itself prove clinical benefit.

### 15.6 Radiobiological uncertainty

TCP and NTCP depend on model form and parameter values. Estimates should be accompanied by sensitivity analysis and should not be described as observed patient outcomes.

### 15.7 Wording recommended for the project

| Avoid overclaiming | Prefer scientifically cautious wording |
| --- | --- |
| “AI identifies the most dangerous cells.” | “AI-assisted analysis identifies candidate low-ADC tumour subregions.” |
| “Low ADC proves high cellularity.” | “Low ADC may be associated with increased cellularity.” |
| “The boost is safer and more effective.” | “The simulated plan is evaluated for dosimetric feasibility and model-estimated outcomes.” |
| “TCP improvement proves better survival.” | “The model estimates a change in tumour-control probability under stated assumptions.” |

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 29 -->

**CHAPTER 16 | SOFTWARE AND IMPLEMENTATION SUMMARY**

## 16.1 Unified technology architecture

The browser is the research workstation; scientific computation remains in Python services.

| Layer | Selected technology | Responsibility |
| --- | --- | --- |
| Frontend | React + Vite + TypeScript | Research workflow, case screens, controls, result review and reports. |
| UI / visualisation | Tailwind CSS; Cornerstone3D; VTK.js; Plotly.js | Responsive interface, multiplanar MRI, 3D volumes/surfaces and DVH/metric charts. |
| Backend API | Python + FastAPI | Case/file validation, REST endpoints, job orchestration and result metadata. |
| AI | MONAI Core 1.6.2 + nnU-Net V2 | Medical-image preprocessing, tumour segmentation, inference and evaluation. |
| ADC analysis | NumPy + SciPy + scikit-learn | ADC calibration, percentile thresholding, K-means habitats and BTV creation. |
| Jobs / storage | Python workers + Redis coordination; local files initially; PostgreSQL metadata | Long-running compute jobs, artefacts, case manifests and experiment records. |
| Radiotherapy | matRad adapter; 3D Slicer / SlicerRT | Research dose calculation/optimisation through matRad; RT structure and dose visualisation/analysis with SlicerRT. |

Runtime architecture React sends REST requests to FastAPI, which queues long-running jobs. Python workers run MONAI inference, ADC processing and planning tasks. React monitors job status and loads registered MRI masks, dose grids and result metrics when ready. Use polling initially; add WebSockets only if needed.

Scientific boundary Keep MONAI inference and dose calculation out of React. A coloured overlay is not a dose calculation. matRad is MATLAB-based and needs a controlled adapter/process; SlicerRT supports RT visualisation and analysis, not clinical TPS commissioning.

<!-- Source PDF page 30 -->

**CHAPTER 17 | RESEARCH DEFENCE SUMMARY**

## 17.1 One coherent research explanation

The academic question and the prototype implementation should describe the same workflow.

What the project does TCIA provides suitable MRI volumes and reference tumour masks. A MONAI/nnU-Net model learns anatomical tumour segmentation from paired image channels and labels. ADC analysis then identifies candidate low-ADC habitats inside the tumour mask. The resulting BTV is passed to a research radiotherapy-planning workflow for conventional-versus-boost comparison.

#### What the project does not claim

- It does not directly count tumour cells from MRI.
- It does not prove that low ADC always means high cellularity or radioresistance.
- It does not prove improved survival from a simulated TCP increase.
- It does not deliver experimental radiation to a patient or replace clinical treatment planning.
- It does not claim ORCI validation until approved local data have actually been analysed.

Suggested defence statement “This project develops a public-data research prototype that uses AI-assisted MRI segmentation and ADC habitat analysis to define candidate low-ADC biological target volumes, then evaluates the dosimetric and model-based radiobiological feasibility of simulated dose escalation. ORCI patient-data validation is a later stage requiring institutional approval.”

<!-- Source PDF page 31 -->

PROJECT CONCEPT BRIEF

## Appendix A. Glossary of terms

| Term | Definition |
| --- | --- |
| ADC | Apparent Diffusion Coefficient; quantitative estimate of water diffusivity in tissue. |
| AI | Artificial Intelligence; computational methods that perform tasks such as segmentation or classification. |
| BTV | Biological Target Volume; region selected using biological or functional information. |
| CTV | Clinical Target Volume. |
| DWI | Diffusion-Weighted Imaging. |
| DVH | Dose-Volume Histogram. |
| D95 | Dose received by at least 95% of a structure volume. |
| GTV | Gross Tumour Volume. |
| HD95 | 95th-percentile Hausdorff distance; a boundary-distance measure. |
| IoU | Intersection over Union. |
| LQ model | Linear-Quadratic radiobiological model. |
| NTCP | Normal Tissue Complication Probability. |
| OAR | Organ At Risk. |
| PTV | Planning Target Volume. |
| SIB | Simultaneous Integrated Boost. |
| TCP | Tumour Control Probability. |
| TPS | Treatment Planning System. |

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 32 -->

PROJECT CONCEPT BRIEF

## Appendix B. Key equations and measures

### B.1 ADC interpretation

ADC is commonly reported in mm²/s. Its relationship with cellularity is interpreted as an association: lower ADC may indicate more restricted diffusion and may be associated with higher cellularity.

### B.2 Dice Similarity Coefficient

DSC = 2 × |A ∩ B| / (|A| + |B|), where A is the predicted segmentation and B is the reference segmentation.

### B.3 Intersection over Union

IoU = |A ∩ B| / |A ∪ B|.

### B.4 Dose difference in TCP

ΔTCP = TCPboosted − TCPconventional.

### B.5 DVH terms

Dxx describes the dose received by at least xx% of the structure volume. Vx describes the volume or percentage receiving at least dose x. The study must state whether Vx is reported as an absolute volume or a percentage.

**Equation-use note**

These expressions define common evaluation measures. Their implementation must use spatially correct masks, consistent units and validated dose/volume data.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 33 -->

PROJECT CONCEPT BRIEF

## Appendix C. Example results tables for the final report

### C.1 Segmentation performance template

| Case ID | Tumour Dice | BTV Dice | Sensitivity | Specificity | HD95 (mm) | Volume diff. |
| --- | --- | --- | --- | --- | --- | --- |
| Case 01 | - | - | - | - | - | - |
| Case 02 | - | - | - | - | - | - |
| Case 03 | - | - | - | - | - | - |
| Cohort mean | - | - | - | - | - | - |

### C.2 Plan comparison template

| Endpoint | Plan A | Plan B | Change | Constraint status |
| --- | --- | --- | --- | --- |
| PTV D95 | - | - | - | - |
| BTV D95 | - | - | - | - |
| Normal-brain mean dose | - | - | - | - |
| Brainstem near-maximum | - | - | - | - |
| Optic nerve dose | - | - | - | - |
| TCP estimate | - | - | - | Model-based |
| NTCP estimate | - | - | - | If model justified |

### C.3 Reporting guidance

- Report the number of patients and the number with each required imaging/planning modality.

- Report missing data and excluded cases with reasons.

- Provide per-case results, not only averages.

- Describe how reference contours were created and by whom.

- Record model versions, preprocessing settings, seeds and software versions.

- Clearly label simulated, measured, assumed and illustrative values.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 34 -->

PROJECT CONCEPT BRIEF

## Appendix D. Questions to resolve before formal protocol submission

1. Which tumour type will be studied: all brain tumours, glioma, or glioblastoma specifically?

2. Will prototype development use public data, ORCI data, or both?

3. Which MRI sequences are reliably available in the selected cohort?

4. Are ADC maps supplied as quantitative values, and how will their scaling be verified?

5. Who will provide expert tumour and low-ADC reference contours?

6. What is the minimum number of suitable cases and how will sample size be justified?

7. Which segmentation architecture and model configuration will be the primary baseline?

8. Will low-ADC targets use a relative percentile, K-means habitats or a TCP-derived method?

9. How will necrosis, haemorrhage, ischaemia and other potential ADC confounders be handled?

10. Are matched planning CT, RTSTRUCT, RTPLAN and RTDOSE files available for the same cases?

11. Which treatment-planning software and dose-calculation algorithm will be used?

12. Which prescription and normal-tissue constraints apply to the selected clinical context?

13. Which TCP/NTCP model and parameter values are justified for this research?

14. What approvals, anonymisation and data-security controls are required?

These questions define the transition from a concept description to a reproducible research protocol. They should be resolved with the academic supervisor, radiologist, radiation oncologist and medical physicist.

Research and simulation concept - not a clinical treatment protocol

<!-- Source PDF page 35 -->

**CLOSING SUMMARY**

## The aligned AI-LATS research workflow

One research question, two objectives and one connected prototype.

The project investigates whether publicly available multiparametric MRI and ADC data can support a reproducible workflow for AI-assisted whole-tumour segmentation and candidate low-ADC habitat identification, and whether the resulting BTV can be assessed in a simulated radiotherapy dose-optimisation comparison.

Objective 1 Train/evaluate a MONAI Core 1.6.2 / nnU-Net V2 tumour segmentation model using TCIA MRI volumes paired with the available reference masks. Apply a separate, transparent ADC threshold/K-means procedure to generate candidate BTVs.

Objective 2 Compare a matched reference plan with a simulated candidate-BTV boost using verified planning inputs, DVH measures, normal-tissue constraints and model-estimated TCP under stated assumptions.

Platform: React + Vite + TypeScript, FastAPI, MONAI Core 1.6.2, nnU-Net V2, Cornerstone3D, VTK.js, Plotly.js and a separately integrated research radiotherapy engine.

The short brief explains the research logic. The 150-page handbook is the detailed technical companion for the data, model, web platform, radiotherapy and evaluation implementation.

<!-- Source PDF page 36 -->

**SELECTED TECHNICAL REFERENCES**

## Selected sources for the revised data and implementation strategy

Consult each collection page for its current access terms, version and modality manifest.

1. TCIA - UCSF-PDGM

The Cancer Imaging Archive. UCSF-PDGM collection. 495 subjects; collection update includes per-exam ADC conversion scale factors. https://www.cancerimagingarchive.net/collection/ucsf-pdgm/

2. TCIA - CFB-GBM

The Cancer Imaging Archive. CFB-GBM cohort, version 4 updated 11 September 2026. Includes variable MRI, ADC, CT, RTDOSE and tumour masks. https://www.cancerimagingarchive.net/collection/cfb-gbm/

3. U-Net

Ronneberger O, Fischer P, Brox T. U-Net: Convolutional Networks for Biomedical Image Segmentation. MICCAI 2015. https://arxiv.org/abs/1505.04597

4. nnU-Net

Isensee F, Jaeger PF, Kohl SAA, Petersen J, Maier-Hein KH. nnU-Net: a self-configuring method for deep learning-based biomedical image segmentation. Nature Methods. 2021;18:203-211. https://www.nature.com/articles/s41592-020-01008-z

5. nnU-Net V2 dataset format

MIC-DKFZ. Dataset and input format reference: DatasetXXX_Name, imagesTr, labelsTr, optional imagesTs and dataset.json. https://github.com/MIC-DKFZ/nnUNet/blob/master/documentation/reference/dataset-format.md

6. MONAI Core 1.6.2

Project MONAI. MONAI 1.6.2 package release and metadata; released 18 November 2026. https://pypi.org/project/monai/1.6.2/

7. MONAI nnUNetV2Runner

Project MONAI. Applications documentation describing nnUNetV2Runner and nnunetv2 dependency requirements. https://monai.readthedocs.io/en/1.6.2/apps.html

8. Cornerstone3D

Cornerstone. Documentation for web-based medical-image viewing, volume viewports and tools. https://www.cornerstonejs.org/docs/getting-started/overview/

9. VTK.js

Kitware. VTK.js documentation for web-based scientific visualisation. https://kitware.github.io/vtk-js/docs/

10. matRad

Krayenbuehl J, et al. matRad documentation. Open-source research and educational radiotherapy planning system. https://matrad.readthedocs.io/en/latest/
