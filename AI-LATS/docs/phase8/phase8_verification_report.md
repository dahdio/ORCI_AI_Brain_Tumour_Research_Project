# AI-LATS Phase 8 Verification Report (Milestone 4b / Experiment E04 Part 2)

**Date:** 17 December 2026  
**Milestone:** Milestone 4b — DVH, OAR Constraints, Sensitivity-Bounded TCP & Comparative Analytics  
**Status:** **PASSED — Phase 8 Exit Gate Verified**  
**Disclaimer:** *In-Silico Research Evaluation Only — Model-Estimated TCP & Validated-Only NTCP are NOT Clinical Survival Predictions.*

---

## 1. Scientific & Engineering Deliverables Implemented

1. **Locked-Bin Dosimetric Evaluation Engine & SlicerRT Cross-Check (`AI-LATS/radiotherapy/dvh/engine.py`):**
   - Enforces locked dose binning (`0.0–85.0 Gy` @ `0.25 Gy` steps, `341` cumulative points) identically across Plan A and Plan B.
   - Outputs both **cumulative** (`%` and `cm³`) and **differential** (`%/Gy` and `cm³/Gy`) DVHs for every target, `NormalBrain` (`BODY − PTV`), and critical cranial OAR.
   - Computes target metrics (`D98`, `D95`, `D50`, `Dmean`, `D2`, `Dmax`, `V95%`, `V100%`, Paddick CI, RTOG CI, ICRU 83 HI, Dose-Gradient Index GI / `R50%`), `NormalBrain` `Dmean` and `V12–V60Gy` in both `%` and `cm³`, and critical OAR `Dmax` / `D0.03cc` + `PASS/FAIL`.
   - Hard OAR safety gate: any critical serial OAR failure forces `feasibility_status = 'infeasible_oar_violation'` and `can_label_feasible = False`.
   - Quantitative SlicerRT DVH comparator (`compare_dvh_against_slicerrt`) validating AI-LATS metrics against 3D Slicer / SlicerRT CSV or structured exports within configurable dose (`≤ 0.50 Gy`) and volume (`≤ 1.0%`) tolerances.

2. **Radiobiological Engine (`AI-LATS/radiotherapy/radiobiology/`):**
   - **Sensitivity-Bounded LQ + Poisson TCP (`tcp/poisson_lq.py`):** Computes voxel-wise paired $\Delta\text{TCP} = \text{TCP}_{\text{Plan B}} - \text{TCP}_{\text{Plan A}}$ under strictly identical assumptions across mandatory **Low / Central / High** GBM parameter ranges (`Qi et al. 2006`, `Pedicini et al. 2014`, `Nahum & Sanchez-Nieto 2001`, `Jones & Dale 1995`), exposing full parameter provenance and uncertainty intervals.
   - **Validated-Only LKB NTCP (`ntcp/lkb_ntcp.py`):** Computes EQD2-gEUD Lyman-Kutcher-Burman NTCP strictly for organs/endpoints with validated, fractionation-matched QUANTEC parameters (`Brainstem`, `OpticChiasm`, `OpticNerve_L`, `OpticNerve_R` at `1.5–2.5 Gy/fx`). Unvalidated organs (`NormalBrain`, `Cochlea`, etc.) and out-of-regime hypofractionation explicitly return `status = 'not_parameterized_future_extension'` rather than fabricating numbers.

3. **Paired Plan Comparison, 2D Dose-Difference & PostgreSQL 19 Persistence (`AI-LATS/radiotherapy/comparison/`):**
   - `plan_comparison.py`: Produces paired dosimetric deltas, side-by-side 2D axial **Plan A**, **Plan B**, and **Dose Difference ($\text{Plan B} - \text{Plan A}$)** slice payloads, TCP sensitivity ranges, validated-only NTCP, and safety banners.
   - `persistence.py`: Persists locked DVHs, `tcp_estimates_jsonb` (with full cited provenance), `ntcp_estimates_jsonb`, `slicerrt_cross_checked`, and paired `EvaluationResult(reference_standard='paired_in_silico_plan')` into PostgreSQL 19 while blocking Entity 1 Clinical `RTDOSE` from ever acting as Plan A.

4. **FastAPI Endpoints, React Comparative Analytics Workspace & Diagram 08:**
   - `services/api/api_app/api/v1/endpoints/comparison.py`: `/comparison/cases/{case_id}`, `/comparison/dose-results/{dose_result_id}/slicerrt-crosscheck`, and `/comparison/demo/e04-full` (exported to `api.generated.ts`, 41 TypeScript interfaces).
   - `apps/web/src/features/comparison/ComparisonPage.tsx` + `ComparativeDvhChart.tsx` (`%` vs `cm³` & Cumulative vs Differential toggles), `DoseDifferencePanel.tsx` (3 synchronized canvases for Plan A, Plan B, and `Plan B − Plan A`), `TcpSensitivityChart.tsx` (+ cited parameter table), and `PairedDotPlotChart.tsx`.
   - `Docs/Essential diagrams/08_dvh_radiobiological_evaluation_framework.drawio` (XML-validated, 6-colour standard).

---

## 2. Verification Results

| Verification Check | Result | Evidence |
|---|---|---|
| Phase 8 Unit Tests (`test_phase8_dvh_tcp.py`) | **4 / 4 PASSED** | Locked cumulative/differential DVHs (`%` & `cm³`), CI/HI/GI & NormalBrain Vx, SlicerRT pass/fail audit, analytical LQ+Poisson TCP monotonicity & Low/Central/High bounds, validated-only LKB NTCP & hard OAR infeasibility blocking |
| Phase 8 Live PostgreSQL 19 Exit-Gate (`test_phase8_exit_gate.py`) | **2 / 2 PASSED** | `/comparison/demo/e04-full`, full PostgreSQL 19 `tcp_estimates_jsonb` / `ntcp_estimates_jsonb` / locked DVH persistence, Entity 1 separation, and live POST SlicerRT cross-check API |
| Full Monorepo Regression Suite (`pytest AI-LATS\tests -v`) | **51 / 51 PASSED** | Phases 2 through 8 all green against live PostgreSQL 19 & Memurai 4.3.2 |
| Production Frontend Build (`tsc -b && vite build`) | **PASSED (0 errors)** | `2,335` modules bundled cleanly with Phase 8 OpenAPI types |
| Live Browser Verification (`http://127.0.0.1:5173/comparison`) | **PASSED (0 console/HTTP errors)** | Verified Entity 1 separation, `SlicerRT MATCH` (`0.12 Gy <= 0.5 Gy`), `%` vs `cm³` & Cumulative/Differential DVH toggles, 3 non-blank Plan A / Plan B / `Plan B − Plan A` canvases, Low/Central/High TCP bounds + cited provenance table, Validated-Only NTCP (`NormalBrain` marked Future Extension), honest `UCSF-PDGM-0004` blocked state, and red `SAFETY BLOCK` banner on `E04b` (`Brainstem 70.1 Gy FAIL`) |
| Diagram 08 XML Validation | **PASSED** | PowerShell `[xml]` verified well-formed mxGraph XML |
