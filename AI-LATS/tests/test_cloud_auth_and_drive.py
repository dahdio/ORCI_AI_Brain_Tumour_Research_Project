"""Verification suite for Option A invite-only auth, Render cloud_batch_only mode, and Drive streaming."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from ailats_core.auth.security import (
    AuthTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from ailats_core.config import Settings
from ailats_core.database.models import Artifact, Case, Dataset, Subject, User
from ailats_core.database.session import get_session_factory, normalize_database_url
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore
from ailats_core.storage.gdrive_client import GoogleDriveArtifactClient
from api_app.dependencies import (
    provide_gdrive_client,
    provide_local_store,
    provide_redis,
    provide_settings,
    provide_view_cache_store,
)
from api_app.main import create_app


def test_password_scrypt_and_jwt_roundtrip() -> None:
    pw_hash = hash_password("SuperSecureResearchPw!2026")
    assert pw_hash.startswith("scrypt$")
    assert verify_password("SuperSecureResearchPw!2026", pw_hash) is True
    assert verify_password("WrongPassword123", pw_hash) is False

    token = create_access_token(
        user_id="00000000-0000-0000-0000-000000000001",
        email="lead@orci.test",
        role="admin",
        secret="unit-test-secret-32-chars-minimum",
        ttl_hours=1,
    )
    claims = decode_access_token(token, secret="unit-test-secret-32-chars-minimum")
    assert claims["email"] == "lead@orci.test"
    assert claims["role"] == "admin"

    with pytest.raises(AuthTokenError):
        decode_access_token(token, secret="wrong-secret")


def test_normalize_database_url_for_neon_and_render() -> None:
    assert normalize_database_url("postgres://u:p@h/db?sslmode=require").startswith(
        "postgresql+psycopg://"
    )
    assert normalize_database_url("postgresql://u:p@h/db").startswith(
        "postgresql+psycopg://"
    )
    assert normalize_database_url("postgresql+psycopg://u:p@h/db").startswith(
        "postgresql+psycopg://"
    )


def test_streaming_temp_file_verification_and_corruption_rejection(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "cache", cache_max_bytes=10 * 1024 * 1024)
    payload = b"NIfTI-test-binary-payload-1234567890"
    good_sha = hashlib.sha256(payload).hexdigest()

    # Valid temp file moves atomically into bounded LRU cache
    tmp_good = tmp_path / "dl_good.tmp"
    tmp_good.write_bytes(payload)
    info = store.import_temp_file_verified(tmp_good, "AI-LATS/test/vol.nii.gz", good_sha)
    assert info.sha256 == good_sha
    assert info.local_path.is_file()
    assert not tmp_good.exists()

    # Corrupted temp file is rejected and deleted
    tmp_bad = tmp_path / "dl_bad.tmp"
    tmp_bad.write_bytes(b"corrupted-bytes")
    with pytest.raises(ArtifactIntegrityError):
        store.import_temp_file_verified(tmp_bad, "AI-LATS/test/bad.nii.gz", good_sha)
    assert not tmp_bad.exists()
    assert not (tmp_path / "cache" / "AI-LATS/test/bad.nii.gz").exists()


def test_option_a_auth_blocks_unauthenticated_and_allows_authenticated_drive_download(
    tmp_path: Path,
) -> None:
    """Verify 401 on protected routes, 200 after login, cloud_batch_only health, and Drive cache-miss fetch."""
    test_secret = "test-cloud-auth-secret-key-2026"
    cloud_settings = Settings(
        AILATS_ENV="production",
        AILATS_EXECUTION_MODE="cloud_batch_only",
        REDIS_URL="",
        AILATS_AUTH_ENABLED=True,
        AILATS_AUTH_SECRET=test_secret,
        AILATS_AUTH_COOKIE_SECURE=False,  # TestClient uses http://testserver
        AILATS_LOCAL_WORKING_DIR=tmp_path / "local_empty",
        AILATS_VIEW_CACHE_DIR=tmp_path / "view_cache",
        AILATS_VIEW_CACHE_MAX_GB=0.15,
    )

    test_email = f"auth-test-{uuid.uuid4().hex[:8]}@ailats.test"
    test_pw = "TestPass!2026#Secure"
    sample_bytes = b"simulated-nifti-from-google-drive"
    sample_sha = hashlib.sha256(sample_bytes).hexdigest()

    session_factory = get_session_factory()
    user_id = uuid.uuid4()
    ds_id = uuid.uuid4()
    subj_id = uuid.uuid4()
    case_id = uuid.uuid4()
    art_id = uuid.uuid4()

    with session_factory() as db:
        db.add(
            User(
                id=user_id,
                email=test_email,
                full_name="Auth Test Researcher",
                role="researcher",
                password_hash=hash_password(test_pw),
                is_active=True,
            )
        )
        db.add(
            Dataset(
                id=ds_id,
                name=f"AUTH-TEST-DS-{uuid.uuid4().hex[:6]}",
                version="v1",
                access_tier="public_open",
                license_id="CC-BY-4.0",
                cloud_export_allowed=True,
            )
        )
        db.flush()
        db.add(
            Subject(
                id=subj_id,
                dataset_id=ds_id,
                external_subject_id=f"SUBJ-{uuid.uuid4().hex[:6]}",
            )
        )
        db.flush()
        db.add(
            Case(
                id=case_id,
                subject_id=subj_id,
                case_code=f"CASE-AUTH-{uuid.uuid4().hex[:6]}",
            )
        )
        db.flush()
        db.add(
            Artifact(
                id=art_id,
                scope="case",
                case_id=case_id,
                artifact_type="mri_t1",
                purpose="scientific_source",
                storage_provider="google_drive",
                storage_key=f"AI-LATS/test/{art_id}.nii.gz",
                external_file_id="mock-drive-file-id-123",
                sha256=sample_sha,
                size_bytes=len(sample_bytes),
                mime_type="application/gzip",
                is_immutable=True,
            )
        )
        db.commit()

    # Fake Drive client writing verified file into bounded view_cache_store on cache miss
    mock_gdrive = MagicMock(spec=GoogleDriveArtifactClient)

    def _fake_download(*, external_file_id: str, dest_store: LocalArtifactStore, storage_key: str, expected_sha256: str) -> Path:
        assert external_file_id == "mock-drive-file-id-123"
        tmp_f = tmp_path / f"stream_{uuid.uuid4().hex}.tmp"
        tmp_f.write_bytes(sample_bytes)
        return dest_store.import_temp_file_verified(tmp_f, storage_key, expected_sha256).local_path

    mock_gdrive.download_by_file_id.side_effect = _fake_download

    app = create_app()
    app.dependency_overrides[provide_settings] = lambda: cloud_settings
    app.dependency_overrides[provide_redis] = lambda: iter([None])
    app.dependency_overrides[provide_local_store] = lambda: LocalArtifactStore(
        cloud_settings.local_working_dir
    )
    app.dependency_overrides[provide_view_cache_store] = lambda: LocalArtifactStore(
        cloud_settings.view_cache_dir, cache_max_bytes=int(0.15 * (1024**3))
    )
    app.dependency_overrides[provide_gdrive_client] = lambda: mock_gdrive

    try:
        with TestClient(app) as client:
            # 1. Health endpoint works unauthenticated in cloud_batch_only mode without Redis
            r_health = client.get("/api/v1/health")
            assert r_health.status_code == 200
            h_body = r_health.json()
            assert h_body["status"] == "ok"
            assert h_body["postgres"] == "ok"
            assert h_body["memurai"] == "disabled_cloud_batch_mode"
            assert h_body["execution_mode"] == "cloud_batch_only"

            # 2. All sensitive routes return 401 when unauthenticated
            for path in (
                "/api/v1/auth/me",
                "/api/v1/cases",
                "/api/v1/dashboard/summary",
                f"/api/v1/artifacts/{art_id}/download",
                "/api/v1/reports/experiments/E01/json",
            ):
                r = client.get(path)
                assert r.status_code == 401, f"Expected 401 on {path}, got {r.status_code}"

            # 3. Invalid password rejected
            r_bad = client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": "wrong-password"},
            )
            assert r_bad.status_code == 401

            # 4. Valid login sets HttpOnly cookie & returns Bearer token
            r_login = client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": test_pw},
            )
            assert r_login.status_code == 200
            assert "ailats_session" in r_login.cookies
            token = r_login.json()["access_token"]
            assert r_login.json()["user"]["email"] == test_email

            # 5. Authenticated via HttpOnly cookie -> /auth/me & /artifacts/{id}/download succeed via Drive
            r_me = client.get("/api/v1/auth/me")
            assert r_me.status_code == 200
            assert r_me.json()["email"] == test_email

            r_dl = client.get(f"/api/v1/artifacts/{art_id}/download")
            assert r_dl.status_code == 200
            assert r_dl.content == sample_bytes
            assert r_dl.headers["X-Artifact-SHA256"] == sample_sha
            assert mock_gdrive.download_by_file_id.call_count == 1

            # Second download hits bounded LRU view_cache (Drive not called again!)
            r_dl2 = client.get(f"/api/v1/artifacts/{art_id}/download")
            assert r_dl2.status_code == 200
            assert mock_gdrive.download_by_file_id.call_count == 1

            # 6. Submitting local_redis job in cloud_batch_only mode is cleanly rejected with 400
            r_job = client.post(
                "/api/v1/jobs",
                json={"job_type": "noop_echo", "execution_mode": "local_redis"},
            )
            assert r_job.status_code == 400

            # 7. Logout clears cookie -> 401 again, while Bearer token still works
            r_out = client.post("/api/v1/auth/logout")
            assert r_out.status_code == 200
            assert client.get("/api/v1/auth/me").status_code == 401
            assert (
                client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
                == 200
            )
    finally:
        # Clean up test fixture rows from local PG19
        with session_factory() as db:
            for obj_cls, obj_id in (
                (Artifact, art_id),
                (Case, case_id),
                (Subject, subj_id),
                (Dataset, ds_id),
                (User, user_id),
            ):
                row = db.get(obj_cls, obj_id)
                if row is not None:
                    db.delete(row)
            db.commit()
