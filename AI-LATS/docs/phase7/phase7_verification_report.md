# AI-LATS Phase 7 Verification Report (Milestone 4a / Experiment E04 Part 1)

**Date:** 17 December 2026  
**Milestone:** Milestone 4a — `matRad v3.2.3` Octave Adapter, MRI-CT Fusion, DICOM RTSTRUCT & 3-Entity E04 Planning  
**Status:** **PASSED — Phase 7 Exit Gate Verified**  
**Disclaimer:** *In-Silico Research Simulation Only — Not for Clinical Treatment Delivery.*

---

## 1. Scientific & Engineering Deliverables Implemented

1. **MRI-to-CT Rigid Fusion & Nearest-Neighbour BTV Transfer (`AI-LATS/pipelines/registration/mri_ct_fusion.py`):**
   - Intra-subject cranial rigid 3D registration (`SimpleITK.Euler3DTransform` + `MattesMutualInformation`, multi-resolution pyramid `[4, 2, 1]`), saving immutable `.tfm` transforms, SHA-256 checksums, and JSON provenance.
   - Candidate BTV resampling strictly via `sitk.sitkNearestNeighbor` (never linear/B-spline), asserting exact physical-space CT grid match (`assert_same_physical_space`) and discrete label integrity.

2. **DICOM RTSTRUCT Export for 3D Slicer + SlicerRT (`AI-LATS/pipelines/export/rtstruct_exporter.py`):**
   - Converts NIfTI RAS coordinates to standard DICOM LPS (`x_LPS = -x_RAS, y_LPS = -y_RAS, z_LPS = +z_RAS`) and writes `pydicom` `RTSTRUCT` (`SOPClassUID = 1.2.840.10008.5.1.4.1.1.481.3`, `CLOSED_PLANAR` slice contours, `FrameOfReferenceUID`, `RTROIInterpretedType`) plus a JSON verification manifest for independent 3-plane verification in **3D Slicer + SlicerRT**.

3. **Validated Python-to-`.mat` Adapter & GNU Octave `matRad v3.2.3` Scripts (`AI-LATS/radiotherapy/adapters/matrad/`):**
   - `mat_builder.py`:
     - Safe cranial CT cropping (`crop_brain_ct_for_matrad`) preserving 100% of `BODY`, targets, OARs, and configurable beam transport margins (`20 mm`).
     - Explicit 32-bit GNU Octave linear indexing & Colab CPU peak-RAM preflight (`estimate_octave_32bit_preflight`) at the **3.0 mm isotropic dose-grid baseline**.
     - Python-to-`matRad v3.2.3` `.mat` constructor (`build_matrad_input_mat`) writing `[Y, X, Z]` `ct.cubeHU` and `N × 6` `cst` with verified 1-based Fortran linear voxel indices (`order='F'`).
     - Physical dose grid importer (`import_matrad_dose_mat_to_nifti`) converting Octave `physicalDose` (Gy) back to NIfTI `[X, Y, Z]` on the exact CT affine with finite `[0, 150]` Gy bounds verification and SHA-256 hashing.
   - `octave/validate_ailats_mat.m` & `octave/run_ailats_e04_plan_pair.m`: Isolated Octave scripts validating `.mat` schema/bounds, computing shared photon `Dij` once, optimizing identical-configuration **Plan A (uniform PTV)** and **Plan B (Candidate BTV SIB)**, and outputting `plan_a_dose.mat`, `plan_b_dose.mat`, and `e04_run_summary.json`.

4. **3-Entity E04a / E04b Protocol, Dose Evaluation & PostgreSQL 19 Persistence (`AI-LATS/radiotherapy/planning/` & `dose_analysis/`):**
   - `e04_protocol.py`: Enforces strict separation across **Entity 1 (`clinical_reference_rtdose`, retrospective only)**, **Entity 2 (`matrad_conventional_plan_a`)**, and **Entity 3 (`matrad_adc_sib_plan_b`)**, hard paired-plan fairness (`assert_paired_plan_fairness`), and hard E04a vs. E04b track separation (`assert_track_separation`).
   - `metrics.py`: Cumulative DVH curves, ICRU target coverage (`D98`, `D95`, `D50`, `D2`, `Dmean`, `V95%`, `V100%`, `HI`), QUANTEC/RTOG brain OAR constraints (`Brainstem`, `OpticChiasm`, `OpticNerve_L`, `OpticNerve_R ≤ 54 Gy`), honest `feasible` / `limited` / `infeasible_oar_violation` classification, and deterministic synthetic brain verification phantom.
   - `persistence.py`: Hard server-side eligibility & `cloud_export_allowed` gating, HMAC-SHA256 signed Colab `job_manifest.json` export, paired Plan A/B/Entity 1 physical dose (Gy) import into `rt_studies`, `rt_plans`, `dose_results`, `artifacts`, `artifact_lineage`, and `evaluation_results`, plus `record_slicerrt_cross_check()`.

5. **Colab CPU Gate & E04 Batch Notebooks (`AI-LATS/scripts/phase7/`):**
   - `01_colab_cpu_brain_ct_matrad_gate.ipynb` (JSON-validated, 5 cells — Representative Brain CT 3 mm computational gate with `/usr/bin/time -v` peak RAM telemetry).
   - `02_colab_cpu_e04_matrad_batch_runner.ipynb` (JSON-validated, 4 cells — HMAC-authenticated `job_manifest.json` → `matRad v3.2.3` → signed `result_manifest.json`).

6. **FastAPI RT Endpoints, React Workstation UI & Diagram 07:**
   - `services/api/api_app/api/v1/endpoints/radiotherapy.py`: `/cases/{id}/rt-studies`, `/cases/{id}/rt-studies/export-manifest` (`HTTP 403` gate), `/radiotherapy/tracks`, and `/radiotherapy/demo/e04-brain-phantom`.
   - `apps/web/src/features/radiotherapy/RadiotherapyPage.tsx` + `apps/web/src/viewers/DvhComparisonChart.tsx`: Persistent In-Silico disclaimer banner, honest blocked state card for ineligible cases, separated E04a & E04b track cards, 3-Entity cards, Plotly.js cumulative DVH chart, Paired Fairness audit strip, and OAR compliance table.
   - `Docs/Essential diagrams/07_radiotherapy_simulation_workflow.drawio` (XML-validated, 6-colour convention).

---

## 2. Verification Results

| Check | Result | Evidence |
|---|---|---|
| Phase 7 Unit Tests (`test_phase7_radiotherapy.py`) | **4 / 4 PASSED** | Rigid MRI-CT fusion + NN BTV transfer, DICOM RTSTRUCT LPS contours, safe CT crop + 1-based Fortran `.mat` roundtrip, paired Plan A/B fairness + E04b `infeasible_oar_violation` |
| Phase 7 Live PostgreSQL 19 Exit-Gate (`test_phase7_exit_gate.py`) | **3 / 3 PASSED** | HTTP `403` on ineligible `UCSF-PDGM-0004`, live `/radiotherapy/tracks` & brain phantom demo, full `RtStudy` + HMAC Colab manifest + 3-Entity Gy dose import + `slicerrt_cross_checked=True` |
| Full Monorepo Regression Suite (`pytest AI-LATS\tests -v`) | **45 / 45 PASSED** | Phases 2 through 7 all green against live PostgreSQL 19 & Memurai 4.3.2 |
| Production Frontend Build (`tsc -b && vite build`) | **PASSED (0 errors)** | `2,330` modules bundled cleanly with Phase 7 OpenAPI types (38 interfaces) |
| Live Browser Verification (`http://127.0.0.1:5173/radiotherapy`) | **PASSED (0 console/HTTP errors)** | Verified persistent In-Silico banner, honest `UCSF-PDGM-0004` blocked card, E04a 3-Entity feasible DVH (`658×350 px`, 13 traces, all OARs `PASS`), and E04b `infeasible_oar_violation` (`Brainstem 70.1 Gy FAIL`, `OpticChiasm 65.87 Gy FAIL`) |
| Diagram 07 XML & Colab Notebooks JSON Validation | **PASSED** | PowerShell `[xml]` and `ConvertFrom-Json` verified cleanly |
