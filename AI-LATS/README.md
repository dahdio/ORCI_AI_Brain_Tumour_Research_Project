# AI-LATS — AI-Assisted Low-ADC Tumour Subregion Identification and Radiotherapy Dose Optimisation Research Prototype

> **Research & Simulation Disclaimer:** AI-LATS is an in-silico computational research prototype built initially on publicly available TCIA neuro-oncology datasets. It is **not** a commissioned clinical treatment-planning system, does **not** diagnose patients or prescribe clinical radiotherapy, and does **not** claim ORCI clinical validation until formal Stage-2 institutional approval and local validation are completed.

## Authoritative Baseline (Rev 2.1.1 — Phases 1 & 2 Complete)

| Layer | Technology / Platform | Role |
| :--- | :--- | :--- |
| **Workstation UI** | React + Vite + TypeScript + Tailwind CSS + Cornerstone3D + VTK.js + Plotly.js | Multiplanar MRI review, 3D tumour/BTV rendering, ADC histograms, DVH & TCP comparison |
| **Backend API** | Python + FastAPI (modular monolith) | Validation, metadata orchestration, artifact streaming, job dispatch & Colab manifest exchange |
| **Local Worker** | Custom lightweight Python worker (`redis-py` + Redis Streams) | Lightweight local CPU tasks, QC, manifest verification & report assembly |
| **Database (Truth)** | **Native Windows PostgreSQL 19.0** (`PGDATA` on `C:`) | Authoritative metadata, cohort hierarchy, transactional outbox, composite provenance & governance |
| **Queue (Dispatch)** | **Native Windows Memurai Developer 4.3.2** (Redis 7.2.4 API) | Local dev/test job dispatch via Redis Streams (`localhost:6379`); Stage 2 Linux uses Redis 7+ |
| **Heavy AI Compute** | **Google Colab GPU** (paid Google AI Pro) | MONAI Core 1.6.2 + pinned `nnU-Net V2` (E01) + `MONAI SegResNet` (E02) + 3D inference |
| **RT Simulation** | **Google Colab CPU + GNU Octave + `matRad v3.2.3`** | Paired Plan A (Conventional) vs. Plan B (ADC-Guided SIB) optimization (MATLAB fallback if required) |
| **Storage Hierarchy** | **Google Drive (5 TB)** archive + **`F:\ailats_data\`** working pilot cache (~68.6 GB free) + **Colab `/content/work/`** staging | Immutable artifacts verified via `SHA-256`; zero medical binaries in PostgreSQL or Git |

## Repository Structure

```text
AI-LATS/
├── apps/web/                 # React + Vite + TypeScript + Cornerstone3D/VTK.js/Plotly.js workstation
├── services/api/             # FastAPI REST API + artifact retrieval & Colab manifest endpoints
├── services/worker/          # Local Windows Python worker (redis-py Streams + Postgres outbox)
├── packages/python/ailats_core/ # Shared domain models, geometry, provenance, storage & DB repos
├── pipelines/                # TCIA adapters (UCSF-PDGM NIfTI, CFB-GBM DICOM), QC & dataset builders
├── ml/                       # nnU-Net V2, SegResNet, calibrated ADC habitats (Q25/K-means) & BTV
├── radiotherapy/             # Isolated matRad v3.2.3 Octave adapter, DVH & LQ/Poisson TCP/NTCP
├── experiments/              # Frozen manifests, patient-level splits & E01–E04 evaluation configs
├── database/                 # Alembic migrations & PostgreSQL initialization scripts
├── configs/                  # YAML experiment & environment configurations
├── scripts/                  # Local audit, Colab verification & OpenAPI TypeScript codegen scripts
├── tests/                    # Unit, integration, data-contract, failure & E2E validation suites
├── infra/                    # Deployment & service configuration notes
└── docs/                     # Scientific protocol (v1), ADR-001..005 & Phase 1–2 audit reports
```

## Documentation & Verification Reports
- **Scientific Protocol:** [`docs/research/protocol_v1.md`](docs/research/protocol_v1.md)
- **Architecture Decision Records:** [`docs/decisions/`](docs/decisions/) (`ADR-001` through `ADR-005`)
- **Phase 1 Verification Report:** [`docs/phase1/phase1_verification_report.md`](docs/phase1/phase1_verification_report.md)
- **Phase 2 Verification Report:** [`docs/phase2/phase2_verification_report.md`](docs/phase2/phase2_verification_report.md)
- **OpenAPI v1 & Generated TS Types:** [`docs/phase2/openapi_v1.json`](docs/phase2/openapi_v1.json) · [`apps/web/src/types/api.generated.ts`](apps/web/src/types/api.generated.ts)
- **Essential Architecture & Research Diagrams:** [`../Docs/Essential diagrams/`](../Docs/Essential%20diagrams/) (`01`, `02`, `09`, `10`, `11`)
