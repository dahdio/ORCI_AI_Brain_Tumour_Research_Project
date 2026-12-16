# ADR-003: Hybrid Artifact Storage (Google Drive 5 TB Archive + Local F:\ Working Cache + Colab Staging)

- **Status:** Accepted (Rev 2.1.1 Baseline — Updated After F:\ Cleanup to 68.60 GB Free)
- **Date:** 16 December 2026
- **Deciders:** AI-LATS Research & Engineering Team

## Context
Public neuro-oncology datasets (UCSF-PDGM alone is ~142 GB raw) plus preprocessed arrays, checkpoints, and radiotherapy outputs far exceed laptop internal disk capacity, while interactive Cornerstone3D/VTK.js viewing benefits from fast local access and Colab training requires fast local VM scratch disk rather than random I/O over mounted Google Drive.

Confirmed disk audit on 16 December 2026:
- `C:\` has **26.94 GB free** (hosts Windows 11 OS and PostgreSQL 19 `PGDATA` — must not be filled with imaging caches).
- `F:\` has **68.60 GB free** (freed from 4.8 GB; now suitable for the Git repository, local dev dependencies, and a bounded local working pilot cache).
- **Google Drive** provides **5 TB** of persistent cloud archive storage.

## Decision
Adopt a three-tier logical artifact storage architecture backed by PostgreSQL provenance:
1. **Primary Persistent Archive — Google Drive (5 TB) (`/AI-LATS/`):** Authoritative long-term store for raw TCIA collections, frozen manifests, partitioned plain `.tar` training batches, trained model checkpoints, final predictions, radiotherapy outputs, and exported reports.
2. **Local Working Pilot & Viewing Cache — `F:\ailats_data\` (Bounded, 30–40 GB max budget):** Fast local desk on `F:\` for active pilot cases (up to ~50 cases), imported Colab results, and the bounded FastAPI Cornerstone3D viewing cache (`F:\ailats_data\view_cache\`) with explicit LRU eviction. Keep `C:\` reserved for OS and PostgreSQL 19 `PGDATA`.
3. **Active Heavy Compute Scratch — Google Colab `/content/work/` (Ephemeral):** Always inspect `df -h /content` and `free -h` before staging; copy inputs from Drive → verify SHA-256 → compute locally → copy outputs back to Drive → verify SHA-256 before cleanup.
4. **Logical Addressing & Application-Level Immutability:**
   - Never store raw OS file paths as canonical identity; store `(storage_provider, storage_key, external_file_id, sha256)` in PostgreSQL `artifacts` + `artifact_lineage`.
   - Enforce immutability at the application layer: never overwrite existing artifacts; revisions create new UUID artifact rows.
   - FastAPI serves browser viewers via an authenticated Artifact Retrieval Service (checking local `F:\` cache first, falling back to Google Drive API by `external_file_id`, verifying `SHA-256`, and supporting HTTP Range streaming).
   - Never commit imaging binaries, checkpoints, or OAuth/HMAC secrets to Git.

## Consequences
- **Positive:** Fast local Cornerstone3D viewing on `F:\` without risking `C:\` PostgreSQL disk starvation, while 5 TB Drive holds the full 495-subject archive and backups.
- **Trade-offs:** Requires empirical disk sizing on the 10-case UCSF-PDGM pilot (Phase 3) to keep `F:\ailats_data\` strictly within its local budget.
