# AI-LATS Phase 1 — Environment Verification & Readiness Report

- **Audit Date:** 16 December 2026
- **Architecture Baseline:** Rev 2.1.1 (Frozen)
- **Audit Scope:** Local Windows 11 Pro machine verification + Colab notebook readiness + Phase 1 governance & blueprint deliverables.

---

## 1. Confirmed Local Hardware & Disk Audit (Measured Live)

| Resource | Measured Value | Phase 1 Assessment |
| :--- | :--- | :--- |
| **OS** | Windows 11 Pro | **PASS** — local dev, Postgres, Memurai, FastAPI & React UI |
| **CPU** | `Intel(R) Core(TM) i5-10210U CPU @ 1.60GHz` (4 cores, 8 logical) | **PASS** — local dev & lightweight worker only (heavy compute in Colab) |
| **RAM** | `15.78 GB` total physical RAM (16 GB nominal) | **PASS** — zero-VM native setup preserves RAM for Cornerstone3D/VTK.js |
| **GPU** | `Intel(R) UHD Graphics` (Driver `31.0.101.2140`) | **CONFIRMED** — no NVIDIA CUDA GPU locally; all GPU training in Colab |
| **Drive `C:\`** | `181.98 GB` used · **`26.94 GB` free** | **CAUTION (<30 GB free)** — keep `C:\` reserved for OS + PostgreSQL 19 `PGDATA`; keep imaging caches & large dependencies off `C:\` |
| **Drive `F:\`** | `86.68 GB` used · **`68.60 GB` free** | **PASS (Freed ~60 GB)** — hosts Git repo `AI-LATS/` + bounded local pilot working & viewing cache (`F:\ailats_data\`, max 30–40 GB budget) |
| **Cloud Archive** | Google Drive (`5 TB`, Google AI Pro) | **PASS** — full persistent research archive & backup |

---

## 2. Confirmed Local Services & Runtimes (Measured Live)

| Service / Tool | Verified Output | Status |
| :--- | :--- | :---: |
| **PostgreSQL 19.0** | Service `postgresql-x64-19` **Running** · `psql (PostgreSQL) 19.0` · `PGDATA`: `C:\Program Files\PostgreSQL\19\data` | **VERIFIED** *(run `init_dev_db.sql` next with your `postgres` password)* |
| **Memurai 4.3.2** | Service `Memurai` **Running** · `Memurai server v=4.3.2` (`Valkey API v=7.2.7`, `Redis API v=7.2.4`, 64-bit) on `127.0.0.1:6379` | **VERIFIED** |
| **Memurai Basic KV** | `PING → PONG`, `SET → OK`, `GET → AI-LATS-Connected`, `DEL → 1` | **PASS** |
| **Memurai Redis Streams** | `XADD → 1797439450476-0`, `XGROUP CREATE → OK`, `XREADGROUP → delivered`, `XPENDING → 1`, `XACK → 1`, `XAUTOCLAIM → 0-0`, cleanup `DEL → 1` | **PASS** |
| **Python** | `Python 3.13.17` & `Python 3.14` (`py -0`) | **NOTE** — suitable for local FastAPI/SQLAlchemy/psycopg/redis-py; check wheel support for `SimpleITK` on 3.13 or install Python 3.11/3.12 locally if needed for Phase 3 local preprocessing |
| **Node.js & pnpm** | `Node v24.19.0` · `pnpm 11.20.0` | **PASS** |

---

## 3. Completed Phase 1 Repository Deliverables

- [x] Modular monorepo skeleton created under `AI-LATS/` (`apps/web`, `services/api`, `services/worker`, `packages/python/ailats_core`, `pipelines`, `ml`, `radiotherapy`, `experiments`, `database`, `configs`, `scripts/phase1`, `tests`, `infra`, `docs`)
- [x] Root configuration templates: `AI-LATS/README.md`, `AI-LATS/.gitignore`, `AI-LATS/.env.example`
- [x] PostgreSQL 19 dev initialization script: `AI-LATS/database/scripts/init_dev_db.sql`
- [x] Scientific Protocol & Governance Lock: `AI-LATS/docs/research/protocol_v1.md`
- [x] Architecture Decision Records: `ADR-001` through `ADR-005` in `AI-LATS/docs/decisions/`
- [x] Local reproducible audit script: `AI-LATS/scripts/phase1/01_local_env_audit.ps1`
- [x] Ready-to-run Colab verification notebooks:
  - `AI-LATS/scripts/phase1/02_colab_cpu_octave_matrad_verify.ipynb`
  - `AI-LATS/scripts/phase1/03_colab_gpu_monai_nnunet_verify.ipynb`
- [x] First three editable draw.io diagrams in `Docs/Essential diagrams/`:
  - `01_research_conceptual_framework.drawio`
  - `02_system_architecture.drawio`
  - `11_experimental_design_validation.drawio`

---

## 4. Remaining Operator Actions to Close Phase 1 Exit Gate

These three interactive steps require your local PostgreSQL superuser password or your authenticated Google Colab browser session:

### Action 1 — Initialize `ailats_dev` in PostgreSQL 19 (Local PowerShell)
```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U postgres -f "AI-LATS\database\scripts\init_dev_db.sql"
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U ailats_app -d ailats_dev -c "SELECT current_database(), version();"
```

### Action 2 — Run Colab CPU Verification (`02_colab_cpu_octave_matrad_verify.ipynb`)
- Open in Google Colab (**Runtime → CPU**) and execute Cells 1–4.
- Paste the Cell 4 JSON telemetry below to record verified OS, GNU Octave version, and `matRad v3.2.3` TG119 IPOPT status:

```json
{
  "status": "PENDING_COLAB_CPU_RUN"
}
```

### Action 3 — Run Colab GPU Verification (`03_colab_gpu_monai_nnunet_verify.ipynb`)
- Open in Google Colab (**Runtime → GPU**) and execute Cells 1–3.
- Paste the Cell 3 JSON telemetry below to pin exact `torch`, `monai==1.6.2`, and `nnunetv2` versions:

```json
{
  "status": "PENDING_COLAB_GPU_RUN"
}
```
