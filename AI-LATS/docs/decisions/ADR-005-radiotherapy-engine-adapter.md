# ADR-005: Isolated `matRad v3.2.3` Radiotherapy Adapter on GNU Octave (Colab CPU) with MATLAB Fallback

- **Status:** Accepted (Rev 2.1.1 Baseline — Pending Phase 1 TG119 Verification)
- **Date:** 16 December 2026
- **Deciders:** AI-LATS Research & Engineering Team

## Context
Objective 2 requires genuine physics-based external-beam photon dose calculation and inverse fluence optimization (not synthetic colour overlays on MRI/ADC). `matRad v3.2.3` is an open-source research TPS written in MATLAB/Octave that ships precompiled Linux GNU Octave 8.4.0 IPOPT binaries (`ipopt.mexoct840a64`), while `3D Slicer / SlicerRT` serves as an independent DICOM-RT visualization and DVH cross-check tool. Purchasing a commercial MATLAB license upfront should not block Phase 1, yet GNU Octave on Linux has known caveats (OS/Octave ABI matching and default 32-bit array indexing limits for large dose-influence matrices `dij`).

## Decision
1. **Primary Research Planning Engine:** Pin **`matRad v3.2.3`** executed on **Google Colab CPU** under **GNU Octave** through an isolated batch adapter (`radiotherapy/adapters/matrad/`).
2. **Two Mandatory Computational Gates:**
   - **Gate 1 (Phase 1 — Installation & Optimizer Gate):** Verify Colab OS/Octave version and run the official TG119 photon example (`matRad_example2_photons.m`) end-to-end through dose-influence calculation and IPOPT optimization.
   - **Gate 2 (Early Phase 7 — Patient-Scale Feasibility Gate):** Verify a representative cropped brain CT (preserving full beam paths, body contour, targets, OARs, and dose-transport margins) using an initial **3 mm isotropic dose-grid baseline** (plus finer-grid sensitivity test where feasible) to confirm 32-bit Octave indexing and peak RAM limits.
3. **Python-to-`.mat` Interchange:** Python handles DICOM/NIfTI ingestion, rigid MRI-to-CT registration, nearest-neighbour BTV transfer, and generation of `matRad`-compatible `.mat` (`ct`, `cst`) packages, which Octave explicitly validates against native `matRad` examples before optimization.
4. **3-Entity E04 Experimental Control:** Keep retrospective clinical `RTDOSE` inspection strictly separate from same-engine paired `matRad v3.2.3` `Plan A` (Conventional) vs. `Plan B` (ADC-Guided SIB). Flag any OAR constraint violation prominently as `infeasible_oar_violation`.
5. **Fallback Policy:** Only introduce a MATLAB license/runtime if GNU Octave + IPOPT fails Gate 1 or hits insurmountable 32-bit indexing/RAM limits at Gate 2.

## Consequences
- **Positive:** Zero upfront software licensing cost, strict isolation of external planning crashes from FastAPI/PostgreSQL, and engine-matched paired dosimetric comparisons.
- **Trade-offs:** Dependent on Colab Linux/Octave compatibility and careful validation of Python-serialized `.mat` structures.
