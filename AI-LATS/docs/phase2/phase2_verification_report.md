# AI-LATS Phase 2 — Verification & Exit-Gate Report

> **Research Prototype Notice:** AI-LATS is an in-silico research prototype. All outputs, candidate low-ADC regions, imaging-derived BTVs, and model-estimated radiobiological indicators are strictly for research evaluation and **not for clinical treatment decisions**.

**Status:** **PASSED (Exit Gate Closed)**  
**Environment:** Native Windows 11 Pro · PostgreSQL 19.0 (`ailats_dev`, `PGDATA` on `C:\`) · Memurai Developer 4.3.2 (`127.0.0.1:6379`) · Python 3.13.17 (`F:\ailats_envs\ailats`)

---

## 1. Deliverables Implemented & Verified

| Component | Path | Verification |
|---|---|---|
| PostgreSQL 19 ORM & Schema (22 core tables + Alembic) | `AI-LATS/packages/python/ailats_core/database/models.py`, `AI-LATS/database/migrations/versions/20261216_0001_initial_phase2_schema.py` | `alembic upgrade head` applied live to `ailats_dev`; **23 tables** (22 core + `alembic_version`), **13 composite `(case_id, artifact_id)` FKs**, `trg_artifacts_immutable` PL/pgSQL trigger, `ck_datasets_no_cloud_export_restricted`, global vs. case artifact CHECK constraint verified live |
| Shared Python Core (`ailats_core`) | `AI-LATS/packages/python/ailats_core/` | Domain config, Pydantic v2 contracts, 3D physical `ImageGeometry` assertions, SHA-256 canonical hashing, HMAC-SHA256 manifest signer, immutable `LocalArtifactStore` (path-traversal guard + LRU eviction), Google Drive API client, transactional outbox & Colab manifest bridge |
| FastAPI Modular Monolith | `AI-LATS/services/api/api_app/` | `/api/v1/health`, `/datasets`, `/subjects`, `/cases`, `/artifacts` (+ SHA-256-verified `/download` with HTTP `Range` 206 support), `/jobs`, `/jobs/{id}/export-manifest`, `/jobs/{id}/import-result`, plus `X-Request-ID` & `X-AI-LATS-Notice` middleware |
| OpenAPI Spec & TypeScript Types | `AI-LATS/docs/phase2/openapi_v1.json`, `AI-LATS/apps/web/src/types/api.generated.ts` | Generated via `AI-LATS/scripts/phase2/export_openapi_types.py` (**17 TypeScript interfaces**) |
| Local Windows Memurai Worker | `AI-LATS/services/worker/worker_app/` | Custom `redis-py` + Redis Streams (`XADD`/`XGROUP`/`XREADGROUP`/`XACK`/`XPENDING`/`XAUTOCLAIM`) + PostgreSQL transactional outbox, leases/heartbeats, retries, terminal failure handling, and crash/Memurai-restart reconciliation |
| Draw.io Diagrams 09 & 10 | `Docs/Essential diagrams/09_database_erd_postgresql.drawio`, `Docs/Essential diagrams/10_background_job_sequence.drawio` | XML-validated with PowerShell `[xml]` parser |

---

## 2. Live Exit-Gate Test Results (`pytest -v`)

Executed live against **PostgreSQL 19.0 (`ailats_dev`)** and **Memurai Developer 4.3.2 (`127.0.0.1:6379`)**:

```text
11 passed in 3.60s
```

### Unit Tests (`AI-LATS/tests/unit/test_phase2_core.py`)
1. `test_geometry_compatible_passes` — **PASSED**
2. `test_geometry_rejects_affine_or_orientation_mismatch` — **PASSED**
3. `test_geometry_rejects_non_finite_spacing` — **PASSED**
4. `test_manifest_hmac_sign_verify_and_tamper_detection` — **PASSED**
5. `test_canonical_json_hash_order_independent` — **PASSED**
6. `test_local_artifact_store_immutability_traversal_and_lru` — **PASSED**

### Live Integration & Exit-Gate Tests (`AI-LATS/tests/integration/test_phase2_exit_gate.py`)
7. `test_health_endpoint_live_postgres_and_memurai` — **PASSED** (`status="ok"`, `postgres="ok"`, `memurai="ok"`, disclaimer & request ID headers verified)
8. `test_postgresql_schema_invariants_composite_fk_scope_immutability_and_governance` — **PASSED** (verified `fk_segmentations_case_artifact` blocks cross-case artifact mixing, `scope` CHECK constraint, `trg_artifacts_immutable` blocks `UPDATE artifacts SET sha256=...`, and both API `403` and DB `ck_datasets_no_cloud_export_restricted` block cloud export on `institutional_restricted` datasets)
9. `test_local_redis_streams_worker_end_to_end_and_range_download` — **PASSED** (`202 Accepted` + idempotency deduplication, transactional outbox -> Memurai Stream -> PostgreSQL lease/commit -> `XACK` with `XPENDING == 0`, SHA-256 verified full download `200` and HTTP `Range: bytes=0-15` partial download `206`)
10. `test_local_worker_retry_and_crash_reconcile_recovery` — **PASSED** (`fail_once_then_succeed` succeeds on attempt 2; simulated dead worker with expired lease + deleted Memurai stream reconciles cleanly from PostgreSQL truth and completes on attempt 2)
11. `test_colab_manifest_bridge_roundtrip_governance_and_idempotency` — **PASSED** (`403` hard-block on `institutional_restricted` case; canonical HMAC-signed `job_manifest.json` export on `public_open` case; `401` on tampered HMAC; `400` on tampered output SHA-256; atomic registration of immutable output artifact + `artifact_lineage` edge + `compute_environment_jsonb`; `idempotent_replay=True` on identical retry; `400` on conflicting attempt number)

Post-test cleanup confirmed `0` leftover test rows in `ailats_dev` (`datasets=0, jobs=0, artifacts=0`) and deleted isolated test streams in Memurai.

---

## 3. Ready for Phase 3

With Phase 2 verified and frozen, **Phase 3 (Data Governance, TCIA Ingestion, Geometry QC & Dual-ADC Calibration Pipeline)** can proceed immediately using the live PostgreSQL 19 provenance tables, local worker, and Colab manifest bridge.
