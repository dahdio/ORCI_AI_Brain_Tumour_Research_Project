# AI-LATS Stage-2 Institutional Validation Protocol — Ocean Road Cancer Institute (ORCI)

**Document Version:** 1.0 (Phase 10 Final Deliverable)  
**Date:** 17 December 2026  
**Scope:** Ethical, regulatory, technical, and clinical-physics transition from **Stage-1 Public TCIA In-Silico Research** to **Stage-2 Local Institutional Validation at ORCI (Dar es Salaam, Tanzania)**  
**Regulatory Status:** Research Prototype Only — **NOT** cleared for autonomous clinical diagnosis or clinical radiotherapy treatment delivery.

---

## 1. Governance Boundary Between Stage 1 and Stage 2

| Dimension | Stage 1 (Completed Prototype) | Stage 2 (ORCI Institutional Validation) |
| :--- | :--- | :--- |
| **Data Source** | Public de-identified TCIA cohorts (`UCSF-PDGM v5`, `CFB-GBM v4`) | Retrospective & prospective approved ORCI adult GBM MRI + Planning CT/RT cohorts |
| **PostgreSQL `access_tier`** | `public_open` / `public_controlled` | **`institutional_restricted`** (`cloud_export_allowed = FALSE`, hard-enforced by DB `CHECK` + FastAPI `HTTP 403`) |
| **Compute Location** | Windows 11 local + Google Colab GPU/CPU via signed manifests | **100% On-Premise ORCI Server / Air-Gapped LAN Workstation** (ZERO Google Drive / Colab export of patient data) |
| **Message Broker** | Memurai Developer 4.3.2 (Windows development) | **Native Linux Redis 7.2+ (AOF persistence + TLS + ACLs)** on Ubuntu 24.04 LTS |
| **Clinical Role** | In-silico methodological feasibility | Offline retrospective observer & medical-physics shadow-mode validation only |

---

## 2. Institutional Ethics, Data Protection & Regulatory Approvals

Before ingesting a single ORCI patient scan into AI-LATS, the study team MUST complete and archive the following approvals (`datasets.approval_reference` in PostgreSQL):

1. **ORCI Institutional Research Ethics Committee (IREC) & Academic Directorate Approval:** Formal protocol submission referencing AI-LATS `protocol_v1.md`, Stage-1 CLAIM 2024 audit, and non-interventional shadow-mode design.
2. **National Health Research Ethics Committee (NatHREC / NIMR) Clearance** (where required for multi-center or national cancer-registry linkage).
3. **Tanzania Personal Data Protection Act (2022) Compliance:**
   - Data Processing Impact Assessment (DPIA) confirming zero cross-border transfer of identifiable medical records (`cloud_export_allowed = FALSE`).
   - Role-based access control (RBAC), encrypted PostgreSQL storage (`pgcrypto` + OS disk encryption), and immutable audit trail of every access and review event.
4. **Waiver of Consent / Informed Consent Protocol:** Explicit retrospective waiver for archived de-identified imaging or written informed consent for any prospective DWI/ADC acquisition standardization arm.

---

## 3. On-Premise DICOM De-Identification Protocol (Zero Cloud Leakage)

All ORCI DICOM studies MUST pass through an **on-premise staging zone** inside the ORCI network before entering `AI-LATS` storage:

1. **DICOM Standard PS3.15 Basic Application Level Confidentiality Profile** (e.g., via `CTP / RSNA Clinical Trial Processor` or `pydicom` deterministic institutional script):
   - Strip direct identifiers (`PatientName`, `PatientID`, `PatientBirthDate`, `InstitutionAddress`, `ReferringPhysicianName`, `AccessionNumber`, `StudyDate` shifted consistently per subject).
   - Remap `PatientID` → pseudonymous study ID (`ORCI-GBM-XXXX`) with the re-identification linkage table stored **offline** in a locked ORCI Principal Investigator vault (never in AI-LATS PostgreSQL or Git).
   - Regenerate `StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`, and `FrameOfReferenceUID` consistently across linked MRI, Planning CT, `RTSTRUCT`, `RTPLAN`, and `RTDOSE` series so intra-patient spatial linkage is preserved!
2. **Burned-In Pixel PHI & Facial Defacing Check:**
   - Reject or mask secondary-capture screenshots containing burned-in text.
   - Apply skull-stripping / defacing only after preserving the full cranial planning CT required for photon attenuation and beam path transport!
3. **Enforced Software Guardrail:** Register the ORCI dataset in PostgreSQL with `access_tier = 'institutional_restricted'` and `cloud_export_allowed = FALSE`. As verified by Tier 4 adversarial tests (`test_adversarial_8_and_9`), PostgreSQL rejects setting `cloud_export_allowed = TRUE` via `ck_datasets_no_cloud_export_restricted`, and FastAPI rejects any Colab manifest export with `HTTP 403`.

---

## 4. Local ORCI MRI DWI/ADC Acquisition & Physical Scaling Audit

Because ADC intensity scaling varies substantially across MRI vendors and reconstruction pipelines, **Stage 2 MUST NOT assume `1e-6` scaling**:

1. **Scanner & Sequence Inventory:** Record vendor, field strength (1.5T vs 3.0T), DWI b-values (minimum $b = 0$ and $b = 1000\text{ s/mm}^2$), gradient directions, slice thickness, and distortion-correction settings per ORCI scanner.
2. **Physical Unit & Private Tag Verification:**
   - Inspect DICOM `RescaleSlope` `(0028,1053)`, `RescaleIntercept` `(0028,1052)`, `RealWorldValueMappingSequence` `(0040,9096)`, and vendor-specific ADC scale factors (e.g., Philips `2005,100E`, Siemens CSA headers, GE `0043,1039`).
   - Verify calibrated normal-appearing white matter (NAWM) ADC falls within physiological reference bounds ($0.65\text{–}0.85 \times 10^{-3}\text{ mm}^2/\text{s}$) and CSF falls within ($2.6\text{–}3.2 \times 10^{-3}\text{ mm}^2/\text{s}$).
   - Run an ice-water or NIST/QIBA diffusion phantom QA check ($D_{\text{water}, 0^\circ\text{C}} \approx 1.10 \times 10^{-3}\text{ mm}^2/\text{s}$) to establish baseline accuracy and test-retest repeatability!
3. **Hard Software Gate:** Any ORCI scan lacking a verified per-exam calibration entry (`calibration_status = 'verified'`) remains hard-blocked (`HTTP 403`) from E03 ADC habitat analysis.

---

## 5. Clinical Multidisciplinary Review Workflow (Shadow-Mode)

1. **Segmentation Audit (Radiation Oncologist + Neuroradiologist):**
   - Independent review of AI-predicted masks (`E01 nnU-Net V2` / `E02 SegResNet`) inside the AI-LATS Cornerstone3D MPR workstation using versioned `review_status` (`approved` / `flagged` / `rejected`) and non-destructive `expert_edited` child versions.
   - Quantify inter-observer variability and domain-shift performance (`Dice`, `HD95 mm`, `Surface Dice`) against local ORCI clinical GTV/CTV contours.
2. **Habitat & Candidate BTV Plausibility Review:**
   - Inspect Plotly.js calibrated ADC histograms and VTK.js 3D surfaces; record spatial overlap with enhancing tumour, necrosis/resection cavity, and critical serial OARs (`Brainstem`, `OpticChiasm`, `OpticNerve_L/R`).
   - Maintain strict terminology: **Candidate Low-ADC Habitat / Imaging-Derived BTV** (never histologically confirmed high cellularity without stereotactic biopsy correlation).
3. **Medical Physics Dosimetric Shadow Audit:**
   - Compare **Entity 1 (ORCI Clinical Delivered `RTDOSE`)** vs. **Entity 2 (Plan A Conventional)** vs. **Entity 3 (Plan B ADC-SIB)** strictly offline; enforce zero OAR constraint violations (`infeasible_oar_violation` hard block) and cross-check every case in **3D Slicer + SlicerRT**.

---

## 6. Production Infrastructure Migration: Windows Memurai → Linux Redis 7

Stage 1 used **Memurai Developer 4.3.2** on Windows 11 Pro to keep local laptop setup lightweight. For Stage-2 on-premise deployment at ORCI:

| Component | Stage-1 Dev (Windows 11) | Stage-2 ORCI On-Premise Server (Ubuntu 24.04 LTS) |
| :--- | :--- | :--- |
| **Queue / Streams Broker** | Memurai Developer 4.3.2 (`127.0.0.1:6379`) | **Redis 7.2+ (`redis-server`)** bound to loopback/private VLAN, `appendonly yes`, `requirepass` + Redis ACL user, TLS enabled |
| **Database** | Native PostgreSQL 19 (`C:\Program Files\PostgreSQL\19\data`) | **PostgreSQL 16/19 on Linux RAID/ZFS** with nightly encrypted `pg_dump` backups + WAL archiving |
| **AI & RT Compute** | Google Colab Pro (public data only) | **On-premise NVIDIA GPU workstation (≥24 GB VRAM)** + local GNU Octave 8.4 / `matRad v3.2.3` (or licensed clinical TPS research seat) |
| **Code Compatibility** | `redis-py` + Redis Streams (`XADD`/`XGROUP`/`XREADGROUP`/`XACK`/`XAUTOCLAIM`) | **Zero application code rewrite required** — swap `AILATS_REDIS_URL` to `rediss://user:pass@127.0.0.1:6379/0` |

---

## 7. Local Radiotherapy TPS Interoperability Requirements

To validate Candidate BTV plans against ORCI's clinical Treatment Planning System (e.g., **Varian Eclipse**, **Elekta Monaco**, or **RayStation**):

1. **CT & Structure Exchange:** Export CT-grid-aligned Candidate BTV and OARs via AI-LATS's DICOM `RTSTRUCT` exporter (`pipelines/export/rtstruct_exporter.py`, verified LPS `CLOSED_PLANAR` contours, consistent `FrameOfReferenceUID`).
2. **Independent 3D Slicer + SlicerRT Gate:** Before importing any research `RTSTRUCT` into a TPS research workspace, verify 3-plane overlay alignment (`≤ 1 voxel` / `≤ 1 mm` geometric error) and DVH concordance (`≤ 0.50 Gy` / `≤ 1.0%`) in 3D Slicer + SlicerRT (`DoseResult.slicerrt_cross_checked = TRUE`).
3. **TPS Research Workspace Isolation:** Import AI-LATS research contours **strictly into an offline / research TPS patient sandbox**, never into an active clinical treatment record or record-and-verify (R&V) queue (`ARIA` / `MOSAIQ`).
4. **End-to-End Dosimetric QA (Future Prospective Phase):** Any future clinical trial translation would require dedicated prospective ethics approval, phantom film/ion-chamber/ArcCHECK delivery QA, and formal national medical-device regulatory clearance.
