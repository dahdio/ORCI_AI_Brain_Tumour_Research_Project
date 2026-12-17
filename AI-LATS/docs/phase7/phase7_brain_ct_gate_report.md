# AI-LATS Phase 7 — Real Brain CT Computational Gate Report (Colab CPU + GNU Octave 8.4 + matRad v3.2.3)

> **In-Silico Research Simulation Notice:** All dose calculations and optimizations recorded here are **in-silico research simulations** executed on public/reference CT phantoms using `matRad v3.2.3` (`Generic` photon machine). Not for clinical treatment delivery.

**Date (UTC):** `2026-12-17`  
**Notebook:** [`01_colab_cpu_brain_ct_matrad_gate.ipynb`](../../scripts/phase7/01_colab_cpu_brain_ct_matrad_gate.ipynb) (commit `7803dc1`)  
**Runtime:** Google Colab CPU (`Ubuntu 24.04.5 LTS`, `12 GiB` RAM, `108 GB` `/content`, `GNU Octave 8.4.0`, `matRad v3.2.3`, `IPOPT 3.14.17` / `MUMPS 5.7.3`)  
**Verdict:** **PASSED — GNU Octave 8.4.0 + `matRad v3.2.3` + `ipopt.mexoct840a64` confirmed computationally viable on real clinical cranial CT scale at the `3.0 mm` baseline (No MATLAB license required).**

---

## 1. Empirical Gate Results (Measured Live via `/usr/bin/time -v`)

| Metric | Gate A: AI-LATS Python→`.mat` Paired Plan A/B (`72×72×48`, 7 Cranial Structures) | Gate B: Real Clinical `HEAD_AND_NECK.mat` CT (`161×161×67`, 23 Structures) |
| :--- | :---: | :---: |
| CT Voxels (`cubeDim`) | `248,832` (`[72, 72, 48]`) | **`1,736,707`** (`[161, 161, 67]`, `3×3×5 mm`) |
| Dose Grid (`3.0 mm` iso) | `[60, 60, 40]` (`144,000` dose voxels) | **`[161, 161, 111]`** (`2,877,231` dose voxels) |
| Photon Beam Config | `9` coplanar beams, `5 mm` bixels (`864` bixels) | `7` coplanar beams, `7 mm` bixels (`3,912` bixels) |
| Sparse `Dij` Dimensions & `nnz` | `144,000 × 864` (`nnz = 16,169,607`) | **`2,877,231 × 3,912`** (`nnz = 105,288,416`) |
| **32-Bit Octave Index Headroom** | **`0.75%`** of `INT32_MAX` (**SAFE**) | **`4.90%`** of `INT32_MAX` (`2.147B`) (**SAFE**) |
| `Dij` Calculation Time | `85.04 s` | `608.34 s` (`10.1 min`) |
| IPOPT Convergence | Plan A: `161` iters (`35.63 s`) · Plan B: `146` iters (`32.32 s`) — `Solved To Acceptable Level` | `84` iters (`117.25 s`, `99.68 s` inside IPOPT) — `Solved To Acceptable Level` |
| **Measured Peak RSS RAM** | **`998,276 KB` (`0.95 GiB` / `12 GiB`)** | **`5,467,052 KB` (`5.21 GiB` / `12 GiB`)** |
| Total Wall Clock Time | `2m 32.32s` (`153.21 s`) | `12m 06.05s` |
| Max Physical Dose (`30 fx`) | Plan A: `2.021 Gy/fx` (**`60.63 Gy` total**) · Plan B: `2.965 Gy/fx` (**`88.95 Gy` total**) | `2.48 Gy/fx` (**`74.40 Gy` total**) |
| NIfTI Roundtrip Import | `plan_a_physical_gy.nii.gz` & `plan_b_physical_gy.nii.gz` verified `[72, 72, 48]`, exact affine | Verified in Octave (`res.physicalDose` finite & positive) |

---

## 2. Three Critical Engineering Findings Caught & Resolved by This Live Gate

1. **`matRad v3.2.3` `matRad_loadHLUT` Signature:**
   - First pass caught `error: 'radiationMode' undefined` because `matRad v3.2.3` requires `matRad_loadHLUT(ct, 'photons')` (2 arguments). Fixed in [`run_ailats_e04_plan_pair.m`](../../radiotherapy/adapters/matrad/octave/run_ailats_e04_plan_pair.m) (`7803dc1`).
2. **Per-Fraction vs. Total Course Physical Dose (`Gy`) Scaling:**
   - Live Gate A & B outputs confirmed that `matRad v3.2.3` `res.physicalDose` is stored in **Gy per fraction** (`2.021 Gy/fx × 30 fx = 60.63 Gy` for the 60 Gy PTV Plan A prescription; `2.48 Gy/fx × 30 fx = 74.4 Gy` on `HEAD_AND_NECK.mat`).
   - Updated [`run_ailats_e04_plan_pair.m`](../../radiotherapy/adapters/matrad/octave/run_ailats_e04_plan_pair.m) to export **total course physical Gy** (`physicalDose = double(res.physicalDose) * numOfFractions`) while also preserving `physicalDosePerFraction` and `numOfFractions` in the `.mat` output so downstream DVH/OAR/TCP evaluation always receives total-course Gy cleanly.
3. **GNU Octave 8.4 + `ipopt.mexoct840a64` Exit-Teardown `SIGSEGV` (`rc 139`) & Beam Sizing:**
   - Both Gate A and Gate B completed 100% of Dij + IPOPT optimization, wrote all `.mat` & `.json` outputs, and printed completion banners before GNU Octave 8.4 emitted a known MEX destructor `signal 11` on process exit.
   - Updated [`01_colab_cpu_brain_ct_matrad_gate.ipynb`](../../scripts/phase7/01_colab_cpu_brain_ct_matrad_gate.ipynb) to validate output artifacts & pass sentinels explicitly rather than relying on Octave's teardown exit code.
   - **Operational Sizing Rule for E04a Batch Runs:** Always crop cranial planning CTs to `BODY + 20 mm` margin (focal GBM PTV rather than full neck), use the **`3.0 mm` isotropic dose-grid baseline** and **`5–7 mm` bixel width** (`7–9` coplanar beams), keeping peak RAM safely at `1–5.5 GiB` (`< 50%` of Colab CPU's `12 GiB`) and runtime at `~3–12 min/case`.
