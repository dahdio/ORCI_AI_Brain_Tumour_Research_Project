# ADR-001: Modular Monolith with Dual Execution (Local Worker + Colab Batch Runner)

- **Status:** Accepted (Rev 2.1.1 Baseline)
- **Date:** 16 December 2026
- **Deciders:** AI-LATS Research & Engineering Team

## Context
AI-LATS combines an interactive web research workstation (React + Cornerstone3D + VTK.js + Plotly.js), metadata/provenance orchestration (FastAPI + PostgreSQL), lightweight local processing, and heavy 3D deep learning / inverse radiotherapy optimization. Confirmed local hardware is a Windows 11 Pro laptop (`Intel Core i5-10210U`, 4C/8T, 15.78 GB RAM, `Intel UHD Graphics` with no NVIDIA CUDA GPU), while heavy compute is provided by a paid Google AI Pro subscription (Google Colab GPU & CPU runtimes).

Microservices and Kubernetes would add major operational overhead without benefit on a single-machine prototype. Conversely, treating ephemeral Google Colab notebooks as an always-on production worker connected directly to local PostgreSQL/Memurai would be fragile and insecure.

## Decision
1. **Backend Architecture:** Build a **modular monolith** in Python with shared core domain, geometry, provenance, storage, and repository code under `packages/python/ailats_core/`.
2. **Process Separation:** Run the FastAPI HTTP server (`services/api/`) and the lightweight local Python worker (`services/worker/`) as **separate local processes** on Windows 11.
3. **Dual Execution Model:**
   - **Local Execution (`execution_mode = local_redis`):** FastAPI enqueues lightweight jobs (ingestion, geometry checks, small ADC calculations, DVH parsing, report assembly) via PostgreSQL transactional outbox + Memurai Redis Streams to the local Windows worker.
   - **Remote Batch Execution (`execution_mode = colab_batch`):** Heavy GPU workloads (`nnU-Net V2`, `MONAI SegResNet`, bulk 3D inference) and CPU radiotherapy optimizations (`GNU Octave + matRad v3.2.3`) are dispatched via self-contained, cryptographically authenticated `job_manifest.json` bundles exchanged through Google Drive and imported back via an idempotent FastAPI import endpoint (`result_manifest.json`) with SHA-256 verification and hardware telemetry logging.

## Consequences
- **Positive:** Zero flaky tunnels, zero exposed database ports, full resilience to Colab session disconnects, clean separation of scientific modules, and trivial future replacement of Colab with an institutional GPU server.
- **Trade-offs:** Heavy Colab runs require an operator-triggered notebook execution step during Stage 1 prototype development.
