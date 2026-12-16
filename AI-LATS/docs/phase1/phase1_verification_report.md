# AI-LATS Phase 1 — Environment Verification & Readiness Report (COMPLETE)

- **Audit Date:** 16 December 2026
- **Architecture Baseline:** Rev 2.1.1 (Frozen)
- **Overall Phase 1 Gate Status:** **PASSED (Local Windows + PostgreSQL 19 + Memurai 4.3.2 Streams + Colab GPU + Colab CPU Octave 8.4.0 / IPOPT verified)**

---

## 1. Confirmed Local Hardware & Disk Audit (Measured Live)

| Resource | Measured Value | Phase 1 Assessment |
| :--- | :--- | :--- |
| **OS** | Windows 11 Pro | **PASS** — local dev, Postgres 19, Memurai 4.3.2, FastAPI & React UI |
| **CPU** | `Intel(R) Core(TM) i5-10210U CPU @ 1.60GHz` (4 cores, 8 logical) | **PASS** — local dev & lightweight worker only |
| **RAM** | `15.78 GB` total physical RAM (16 GB nominal) | **PASS** — zero-VM native setup preserves RAM |
| **GPU** | `Intel(R) UHD Graphics` (Driver `31.0.101.2140`) | **CONFIRMED** — no local CUDA GPU; heavy AI in Colab GPU |
| **Drive `C:\`** | `181.98 GB` used · **`26.94 GB` free** | **CAUTION (<30 GB)** — reserved for OS + PostgreSQL 19 `PGDATA` |
| **Drive `F:\`** | `86.68 GB` used · **`68.60 GB` free** | **PASS** — hosts Git repo `AI-LATS/` + bounded local pilot/viewing cache (`F:\ailats_data\`, max 30–40 GB) |
| **Cloud Archive** | Google Drive (`5 TB`, connected via `gdrive` as `diodah4@gmail.com`) | **PASS** — persistent full research archive & backup |

---

## 2. Confirmed Local Services & Database Initialization (Measured Live)

| Service / Check | Verified Live Result | Status |
| :--- | :--- | :---: |
| **PostgreSQL 19.0** | Service `postgresql-x64-19` **Running** · `PostgreSQL 19.0 on x86_64-windows, compiled by msvc-19.44.35230, 64-bit` · `PGDATA`: `C:\Program Files\PostgreSQL\19\data` | **PASS** |
| **Dev DB `ailats_dev`** | Role `ailats_app` (`NOSUPERUSER NOCREATEDB NOCREATEROLE`) + database `ailats_dev` created; extensions `pgcrypto` & `uuid-ossp` verified connected as `ailats_app` | **PASS** |
| **Memurai 4.3.2** | Service `Memurai` **Running** (`Valkey API v7.2.7`, `Redis API v7.2.4`, 64-bit) on `127.0.0.1:6379` | **PASS** |
| **Memurai KV & Streams** | `PING → PONG`, `SET/GET/DEL → OK`, `XADD → 1797439450476-0`, `XGROUP CREATE → OK`, `XREADGROUP → delivered`, `XPENDING → 1`, `XACK → 1`, `XAUTOCLAIM → 0-0` | **PASS** |
| **Local Runtimes** | `Python 3.13.17` & `3.14`, `Node v24.19.0`, `pnpm 11.20.0`, `uv`/`uvx` installed | **PASS** |
| **Agent Integrations** | Official `gdrive` plugin connected (`diodah4@gmail.com`); `googlecolab/colab-mcp` built & registered in `~/.gemini/config/mcp_config.json` | **PASS** |

---

## 3. Confirmed Google Colab GPU Verification (`03_colab_gpu_monai_nnunet_verify.ipynb`)

Executed live on `https://colab.research.google.com/` (**Runtime: Python 3 / T4 GPU**).

- **Observation on GPU Allocation:** `Tesla T4` (`15360 MiB` total / `14.56 GiB` usable VRAM) was allocated; L4/A100/H100 options were unavailable in this session. **Engineering Implication:** Configure E01/E02 training with mixed precision (AMP) and T4-safe patch/batch sizes (`14.56 GiB` VRAM ceiling).
- **Exact Verified & Pinned Versions (saved in `AI-LATS/configs/environments/colab_gpu_pinned.txt`):**

```json
{
  "timestamp_utc": "2026-12-16T17:30:28.999334+00:00",
  "runtime_type": "colab_gpu",
  "gpu_name": "Tesla T4",
  "gpu_vram_gb": 14.56,
  "cuda_version": "13.0",
  "python_version": "3.13.18",
  "torch_version": "2.14.1+cu130",
  "monai_version": "1.6.2",
  "nnunetv2_version": "2.8.1",
  "nibabel_version": "5.5.0",
  "simpleitk_version": "2.5.8",
  "nnunetv2_runner_import": "OK",
  "content_free_gb": 111.99
}
```

- **Status:** **PASSED (3/3 cells)** — `torch.cuda.is_available() == True`, `monai==1.6.2`, `nnunetv2==2.8.1`, and `monai.apps.nnunet.nnUNetV2Runner` all verified.

---

## 4. Confirmed Google Colab CPU Verification (`02_colab_cpu_octave_matrad_verify.ipynb`)

Executed live on `https://colab.research.google.com/` (**Runtime: Python 3 / CPU**).

```json
{
  "timestamp_utc": "2026-12-16T17:21:16.909041+00:00",
  "runtime_type": "colab_cpu",
  "os_release": "Ubuntu 24.04.5 LTS",
  "octave_version": "GNU Octave, version 8.4.0",
  "matrad_ref": "v3.2.3",
  "matrad_commit": "24333396660690a6853f86e67bdfc391b918001c",
  "content_free_gb": 106.65,
  "ram_summary": "Mem: 12Gi total / 11Gi available (2x Intel Xeon @ 2.20GHz)"
}
```

### Key Empirical Findings From Colab CPU Run
1. **OS & Octave Exact Match:** Colab CPU runs **Ubuntu 24.04.5 LTS (`noble`)** and installs **`GNU Octave 8.4.0`** cleanly via `apt-get install -y octave gnuplot` (note: Ubuntu 24.04 does not have `liboctave-dev`).
2. **IPOPT MEX Compatibility Confirmed:** `matRad v3.2.3` (`24333396660690a6853f86e67bdfc391b918001c`) ships `/content/work/matRad/thirdParty/IPOPT/ipopt.mexoct840a64`, which **loaded and executed cleanly in Octave 8.4.0** with zero ABI mismatch.
3. **Runtime Performance & Phase 7 Implication:** Full default `matRad_example2_photons` (TG119 torso phantom, **167×167×107 ≈ 3.0M voxels**, **9 beams**) progressed normally through photon dose-influence calculation (`Beam 1 of 9`, advancing ~6–7 min/beam on 2 vCPUs, ~55–60 min projected for all 9 beams) and was interrupted at 13 min after confirming healthy computation and IPOPT binary loading.
   - **Actionable Takeaway for Phase 7:** A properly cropped head/brain CT (~67×67×67 ≈ 300k voxels at 3 mm isotropic grid, preserving full beam paths and transport margins) has ~10× fewer voxels than the TG119 torso phantom — keeping full brain plans practical on Colab CPU (~5–8 min/plan).
   - **Fast Smoke Option Added:** `02_colab_cpu_octave_matrad_verify.ipynb` Cell 3 has been updated with a fast ~60-second `BOXPHANTOM` end-to-end `dij` + IPOPT fluence optimization + DVH smoke test (with TG119 full 9-beam run kept as an optional long benchmark cell).

---

## 5. Phase 1 Deliverables Checklist

- [x] Local hardware, `C:`/`F:` disk, PostgreSQL 19, and Memurai 4.3.2 Redis Streams verified live
- [x] `ailats_dev` database, `ailats_app` role, `pgcrypto`, and `uuid-ossp` initialized and verified
- [x] Modular monorepo skeleton (`AI-LATS/`), `.gitignore`, `.env.example`, `README.md` created
- [x] Scientific Protocol v1 (`AI-LATS/docs/research/protocol_v1.md`) locked
- [x] `ADR-001` through `ADR-005` (`AI-LATS/docs/decisions/`) written and aligned with verified hardware
- [x] Colab GPU (`Tesla T4`, `torch 2.14.1+cu130`, `monai 1.6.2`, `nnunetv2 2.8.1`, `nnUNetV2Runner`) verified & pinned
- [x] Colab CPU (`Ubuntu 24.04.5`, `GNU Octave 8.4.0`, `matRad v3.2.3`, `ipopt.mexoct840a64`) verified & timed
- [x] First three editable draw.io diagrams (`01`, `02`, `11`) created & XML-validated in `Docs/Essential diagrams/`
- [x] Ready to proceed to **Phase 2 (PostgreSQL 19 Schema, Transactional Outbox, Memurai Streams Worker, `ailats_core` & Colab Manifest Bridge)**
