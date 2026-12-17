# Internal AI-LATS Platform Readiness Checklist (19 Items — Distinct from Official 44-Item CLAIM 2024)

- **Git Commit:** `a3bf137fae181d65a7a88948b02d77d0b2de25ec`
- **Verified Platform Controls:** `18 / 19`
- **Pending Scientific Execution:** `1`

| ID | Section | Requirement | Status | Evidence |
| :--- | :--- | :--- | :---: | :--- |
| `AILATS-R01` | Scope | Research prototype / in-silico scope enforced across UI & reports | **verified** | Persistent banners in React UI & every ReportLab PDF page. |
| `AILATS-R02` | Architecture | PostgreSQL 19 source of truth + Memurai 4.3.2 Redis Streams dispatch | **verified** | ADR-002 updated for PostgreSQL 19.0; 22 tables, composite FKs & outbox verified live. |
| `AILATS-R03` | Governance | Institutional restricted datasets hard-blocked from cloud Colab export | **verified** | PostgreSQL CHECK constraint + FastAPI HTTP 403 proven in Tier 4 adversarial tests. |
| `AILATS-R04` | Cohort | UCSF-PDGM v5 exact patient-level vs exam-level accounting | **verified** | 495 unique subjects / 501 exams -> 368 unique adult IDH-wt GBM patients (133 excluded exams). |
| `AILATS-R05` | Cohort | CFB-GBM v4 three-tier RT readiness separation | **verified** | 264 patients: dose_inspection_ready=194, rt_reopt_ready=0, clin_recon=0. |
| `AILATS-R06` | Splits | Patient-level zero-leakage frozen splits (294 CV + 74 test) | **verified** | ucsf_pdgm_v5_patient_splits_v1.json SHA-256=5a2b0fc796914caea17de1a3d91a3f9b927e84f86d084ae6ded5af32a856b72c. |
| `AILATS-R07` | Imaging | Zero L/R inversion MPR viewer & Drive artifact streaming cache | **verified** | Verified live in Chromium on Asymmetric RAS Phantom & real UCSF-PDGM-0004. |
| `AILATS-R08` | Segmentation | Strict 4-channel anatomical contract (ADC excluded per ADR-004) | **verified** | Dataset501_Glioma builder blocks ADC channel & asserts 4x4 affine roundtrip. |
| `AILATS-R09` | Pilot Staging | 10-case pilot plain .tar archive verified & uploaded to Drive | **verified** | Dataset501_Glioma_pilot10_part001of001.tar (51 files, 113.08 MB, SHA-256 verified). |
| `AILATS-R10` | ADC Physics | Calibrated physical mm^2/s ADC gate (rejects uncalibrated/normalized) | **verified** | HTTP 403 calibration gate + normalized-ADC header guard verified. |
| `AILATS-R11` | Habitats | Parallel Q25/Q20/Q10 vs deterministic 3-cluster K-means (H1<H2<H3) | **verified** | Reported strictly as inter-method agreement; supports reference-mask vs AI-mask provenance. |
| `AILATS-R12` | Candidate BTV | Pre/post filter volumes, 100% geometric containment & VTK.js mesh | **verified** | display_derivative meshes strictly separated from derived_output voxel masks; RT stale flagging verified. |
| `AILATS-R13` | Fusion/RTSTRUCT | Rigid MRI-CT fusion (.tfm), NN BTV transfer & DICOM RTSTRUCT export | **verified** | pydicom LPS CLOSED_PLANAR contours ready for 3D Slicer + SlicerRT verification. |
| `AILATS-R14` | RT Engine | Validated Python-to-matRad v3.2.3 .mat adapter & 32-bit Octave preflight | **verified** | 1-based Fortran cst indices, 20 mm crop margin, 3 mm baseline preflight & Plan A/B fairness lock. |
| `AILATS-R15` | Dosimetry | Locked-bin cumulative/differential DVHs (% & cm^3) + SlicerRT cross-check | **verified** | 0-85 Gy @ 0.25 Gy locked bins; OAR violation unconditionally blocks 'feasible' label. |
| `AILATS-R16` | Radiobiology | Sensitivity-bounded LQ+Poisson TCP (Low/Central/High) & validated-only NTCP | **verified** | Cited GBM bounds; unvalidated organs marked 'not_parameterized_future_extension'. |
| `AILATS-R17` | Verification | All 5 automated test tiers passing (Unit, Integration, Contracts, Adversarial, E2E) | **verified** | 5/5 test tiers passing (65/65 tests) at commit a3bf137fae181d65a7a88948b02d77d0b2de25ec. |
| `AILATS-R18` | Scientific Runs | Real Colab GPU E01/E02 training, real-cohort E03 ADC & matched E04a matRad | **in_progress_colab_execution** | Platform complete; scientific execution begins with E01 & E02 10-case Colab GPU smoke pilots. |
| `AILATS-R19` | Packaging | 12 diagrams (SVG+300DPI PNG), PDF+JSON reports & Stage-2 ORCI protocol | **verified** | All 12 diagrams exported, PDF/JSON downloads verified live, ORCI protocol archived. |
