# ADR-002: Native Windows PostgreSQL 19 as Authoritative Store & Memurai 4.3.2 for Dispatch

- **Status:** Accepted (Rev 2.1.1 Baseline — Updated to Verified PostgreSQL 19.0 & Memurai 4.3.2)
- **Date:** 16 December 2026
- **Deciders:** AI-LATS Research & Engineering Team

## Context
AI-LATS requires strict relational integrity across `datasets → subjects → cases → imaging_series → image_files`, concurrent writes from FastAPI and background workers, flexible `JSONB` storage for DICOM/geometry/DVH/TCP payloads, and reliable job dispatch—without burning 4–8 GB of the laptop's 15.78 GB RAM on Docker Desktop, WSL2, or Hyper-V virtual machines.

The local hardware audit confirmed:
- **PostgreSQL 19.0** (officially released November 19, 2026; supported through November 2031) is already installed and running natively as Windows service `postgresql-x64-19` with `PGDATA` at `C:\Program Files\PostgreSQL\19\data`. Verified via `SELECT version();` → `PostgreSQL 19.0 on x86_64-windows, compiled by msvc-19.44.35230, 64-bit`.
- **Memurai Developer 4.3.2** (Valkey API 7.2.7 / Redis API 7.2.4) is installed and running natively as Windows service `Memurai` on `127.0.0.1:6379`, passing `PING`, `SET`/`GET`/`DEL`, and all Redis Streams commands (`XADD`, `XGROUP CREATE`, `XREADGROUP`, `XPENDING`, `XACK`, `XAUTOCLAIM`).

## Decision
1. **Authoritative Database:** Use **Native Windows PostgreSQL 19** (not SQLite; do not downgrade to 16). Keep `PGDATA` permanently on local NTFS storage (`C:\Program Files\PostgreSQL\19\data`), never on Google Drive.
2. **Database Integrity & Provenance:**
   - Separate **case-scoped artifacts** (`case_id NOT NULL`, `UNIQUE (case_id, id)`) from **global artifacts** (`case_id IS NULL`, e.g., model checkpoints, shared configs).
   - Enforce **composite foreign keys `(case_id, artifact_id)`** on case-scoped derived tables (`segmentations`, `adc_analyses`, `btv_results`, `rt_studies`) so cross-patient or cross-timepoint contamination is blocked by PostgreSQL itself.
   - Store zero medical imaging binaries in PostgreSQL (`BYTEA`/base64 prohibited).
3. **Dispatch Layer (`redis-py` + Redis Streams):**
   - Use **Memurai Developer 4.3.2** strictly for local dev/test message dispatch and temporary coordination via `redis-py` and Redis Streams.
   - **Exclude `arq`** (maintenance-only) and **do not select `RQ`** (default worker relies on Unix `fork()`).
   - Implement a **PostgreSQL transactional outbox (`job_outbox`)**, atomic job leases/heartbeats, idempotent execution, outbox reconciliation after Memurai restarts, retry caps, and terminal failure states. PostgreSQL remains the sole truth for job state.
4. **Licensing & Stage-2 Portability:** Document Memurai Developer Edition's non-production license and 10-day continuous uptime limit. Because the worker speaks standard Redis protocol via `redis-py`, Stage-2 Linux institutional deployment replaces Memurai with Redis Open Source 7+ with zero application code changes.

## Consequences
- **Positive:** Zero VM/Docker RAM overhead; strong transactional provenance; native Windows compatibility.
- **Trade-offs:** Custom lightweight Redis Streams consumer requires explicit lease/reconciliation tests (covered in Phase 2 and Phase 9).
