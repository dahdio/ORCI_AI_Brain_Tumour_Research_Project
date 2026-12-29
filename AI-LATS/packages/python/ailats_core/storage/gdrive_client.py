"""Google Drive API client for persistent AI-LATS artifact archive retrieval.

Authentication (checked in priority order):
1. `GDRIVE_SERVICE_ACCOUNT_JSON` (raw or base64 JSON — recommended for Render cloud deployments)
2. `GDRIVE_OAUTH_TOKEN_JSON` (raw or base64 authorized_user JSON with refresh_token)
3. `GDRIVE_OAUTH_TOKEN_PATH` (local file path for Windows development)

Memory safety (Render 512 MB free-tier):
- Streams Drive files directly to a temporary file on disk in 2 MB chunks via
  `MediaIoBaseDownload` (never buffering full MRI volumes in `io.BytesIO()`),
  verifies SHA-256 on disk, and atomically moves into the bounded LRU cache.
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ailats_core.config import Settings
from ailats_core.storage.artifact_store import LocalArtifactStore

GDRIVE_READONLY_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
GDRIVE_FULL_SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveNotConfiguredError(RuntimeError):
    """Raised when Google Drive credentials are not configured."""


def _parse_json_or_b64(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("{"):
        return json.loads(text)
    decoded = base64.b64decode(text).decode("utf-8")
    return json.loads(decoded)


class GoogleDriveArtifactClient:
    """Thin authenticated wrapper around Google Drive v3 API for immutable artifacts."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._service: Any | None = None

    def is_configured(self) -> bool:
        return bool(
            (self._settings.gdrive_service_account_json and self._settings.gdrive_service_account_json.strip())
            or (self._settings.gdrive_oauth_token_json and self._settings.gdrive_oauth_token_json.strip())
            or (self._settings.gdrive_oauth_token_path and self._settings.gdrive_oauth_token_path.exists())
        )

    def _build_service(self) -> Any:
        if self._service is not None:
            return self._service

        from googleapiclient.discovery import build

        # 1. Service Account JSON env var (preferred for cloud/Render — never expires)
        if self._settings.gdrive_service_account_json and self._settings.gdrive_service_account_json.strip():
            from google.oauth2 import service_account

            info = _parse_json_or_b64(self._settings.gdrive_service_account_json)
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=GDRIVE_READONLY_SCOPES
            )
            self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
            return self._service

        # 2. OAuth2 authorized user JSON env var (in-memory refresh)
        if self._settings.gdrive_oauth_token_json and self._settings.gdrive_oauth_token_json.strip():
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials

            info = _parse_json_or_b64(self._settings.gdrive_oauth_token_json)
            creds = Credentials.from_authorized_user_info(info, GDRIVE_FULL_SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
            self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
            return self._service

        # 3. Local OAuth2 token file path
        token_path = self._settings.gdrive_oauth_token_path
        if token_path and token_path.exists():
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials

            creds = Credentials.from_authorized_user_file(str(token_path), GDRIVE_FULL_SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                token_path.write_text(creds.to_json(), encoding="utf-8")
            self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
            return self._service

        raise GoogleDriveNotConfiguredError(
            "Google Drive credentials not configured. Set GDRIVE_SERVICE_ACCOUNT_JSON, "
            "GDRIVE_OAUTH_TOKEN_JSON, or GDRIVE_OAUTH_TOKEN_PATH."
        )

    def download_by_file_id(
        self,
        *,
        external_file_id: str,
        dest_store: LocalArtifactStore,
        storage_key: str,
        expected_sha256: str,
    ) -> Path:
        """Stream Drive file by exact ID to temp file in bounded cache & verify SHA-256."""
        from googleapiclient.http import MediaIoBaseDownload

        service = self._build_service()
        request = service.files().get_media(fileId=external_file_id)

        dest_store.root_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".ailats_dl_", dir=str(dest_store.root_dir))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                downloader = MediaIoBaseDownload(fh, request, chunksize=2 * 1024 * 1024)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        stored = dest_store.import_temp_file_verified(
            tmp_path=tmp_path,
            storage_key=storage_key,
            expected_sha256=expected_sha256,
        )
        return stored.local_path
