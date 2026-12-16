---
title: "AI-LATS — Complete Web Application UI/UX Design Blueprint"
subtitle: "18-page research workstation specification | Soft UI + restrained Neumorphism"
author: "AI-LATS Project Documentation"
date: "16 December 2026"
version: "Design Blueprint 1.0"
---

# Document status and purpose

**Status:** Design specification for planning and subsequent wireframing. This document does not represent an implemented application or validated clinical software.

**Scope:** The complete browser-based AI-LATS research workstation, including its global navigation, visual system, 18 pages, scientific workflow gating, interaction rules, technical page responsibilities, and phased delivery sequence.

**Architecture alignment:** This design follows the frozen AI-LATS Rev 2.1.1 architecture:

- Windows 11 Pro local development; no local Docker, Podman, WSL2, Hyper-V, or virtual machines.
- Native PostgreSQL 16 as the authoritative metadata and provenance database.
- Native Windows Memurai Developer 4.3.2 for local Redis-compatible dispatch and coordination, using `redis-py` and Redis Streams; PostgreSQL remains the durable source of truth.
- Google Drive as the persistent research artifact archive.
- Google Colab through Google AI Pro for GPU and CPU research execution, with temporary staging under `/content/work/`.
- GNU Octave and matRad v3.2.3 as the initial radiotherapy research execution environment, subject to compatibility and representative planning verification.
- React, Vite, TypeScript, Cornerstone3D, VTK.js, and Plotly.js for the browser workstation and visual analytics.

The UI must reflect the status of verified data and computation. It must not manufacture segmentation metrics, ADC values, BTV volumes, dose distributions, TCP improvements, or clinical claims.

# Executive design direction

AI-LATS should be designed as a **premium medical-imaging research workstation** combining an accessible Soft UI / restrained Neumorphism application shell, precise flat scientific data components, and dark high-contrast imaging canvases.

It is not a conventional hospital PACS and not merely an AI analytics dashboard. It is a case-centred research environment that follows this scientific workflow:

**Imaging → Geometry QC → Segmentation → ADC Habitat Analysis → Candidate BTV → Radiotherapy Simulation → Comparative Evaluation → Research Reporting.**

Every page should answer three questions:

1. Which research case, dataset, timepoint, and artifact version is being viewed?
2. What evidence and processing steps produced the information displayed?
3. Is the next operation scientifically and technically permissible?

The four supplied application screenshots and the external references listed at the end are visual inspiration only. They are not sources of AI-LATS experimental results or evidence of clinical performance.

# 1. Analysis of the four visual references

## 1.1 Segmentation and ADC habitat reference

**Useful patterns**

- Persistent left navigation.
- Case context in the upper header.
- A visible workflow progress indicator.
- Side-by-side AI segmentation and ADC habitat views.
- A dedicated metrics panel.
- Review and report actions.

**AI-LATS adaptation**

Move training-loss curves and cross-validation plots out of the case-level segmentation screen. Those are experiment-level or model-level information and belong in the Experiments and Model Registry pages.

The case-level segmentation page should concentrate on the actual case, its masks, geometry, metrics, provenance, and research review status.

## 1.2 Radiotherapy plan comparison reference

**Useful patterns**

- Synchronized Plan A and Plan B views.
- Dose-difference visualization.
- Isodose overlays.
- Cumulative dose-volume histograms (DVHs).
- OAR constraint tables.
- Comparative metrics and export controls.

**AI-LATS adaptation**

E04 must distinguish three entities:

1. Original clinical `RTDOSE` used for retrospective dose inspection and alignment checks.
2. Newly optimized matRad Plan A: conventional anatomical reference.
3. Newly optimized matRad Plan B: ADC-guided simultaneous integrated boost research scenario.

The clinical dose must never be silently treated as Plan A. Clinical delivered dose and newly generated research plans must have distinct identifiers, provenance, and visual labels.

## 1.3 Multiplanar imaging and analytics reference

This is the preferred reference for the main Imaging Workstation.

Retain:

- Multiple synchronized viewports.
- MRI and ADC display.
- 3D reconstruction.
- An analytics / inspection panel.
- Image-level controls.
- Persistent case identity.

Improve it with configurable viewport layouts rather than forcing every researcher into a crowded four-panel arrangement.

## 1.4 Conventional PACS interaction reference

Use the interaction organization, not the modality-specific details:

- Study or series selection on the left.
- Large image viewport in the centre.
- Contextual tools on the right.
- Measurements and annotations.
- Image-level settings.

Do not reproduce chest-radiograph-specific functions or patient-identifying information from the reference.

## 1.5 Scientific honesty for all sample screens

Some values in the supplied visual examples are illustrative and must not become AI-LATS results. In particular:

- The screenshots refer to matRad v3.1 in places; the frozen AI-LATS research configuration is matRad v3.2.3, subject to verification.
- Example Dice scores, BTV volumes, TCP changes, OAR doses, and other displayed values are not established AI-LATS findings.
- Low ADC must not be described as histologically confirmed high cellularity.
- Use **Candidate Low-ADC Habitat / Imaging-Derived BTV**.
- Use `Not available`, `Not evaluated`, `Not verified`, or `Not parameterized` when evidence is absent. Do not display fabricated zeros or success states.

# 2. Visual identity: Soft UI and restrained Neumorphism

## 2.1 Design direction

Use a hybrid approach:

**Soft Neumorphism for the application shell + flat, precise components for scientific information + dark imaging canvases for medical images.**

Pure neumorphism is inappropriate for every component because it can reduce the visual distinction between controls, backgrounds, and content. Image viewports have a different purpose: maximize image visibility and minimize distraction.

The intended result is calm, precise, modern, and premium without compromising scientific readability or accessibility.

## 2.2 Colour tokens

These are proposed starting tokens and must be contrast-tested before implementation.

### Primary application surfaces

| Token | Colour | Intended use |
|---|---|---|
| Canvas | `#EEF2F6` | Main application background |
| Surface | `#F8FAFC` | Cards and content panels |
| Border | `#DCE4EC` | Dividers and panel boundaries |
| Text | `#1B2938` | Primary text |

### Brand and interaction colours

| Token | Colour | Intended use |
|---|---|---|
| Primary teal | `#167D83` | Primary actions and active states |
| Blue | `#3478A5` | Secondary information and links |
| Soft teal | `#D9F1EE` | Soft active backgrounds |
| Soft blue | `#E6EDF4` | Secondary panel surfaces |

### Imaging workspace

| Token | Colour | Intended use |
|---|---|---|
| Viewport | `#070D14` | Image canvas |
| Toolbar | `#131F2B` | Imaging controls |
| Overlay panel | `#263747` | Contextual image panels |
| Secondary text | `#A7BAC8` | Viewport annotations and metadata |

## 2.3 Neumorphic surfaces

Suggested elevated-panel shadow:

```css
box-shadow:
  7px 7px 16px rgba(150, 163, 178, 0.16),
  -7px -7px 16px rgba(255, 255, 255, 0.85);
```

Use inset shadows only for selected pressed or recessed controls.

| Component | Appearance |
|---|---|
| Main application background | Soft neutral grey |
| Navigation sidebar | Light raised panel |
| Dashboard cards | Subtle elevation and thin border |
| Search field | Light recessed surface with visible border |
| Primary button | Filled teal, not shadow-only |
| Secondary button | Soft raised surface |
| Active sidebar item | Light teal fill and teal accent line |
| Data table | Flat surface with clear row dividers |
| Scientific image viewer | Near-black background |
| Image toolbars | Dark slate, clearly separated |

Do not apply neumorphism to every component. Two or three levels of visual depth are sufficient.

## 2.4 Typography and spacing

Recommended typeface: Inter or a similarly readable sans-serif family.

| Element | Suggested size / weight |
|---|---|
| Page title | 24–28 px, semibold |
| Section heading | 16–18 px, semibold |
| Card title | 14–15 px, semibold |
| Body | 14 px |
| Table | 13–14 px |
| Image annotation | 12–13 px |
| Metadata | 12–13 px |
| Major numerical metrics | 24–30 px |

Use tabular numerals for measurements, DVH metrics, volumes, coordinates, and statistical values. Use a consistent 4 px spacing scale, with 12, 16, 24, and 32 px as the main layout intervals.

# 3. Global application layout

Every page should share the same foundation.

## 3.1 Global shell

### Top application header

- AI-LATS logo and product name.
- Product descriptor: **Medical Imaging Research Workstation**.
- Environment indicator, such as `Research environment`.
- Global search where appropriate.
- Notifications.
- Settings / user menu.

### Persistent case context

When a case is selected, show:

- Pseudonymous case identifier.
- Source dataset.
- Timepoint.
- Active experiment or model version where relevant.
- Available imaging modalities.
- Geometry QC status.
- ADC calibration status.
- Current segmentation model version.
- Active BTV version.
- Radiotherapy eligibility.

Never display a metric without identifying the case and artifact / model version that produced it.

### Persistent research disclaimer

Use a compact banner:

> Research prototype · In-silico simulation · Not intended for clinical treatment decisions.

Make this especially visible on radiotherapy pages.

## 3.2 Left navigation

### Workspace

1. Dashboard
2. Cases
3. Imaging
4. Segmentation
5. ADC Habitat
6. Candidate BTV
7. Radiotherapy
8. Plan Comparison

### Research Management

9. Cohorts & Data
10. Experiments
11. Model Registry
12. Jobs & Compute
13. Reports

### System

14. Settings and Audit

The sidebar should support expanded and collapsed modes and must not consume excessive width from the imaging viewports.

## 3.3 Case workflow stepper

Show the workflow bar throughout case-specific screens.

| Stage | Possible status |
|---|---|
| Imaging | Available / Missing |
| Geometry QC | Passed / Failed / Pending |
| Segmentation | Not run / Running / Complete / Failed |
| ADC habitat | Not run / Running / Complete / Failed |
| Candidate BTV | Draft / Validated / Rejected |
| RT eligibility | Blocked / Eligible |
| matRad plan | Not submitted / Awaiting runner / Running / Complete / Failed |
| Comparison | Available / Not available |

A skipped or unavailable step must not look like a completed step.

# 4. Complete page-by-page design specification

The application is organized into 18 pages. Some are primary navigation pages; others are case-level workspaces or research-management screens.

## Page 01 — Dashboard

**Navigation group:** Workspace  
**Purpose:** Give the researcher an overview of the project without requiring individual case navigation.

### Layout

**Top summary cards**

| Card | Information |
|---|---|
| Total imported cases | Imported subjects and cases |
| Segmentation progress | Completed / eligible cases |
| ADC-ready cases | Cases with verified calibrated ADC |
| RT re-optimization eligible | Cases passing the RT planning input gate |

All figures must be calculated from PostgreSQL. Show denominators and eligibility definitions.

**Middle area**

- Left: research pipeline overview for E01, E02, E03, and E04.
- Right: recent activity feed.

Recent activity examples:

- Case imported.
- Geometry QC completed.
- Segmentation finished.
- BTV version created.
- Colab job result imported.
- RT calculation failed.

**Bottom area**

- Recent cases.
- Failed QC cases requiring review.
- Jobs currently running.
- Recent experiment results.
- Storage and service health.

### Interactions

Clicking a summary metric opens the corresponding filtered Cases view. For example, selecting `ADC-ready cases` opens Cases with the ADC eligibility filter applied.

### Exclusions

Do not include fabricated accuracy scores, fictional clinical benefits, or unverified training progress.

## Page 02 — Cases / Research Case Worklist

**Navigation group:** Workspace  
**Purpose:** Locate and manage research cases.

### Top controls

- Page title.
- Search by case or subject pseudonym.
- Dataset selector.
- Timepoint selector.
- Filter control.
- Import manifest action.

### Summary strip

- Total cases.
- Segmentation eligible.
- ADC eligible.
- RT inspection eligible.
- RT re-optimization eligible.

### Main table

| Column | Description |
|---|---|
| Case ID | Pseudonymous identifier |
| Dataset | UCSF-PDGM, CFB-GBM, etc. |
| Timepoint | Baseline or follow-up |
| Modalities | Available MRI sequences |
| Geometry QC | Pass / Fail / Pending |
| Segmentation | Status |
| ADC | Calibration and analysis status |
| BTV | Version and status |
| RT eligibility | Status |
| Updated | Last event |

### Filters

Dataset, eligibility, missing modalities, failed QC, experiment, and processing status.

Selecting a case opens its Case Overview page.

## Page 03 — Case Overview

**Purpose:** Provide the complete research identity and status of one case.

### Tabs

`Overview | Imaging | Segmentation | ADC | BTV | Radiotherapy | Provenance`

### Main components

**Case summary**

- Dataset and external subject ID.
- Timepoint.
- Diagnosis metadata where supplied.
- Imaging series inventory.
- Case readiness flags.

**Processing timeline**

Show when each transformation or analysis occurred, including version and output artifact.

**Data completeness**

Show required inputs and their presence or absence.

**Artifact lineage**

```text
Original ADC
   |
   v
ADC calibration
   |
   v
Tumour domain mask
   |
   v
Q25 habitat result
   |
   v
Candidate BTV
   |
   v
RT planning input
```

**Actions**

- Open Imaging.
- Start segmentation.
- Open ADC analysis.
- Inspect BTV.
- Review RT eligibility.

The page must explain why an operation is unavailable.

## Page 04 — Imaging Workstation

**Navigation group:** Workspace  
**Status:** Core visual workspace and one of the four signature experiences.

### Recommended layout

- Top toolbar: case identifier, sequence, layout, reset, export view.
- Left panel: series browser.
- Centre: synchronized image viewports.
- Right panel: inspector.
- Bottom status: slice, physical position, orientation, window/level, and load status.

### Left panel — Series browser

Show available sequences with:

- Series name.
- Modality.
- Voxel dimensions.
- Pixel spacing.
- Availability.
- Loading state.

Expected series may include T1, T1ce, T2, FLAIR, calibrated ADC, and masks, depending on the case.

### Central viewer

Default layout: three orthogonal MPR viewports (axial, sagittal, coronal).

Optional layouts:

- One large viewport.
- Two-up comparison.
- Three-plane MPR.
- Four-panel research layout.
- MPR plus 3D reconstruction.

### Top toolbar

- Pan.
- Zoom.
- Slice scroll.
- Window/Level.
- Crosshair.
- Length measurement.
- ROI measurement.
- Segmentation visibility.
- ADC overlay.
- Reference-line control.
- Reset orientation.
- Screenshot capture.

### Right inspector

**Layers:** MRI, ADC, reference mask, predicted mask, and derived BTV.  
**Measurements:** ROI dimensions, volumes, and statistics.  
**Geometry:** voxel spacing, orientation, affine, coordinate system, and registration status.  
**Metadata:** source-series details and processing provenance.

### Performance requirements

- Do not automatically load every sequence and every derived volume.
- Load the active study / sequence as needed.
- Release unused volume and viewport resources.
- Preserve physical-coordinate synchronization across viewports.
- Verify orientation and L/R correctness using an asymmetric geometric phantom.

Cornerstone3D is the planned primary image-viewer technology. Its current capabilities and exact APIs must be confirmed against the pinned version during implementation.

## Page 05 — AI Segmentation Workspace

**Experiments:** E01 / E02  
**Purpose:** Inspect, compare, and evaluate AI-generated anatomical tumour masks.

### Header

- Case identifier.
- Model version.
- Input sequences.
- Inference status.
- Review status.

### Main left area — Comparison viewer

Modes:

1. AI prediction.
2. Reference mask.
3. Overlay.
4. Difference map.

Views must be synchronized in physical coordinates.

### Main right area — Segmentation results

- WT Dice.
- TC Dice.
- ET Dice.
- NCR/NET metrics where applicable.
- HD95 in mm.
- Surface Dice.
- Volume discrepancy.
- Sensitivity and specificity.

### Segmentation configuration

- Model architecture.
- Checkpoint identifier.
- Checkpoint SHA-256.
- Input channels.
- Preprocessing version.
- Inference configuration.
- Output geometry status.

### Review panel

- Confirm visual alignment.
- Record reviewer notes.
- Flag questionable regions.
- Mark research review complete.
- Create a new immutable annotation version where editing is implemented.

Training curves and cross-validation charts belong in Experiments and Model Registry, not on this case-level screen.

## Page 06 — ADC Habitat Analysis

**Experiment:** E03  
**Purpose:** Analyze calibrated physical ADC values within a selected tumour domain.

### A. Analysis configuration

- Selected calibrated ADC artifact.
- ADC calibration status.
- Analysis domain.
- Segmentation version.
- Necrosis-exclusion availability.
- Percentile method.
- K-means method.
- Random seed.

### Analysis domains

| Domain | Meaning |
|---|---|
| WT | Whole tumour |
| TC | Tumour core |
| ET | Enhancing tumour |
| Necrosis-excluded core | Only where source labels distinguish necrosis from non-enhancing tumour tissue |

Do not claim necrosis exclusion where the source labels combine necrosis and non-enhancing tumour.

### B. Imaging viewport

Show MRI and ADC with the selected tumour-domain overlay.

### C. ADC distribution

Display:

- Histogram.
- Q10.
- Q20.
- Q25.
- K-means centroids.
- Voxel counts.
- Distribution statistics.

### D. Habitat comparison

| Metric | Q25 | K-means H1 |
|---|---|---|
| Volume | Actual result | Actual result |
| Voxel count | Actual result | Actual result |
| Mean ADC | Actual result | Actual result |
| Median ADC | Actual result | Actual result |
| Connected components | Actual result | Actual result |

Also display Dice, IoU, and volume difference as **inter-method agreement**. Never describe this agreement as histological accuracy.

Do not put radiotherapy DVHs on this page. E03 is a quantitative-imaging experiment; dose evaluation belongs in E04.

## Page 07 — Candidate BTV Review

**Experiment:** E03 output  
**Purpose:** Inspect the derived imaging-based target before radiotherapy eligibility assessment.

### Layout

- Left: synchronized MPR viewer showing tumour mask and candidate BTV.
- Centre: VTK.js 3D reconstruction of tumour and candidate habitat.
- Right: BTV metrics and validation.

### Required metrics

- Tumour volume.
- Candidate BTV volume.
- BTV percentage of tumour.
- Pre-filter candidate volume.
- Post-filter candidate volume.
- Connected-component count.
- Smallest component volume.
- Centroid.
- Containment validation.

### Parameter panel

- Selected domain.
- Q25/Q20/Q10 or selected K-means habitat.
- Minimum component size.
- Filtering parameters.
- Derivation rule.

### Actions

- Generate new BTV version.
- Compare versions.
- Inspect removed components.
- Mark spatial validation complete.
- Export research artifact.

Show an explicit containment result. A 100% containment result is geometric validation, not biological validation.

When BTV parameters change, mark downstream radiotherapy plans as linked to an older BTV version.

## Page 08 — Cohorts & Data Management

**Navigation group:** Research Management  
**Purpose:** Manage datasets and scientific availability.

### Dataset cards

- UCSF-PDGM.
- CFB-GBM.
- Burdenko-GBM-Progression.
- QIN-GBM, if acquired.

### Dataset overview table

| Information | Content |
|---|---|
| Collection name | Dataset |
| DOI | Official DOI |
| Version | Source version |
| Licence | Applicable licence |
| Access tier | Public open / controlled / institutional |
| Modalities | MRI / CT / RT |
| Subject count | Verified count |
| Cloud export | Allowed / blocked / pending |

### Patient-Level Availability Matrix

This is especially important for CFB-GBM.

Columns should include T1Gd, FLAIR, ADC, CT, GTV, RTSTRUCT, OARs, RTPLAN, and RTDOSE.

Filters:

- MRI eligible.
- ADC eligible.
- Clinical dose inspection eligible.
- Replanning eligible.
- Missing RT structures.
- Missing beam-plan references.

Do not equate marginal modality counts with the number of subjects having the full required intersection.

## Page 09 — Data Ingestion & QC Review

**Purpose:** Inspect incoming data quality and resolve exclusion conditions.

### Layout

- Left: cases requiring attention.
- Centre: QC results and geometry review.
- Right: detailed diagnostics.

### Validation areas

1. File integrity.
2. Metadata completeness.
3. Modality availability.
4. Orientation.
5. Affine compatibility.
6. Spacing.
7. ADC scaling.
8. Finite voxel percentage.
9. Registration.
10. Mask compatibility.

### Failure codes

`MISSING_ADC_SCALE`, `AFFINE_MISMATCH`, `NON_FINITE_ADC`, `MISSING_REQUIRED_CHANNEL`, `INVALID_GEOMETRY`.

### Outcomes

- Pass QC.
- Exclude with reason.

An excluded case remains in the cohort record. It must not silently disappear.

## Page 10 — Radiotherapy Eligibility & Registration

**Experiment:** E04 eligibility gate  
**Purpose:** Determine whether a case has sufficient validated information for an in-silico radiotherapy research simulation.

This page is separate from Plan Comparison.

### Eligibility panel

| Requirement | Status |
|---|---|
| Planning CT | Available / Missing |
| Target structures | Verified / Missing |
| OAR structures | Verified / Missing |
| Candidate BTV | Available / Missing |
| MRI-to-CT registration | Verified / Pending |
| Beam model | Defined / Missing |
| Prescription | Defined / Missing |
| Clinical RTDOSE | Available / Missing |

Keep these readiness flags independent:

- `segmentation_ready`
- `adc_ready`
- `dose_inspection_ready`
- `rt_reopt_ready`
- `clinical_plan_reconstruction_ready`

### Central registration viewer

Show synchronized MRI, planning CT, transferred tumour mask, candidate BTV, and brainstem / optic structures where available.

Display:

- Registration transform.
- Registration direction.
- Registration method.
- Geometry QA.
- Available landmark or other validation metrics.
- Interpolation method.

### Right-side eligibility result

Explain every blocked condition. Example:

> Re-optimization blocked: Planning CT is available, but a validated optic chiasm structure is missing.

Use the action label **Create research planning configuration**, not `Approve treatment`.

## Page 11 — matRad Planning Setup

**Purpose:** Configure two controlled, matched in-silico plans.

Use a structured wizard or multi-section form.

### Section 1 — Planning dataset

- Planning CT.
- Target structures.
- OAR structures.
- Registered BTV.
- Geometry validation result.

### Section 2 — matRad configuration

- matRad version: 3.2.3.
- GNU Octave version.
- Photon beam model.
- Machine configuration.
- Beam geometry.
- Dose-grid resolution.
- Calculation and optimization settings.

### Section 3 — Plan A

Conventional anatomical prescription.

### Section 4 — Plan B

Same main target prescription and OAR limits, with the additional candidate-BTV boost objective.

### Section 5 — Pairing verification

Before submission, verify:

- CT identical.
- Base structures identical.
- Beam setup identical.
- Dose grid identical.
- OAR constraints identical.
- Optimization configuration matched.
- BTV artifact hash recorded.

Label the 3 mm isotropic dose grid as the initial research configuration. Allow finer-grid sensitivity testing where feasible.

**Primary action:** `Submit paired matRad research run`.

## Page 12 — Radiotherapy Job Monitor

**Purpose:** Monitor Colab CPU / Octave / matRad execution. This page is separate from Plan Comparison.

### Display

- Job ID.
- Case ID.
- Plan A status.
- Plan B status.
- Colab environment.
- Octave version.
- matRad release.
- Memory telemetry.
- Elapsed time.
- Current calculation stage.
- Logs.
- Input manifest.
- Result manifest.
- Checksums.

### Job statuses

`Awaiting Colab Runner`, `Staging Inputs`, `Calculating Dose`, `Optimizing`, `Uploading Results`, `Verifying Outputs`, `Completed`, `Failed`.

Clearly show Colab runtime disconnection or resource exhaustion.

Never display `Completed` merely because an output file exists. The result must be imported, verified, and registered in PostgreSQL first.

## Page 13 — Plan Comparison

**Experiment:** E04 evaluation workspace  
**Purpose:** Compare clinical reference dose and paired matRad research plans without conflating their origins.

### Header

- Case.
- Planning run.
- matRad version.
- Plan A / Plan B identifiers.
- Dose grid.
- OAR validation state.

### Left — Dose visualization

Switch between:

- Clinical RTDOSE reference.
- Plan A.
- Plan B.
- Plan A vs Plan B.
- Dose difference.

Use identical dose scales when comparing Plan A and Plan B.

### Right — Comparative analytics

- Cumulative DVH.
- Differential DVH.
- BTV dose metrics.
- PTV dose metrics.
- Normal brain metrics.
- OAR constraints.

### Paired results table

| Metric | Plan A | Plan B | Difference |
|---|---|---|---|
| PTV D95 | Measured | Measured | Calculated |
| BTV D95 | Measured | Measured | Calculated |
| Brainstem Dmax | Measured | Measured | Calculated |
| Optic chiasm Dmax | Measured | Measured | Calculated |
| Normal brain Vx | Measured | Measured | Calculated |

Include PASS/FAIL constraint results and their actual constraint sources.

### TCP panel

- Low parameter scenario.
- Central parameter scenario.
- High parameter scenario.
- Paired ΔTCP.
- Model assumptions.
- Literature references.

### NTCP panel

Display numerical NTCP only when the selected organ, endpoint, and fractionation-appropriate parameters are justified. Otherwise show `Not parameterized`.

Clinical RTDOSE results must remain distinguishable from the two new research plans. Do not provide an `Export to PACS` action in the first prototype; use clearly labelled research-artifact exports.

## Page 14 — Experiments

**Navigation group:** Research Management  
**Purpose:** Control reproducibility of E01–E04.

### Experiment cards

| Experiment | Name | Purpose |
|---|---|---|
| E01 | nnU-Net V2 | Primary anatomical segmentation |
| E02 | MONAI SegResNet | Controlled segmentation comparison |
| E03 | ADC Habitat Analysis | Q25 versus K-means and domain sensitivity |
| E04 | Radiotherapy Evaluation | Clinical reference, matched paired plans, and dosimetry |

Each experiment detail page contains:

- Research objective.
- Hypothesis.
- Cohort criteria.
- Dataset versions.
- Patient-level split manifest.
- Configuration.
- Git commit.
- Software versions.
- Compute environment.
- Results.
- Exclusions.
- Failure analysis.

Do not allow a frozen final experiment configuration to change in place. Create a new experiment version instead.

## Page 15 — Model Registry

**Navigation group:** Research Management  
**Purpose:** Maintain model versions and their provenance.

### Model table

| Field | Description |
|---|---|
| Model ID | Unique version |
| Architecture | nnU-Net V2 / SegResNet |
| Framework | MONAI / nnU-Net |
| Dataset | Training cohort |
| Checkpoint SHA-256 | Artifact integrity |
| Input channels | Model contract |
| Training environment | Colab GPU metadata |
| Validation results | Held-out metrics |
| Status | Candidate / Evaluated / Archived |

A model detail page should show checkpoint information, training configurations, fold results, validation curves, inference metrics, hardware usage, and reproducibility information.

Do not mix global model-training information with individual patient segmentation results.

## Page 16 — Jobs & Compute Center

**Navigation group:** Research Management  
**Purpose:** Monitor local worker, Memurai, and Colab batch jobs.

### Local execution

- Job queue.
- Worker heartbeat.
- PostgreSQL status.
- Memurai status.
- Local task execution.

### Colab execution

- Awaiting runner.
- Export manifest.
- Active execution.
- Result manifest.
- Import verification.

### Failed jobs

- Error code.
- Attempt number.
- Last known stage.
- Retry eligibility.
- Failure log.

### Compute history

- Actual GPU.
- VRAM.
- System RAM.
- Disk capacity.
- Runtime duration.
- Checkpoint transfer.
- Compute environment hash.

This page should explain why Colab work is pending, failed, or successfully imported.

## Page 17 — Research Reports

**Navigation group:** Research Management  
**Purpose:** Produce defensible, reproducible outputs.

### Report categories

- Case reports.
- Segmentation evaluation.
- ADC habitat reports.
- BTV reports.
- Radiotherapy reports.
- Experiment reports.
- Cohort flow reports.

### Required report provenance

Every report should support PDF and JSON manifest output, with:

- Experiment ID.
- Artifact IDs.
- SHA-256.
- Model version.
- Dataset version and DOI.
- Processing configuration.
- Limitations.
- Research-only disclaimer.

Provide a report preview before export.

## Page 18 — Settings, Storage & Audit

**Navigation group:** System  
**Purpose:** Manage local application environment and inspect research provenance.

### Tabs

**Application:** branding, display preferences, and navigation.  
**Storage:** Google Drive OAuth, archive location, cache limit, and checksum verification.  
**Database:** PostgreSQL connection and health.  
**Queue:** Memurai service, Redis Streams connection, and consumer-group state.  
**Colab:** notebook configuration, authentication status, and batch exchange.  
**Research governance:** dataset access tier, export permissions, and policy version.  
**Audit:** history of artifact creation, changes, imports, reviewer actions, and job events.

Secrets must never be displayed in plain text or included in ordinary audit exports.

# 5. Scientific workflow gating and blocked states

The application must not merely display buttons. It must determine whether the next operation is scientifically and technically permissible.

## 5.1 Workflow logic

```mermaid
flowchart TD
    A[Open Case] --> B[Inspect Imaging]
    B --> C{Geometry QC passed?}
    C -->|No| D[QC Review / Exclusion]
    C -->|Yes| E[Run Segmentation]
    E --> F[Evaluate Prediction]
    F --> G{Mask accepted for research analysis?}
    G -->|No| H[Review / Correct / New Version]
    G -->|Yes| I{ADC calibration verified?}
    I -->|No| J[ADC QC / Block]
    I -->|Yes| K[Run Q25 and K-means]
    K --> L[Generate Candidate BTV]
    L --> M{Containment validation passed?}
    M -->|No| N[Reject BTV Version]
    M -->|Yes| O[RT Eligibility]
    O --> P{RT re-optimization inputs complete?}
    P -->|No| Q[Show Missing Requirements]
    P -->|Yes| R[Configure Paired matRad Plans]
    R --> S[Run Colab CPU Job]
    S --> T[Verify Result Manifest]
    T --> U[Plan Comparison]
    U --> V[PDF / JSON Report]
```

## 5.2 Requirements for every blocked state

Every blocked state should explain:

1. What requirement failed?
2. Which artifact or metadata caused the failure?
3. What action can resolve it?

Example:

**ADC analysis blocked**

The selected ADC image has not passed physical-unit calibration verification.

- Required artifact: calibrated ADC in mm²/s.
- Status: verification missing.
- Next action: inspect calibration provenance and complete the ADC QC process.

This is more useful than a disabled button without an explanation.

# 6. Soft-UI interaction and accessibility rules

| UI element | Required behaviour |
|---|---|
| Cards | Subtle elevation and thin border |
| Active buttons | Filled surface or strong accent indicator |
| Pressed buttons | Light inset effect |
| Hover | Slight surface change |
| Focus | Clearly visible focus outline |
| Navigation | Stable locations across all pages |
| Status | Icon + text + colour; never colour alone |
| Tooltips | Explain technical units and abbreviations |
| Tables | Clear row separation and sticky headers where useful |
| Loading | Skeletons and explicit progress states |
| Errors | Clear reason and recovery action |
| Modals | Reserved for deliberate confirmation or detailed configuration |

Use WCAG 2.2 AA as a design target. Small text should generally achieve at least 4.5:1 contrast; significant graphical components and UI boundaries should meet relevant 3:1 requirements. Respect minimum target-size guidance and make frequently used imaging controls larger, approximately 36–44 px where practical.

Apply human-factors principles to reduce use errors for the intended research users and environments. This is a design objective, not a claim that AI-LATS is clinically approved, certified, or a regulated medical device.

# 7. Technical decisions behind the UI

## 7.1 React does not own scientific processing

The frontend should:

- Request analysis jobs.
- Display job states.
- Render artifacts.
- Display metrics returned by the backend.
- Record user review decisions.

The backend owns authoritative records and scientific execution.

## 7.2 Cornerstone3D owns the main image viewer

Use Cornerstone3D for:

- Multiplanar reconstruction.
- Crosshairs.
- Image fusion.
- Segmentation overlays.
- Measurements.
- Synchronized viewports.

Pin and verify the exact release and APIs during implementation.

## 7.3 VTK.js owns 3D representations

Keep scientific NIfTI masks as the authoritative representation. The 3D mesh shown in the browser is a visualization artifact and not a replacement for the underlying voxel mask.

## 7.4 Plotly.js owns quantitative charts

| Page | Charts |
|---|---|
| Dashboard | Cohort and workflow summaries |
| Segmentation | Per-class metric comparisons |
| ADC Habitat | ADC histograms and method distributions |
| Candidate BTV | Volume and component analysis |
| Plan Comparison | DVHs and paired metrics |
| Experiments | Training and evaluation curves |
| Jobs & Compute | Runtime, memory, and GPU telemetry |

## 7.5 Modular viewer architecture

Use one shared viewer engine with workflow-specific modes for imaging, segmentation, ADC analysis, and radiotherapy. This avoids separate, inconsistent image viewers on each page. OHIF's extension-oriented organization is a useful architectural reference, but AI-LATS does not need to adopt the entire OHIF application.

# 8. Page development sequence

Implement pages in alignment with the existing ten-phase scientific roadmap. Do not build screens around results that do not yet exist.

| Implementation phase | Pages to establish |
|---|---|
| Phase 2 | Dashboard shell, Cases, Case Overview, Jobs & Compute |
| Phase 3 | Cohorts & Data, Ingestion / QC Review |
| Phase 4 | Imaging Workstation |
| Phase 5 | Segmentation Workspace, Model Registry |
| Phase 6 | ADC Habitat, Candidate BTV |
| Phase 7 | RT Eligibility, Registration, Planning Setup, RT Job Monitor |
| Phase 8 | Plan Comparison |
| Phase 9 | Experiments, validation, and failure audit |
| Phase 10 | Reports, Settings, and final UI refinement |

# 9. Final design recommendation

## 9.1 Four signature experiences

The four pages that should receive the most design and engineering attention are:

1. **Imaging Workstation:** reliable geometry, synchronized MPR, series management, and layer control.
2. **Segmentation Workspace:** AI prediction versus reference, metrics, geometry, and review provenance.
3. **ADC Habitat:** calibrated ADC distributions, Q25/K-means comparison, and explicit analysis domains.
4. **Plan Comparison:** separate clinical RTDOSE reference and paired matRad plans, DVHs, OAR constraints, and sensitivity-bounded TCP.

These experiences distinguish AI-LATS from an ordinary research dashboard.

## 9.2 Design principles to preserve

- Calm and professional, rather than decorative.
- Soft surfaces, but strong text and control contrast.
- Large scientific viewing areas.
- Consistent case context and workflow progression.
- No invented metrics or misleading clinical claims.
- Clear provenance and validation status.
- Every disabled operation explains why it is blocked and what can resolve it.

## 9.3 Next design deliverable

The next design deliverable should be a complete set of desktop wireframes for all 18 pages. Start with the global application shell and the four signature experiences, then apply the same design system to the remaining pages.

# 10. Visual and technical reference links

The following are the visual and technical references supplied alongside the design brief. They are included as inspiration or items for later technical verification, not as evidence that AI-LATS has implemented or validated the referenced capabilities.

## Visual inspiration

- [MediHub Stroke — JLK Group](https://www.jlkgroup.com/en/medihub_stroke/)
- [TheraPanacea](https://www.therapanacea.us/)
- [OncoSoft article — Elec4](https://www.elec4.co.kr/contents/article_detail?article_idx=34139)
- [Carestream — Extend the Life of Your X-ray Imaging Equipment](https://www.carestreamhealth.com/en/us/campaigns/cybersecurity-campaign/extend-the-life-of-your-x-ray-imaging-equipment)
- [Dribbble — Medical dashboard designs](https://dribbble.com/tags/medical-dashboard-design)
- [DeepHealth — Diagnostic Suite](https://deephealth.com/enterprise-imaging/diagnostic-suite/)
- [Dribbble — PACS design references](https://dribbble.com/search/pacs)
- [RaySearch — RayStation 2024A release article](https://www.itnonline.com/content/raysearch-releases-raystation-2024a)
- [Siemens Healthineers — syngo.via RT Image Suite](https://www.siemens-healthineers.com/)

## Research and domain context

- [Diagnostics — Glioblastoma MRI segmentation study](https://www.mdpi.com/2075-4418/14/11/1066)
- [Glioblastoma overview — Jonathan Sherman, MD](https://jonathanshermanmd.com/conditions/glioblastoma)
- [OncoDaily — IDH-mutant glioma radiotherapy discussion](https://oncodaily.com/oncolibrary/radiotherapy/idh-mutant-glioma)

## Standards and implementation references to verify during development

- WCAG 2.2 accessibility requirements and guidance.
- FDA human-factors guidance applicable to medical-device usability engineering; apply relevant principles as design guidance without claiming AI-LATS regulatory status.
- Cornerstone3D documentation for the pinned viewer release.
- VTK.js documentation for the pinned 3D visualization release.
- Plotly.js documentation for the pinned charting release.
- OHIF architecture documentation as a reference for reusable viewer modules and workflow-specific modes.

---

**End of document**  
**AI-LATS Web Application UI/UX Design Blueprint — Design Blueprint 1.0**
