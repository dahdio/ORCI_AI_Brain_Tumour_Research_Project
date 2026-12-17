# AI-LATS Phase 6 Verification Report (Milestone 3 / Experiment E03)

**Date:** 17 December 2026  
**Milestone:** Milestone 3 — Quantitative ADC Habitat Analysis, Candidate BTV & VTK.js 3D Surface Views  
**Status:** **PASSED — Phase 6 Exit Gate Verified**

---

## 1. Scientific & Engineering Summary

Phase 6 delivers the core quantitative-imaging methodology of AI-LATS (`Experiment E03`), strictly enforcing the ADR-004 separation between supervised anatomical segmentation (Phase 5) and calibrated physical ADC habitat analysis (`mm²/s`), while adding interactive Plotly.js distribution analytics and lightweight VTK.js 3D surface views.

### Key Deliverables Implemented
1. **Calibrated Intratumoral ADC Analysis (`AI-LATS/ml/adc_analysis/`):**
   - `domains.py`: Explicit analysis domains (`whole_tumour`, `tumour_core`, `enhancing_tumour`, and `necrosis_excluded_core`). Hard server-side `DomainPolicyError` blocks `necrosis_excluded_core` whenever dataset labels combine necrosis and non-enhancing tumour (e.g., UCSF-PDGM label `1 = NCR/NET`), allowing it only where dataset dictionaries explicitly distinguish pure necrosis from NET.
   - `habitats.py`: Hard server-side `AdcCalibrationGateError` blocks execution unless `calibration_status == 'verified'`, rejects any ML-normalized ADC copy (`NORMALIZED_HEADER_MARKER`), and enforces exact 4×4 physical-space affine alignment (`assert_same_physical_space`).
   - **Method A (Percentile Thresholding):** Primary `Q25` plus sensitivity sweep (`Q20`, `Q10`) on intratumoral calibrated ADC (`mm²/s`).
   - **Method B (Deterministic 3-Cluster K-Means):** Fixed `random_state=42`, strictly sorted in ascending centroid mean ADC order (`H1 < H2 < H3`) to prevent label permutation across runs.
   - **Inter-Method Agreement & Optional Repeatability:** Computes 3D Dice, Jaccard/IoU, volume difference ($\text{cm}^3$ & %), world-space centroid shift (mm), 26-connected-component fragmentation, and optional QIN-GBM test-retest repeatability metrics — explicitly tagged everywhere as **`inter_method_agreement_not_histological_validation`**.

2. **Candidate BTV Generation, Containment Gate & 3D Mesh Derivatives (`AI-LATS/ml/btv/`):**
   - `generator.py`: Implements $BTV_{\text{pre}} = \text{TumourDomainMask} \cap \text{CandidateLowADCMask}$ followed by 26-connected-component minimum-volume filtering (with largest-component fallback safeguard), preserving **both** pre-filter and post-filter masks and volumes. Hard-asserts 100% spatial containment (`outside_voxel_count == 0`, `BtvContainmentError`) and labels all outputs **`Candidate Low-ADC Habitat / Imaging-Derived BTV`** (`evidence_label = 'candidate_low_adc_imaging_btv'`).
   - `mesh_builder.py`: Extracts lightweight watertight marching-cubes surface meshes in physical world RAS mm coordinates (`purpose = 'display_derivative'`), kept strictly separate from authoritative scientific voxel NIfTI masks (`purpose = 'derived_output'`).
   - `persistence.py`: End-to-end PostgreSQL 19 persistence into `adc_analyses`, `habitat_results`, `btv_results`, `artifacts` (composite `(case_id, artifact_id)` FKs), `artifact_lineage`, and `evaluation_results`, plus automatic downstream stale-flagging (`UPDATE rt_plans SET is_stale = TRUE`) whenever habitat or BTV parameters change.

3. **FastAPI Endpoints & Workstation Integration (`services/api/` & `apps/web/`):**
   - `adc_btv.py`: `/api/v1/cases/{id}/adc-analyses`, `/api/v1/cases/{id}/adc-analyses/run` (HTTP `403` calibration gate), `/api/v1/cases/{id}/adc-analyses/export.csv`, `/api/v1/cases/{id}/btvs`, `/api/v1/cases/{id}/btvs/{btv_id}/meshes`, and `/api/v1/phantoms/asymmetric/e03-demo`.
   - `AdcHistogramChart.tsx` (`plotly.js-dist-min@4.3.1`): Interactive intratumoral calibrated ADC histogram with `Q10`/`Q20`/`Q25` and `H1`/`H2`/`H3` centroid markers, explicit `330px` responsive height, and `Plotly.purge()` unmount cleanup.
   - `VtkSurfaceViewer.tsx` (`@kitware/vtk.js@38.2.20`): Interactive 3D WebGL tumour domain shell + candidate BTV surface renderer with opacity/visibility/reset controls and strict GPU WebGL resource `delete()` disposal on unmount.
   - `AdcHabitatPage.tsx` (`/adc-analysis`) & `CandidateBtvPage.tsx` (`/btv`): Soft UI + restrained Neumorphism pages with honest server-gated blocked states on uncalibrated real cases, 1-click Calibrated Phantom E03 Demo, CSV/JSON export, and stale RT plan alerts.

4. **Editable Draw.io Diagrams (XML-Validated, 6-Colour Standard):**
   - `Docs/Essential diagrams/05_adc_habitat_identification_workflow.drawio`
   - `Docs/Essential diagrams/06_candidate_btv_generation_validation.drawio`

---

## 2. Automated Verification Results

| Verification Check | Result | Evidence |
|---|---|---|
| Phase 6 Analytical Unit Tests (`test_phase6_adc_btv.py`) | **5 / 5 PASSED** | Q25/Q20/Q10 monotonicity, deterministic `H1 < H2 < H3` ordering, `necrosis_excluded_core` guard, calibration & affine rejection, pre/post filter BTV + 100% containment, marching-cubes mesh, QIN-GBM repeatability |
| Phase 6 Live PostgreSQL 19 & FastAPI Exit-Gate (`test_phase6_exit_gate.py`) | **3 / 3 PASSED** | HTTP `403` on uncalibrated `UCSF-PDGM-0004`, calibrated phantom E03 demo + meshes, live DB persistence (`AdcAnalysis`, `HabitatResult`, `BtvResult`, `display_derivative` meshes, CSV export) + verified `RtPlan.is_stale` flip `False -> True` |
| Full Monorepo Regression Suite (`pytest AI-LATS\tests -v`) | **38 / 38 PASSED** | Phases 2, 3, 4, 5, and 6 all green against live PostgreSQL 19 & Memurai 4.3.2 |
| Production Frontend Build (`tsc -b && vite build`) | **PASSED (0 errors)** | 2,328 modules bundled cleanly with `@kitware/vtk.js` + `plotly.js-dist-min` |
| Draw.io XML Validation (`Diagrams 05 & 06`) | **PASSED** | PowerShell `[xml]` parser verified well-formed mxGraph XML |

---

## 3. Live Browser Workstation Verification (Milestone 3 Exit Gate)

Verified live against local FastAPI (`127.0.0.1:8000`) and Vite (`127.0.0.1:5173`) with **zero console errors** and **zero HTTP 404/500 responses**:

- **`/adc-analysis`:**
  - Uncalibrated `UCSF-PDGM-0004` displayed honest server-gated blocked state (`calibration_status='missing'`, no fabricated metrics).
  - Calibrated Asymmetric Phantom E03 Demo rendered the live **Plotly.js** ADC histogram (`40` bars, `6` threshold/centroid markers `Q10/Q20/Q25/H1/H2/H3`), Q25 vs. K-Means H1 comparison (`4.556 cm³`, `26.68%`, mean ADC `580.0 × 10⁻⁶ mm²/s`), and Inter-Method Agreement (`Dice 1.0000`, `IoU 1.0000`, centroid shift `0.00 mm`) with explicit non-histological disclaimer.
  - Added explicit `h-[330px] min-h-[330px]` container sizing to `AdcHistogramChart.tsx` to prevent vertical collapse on subsequent viewport resize events.
- **`/btv`:**
  - Rendered the **VTK.js 3D Surface Reconstruction** WebGL canvas (`690.67 × 370 px`) displaying the translucent blue Tumour Domain Shell (`9,560` triangles) enclosing the orange Candidate Low-ADC BTV (`5,008` triangles), `100% Contained (Geometric)` badge (`0 outside voxels`), pre-filter/post-filter volumes (`4.556 cm³`), world RAS centroid (`18, -6, 4 mm`), and approved `Candidate Low-ADC Habitat / Imaging-Derived BTV` labeling.
