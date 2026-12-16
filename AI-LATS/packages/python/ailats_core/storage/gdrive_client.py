"""Google Drive API client for persistent AI-LATS artifact archive retrieval.

Authentication:
- Uses OAuth2 credentials stored outside Git and Google Drive (configured via
  `GDRIVE_OAUTH_CLIENT_SECRETS_PATH` and `GDRIVE_OAUTH_TOKEN_PATH`).
- Retrieves binary artifacts by exact `external_file_id` into the bounded local
  viewing cache, verifying SHA-256 before serving to Cornerstone3D / VTK.js.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from ailats_core.config import Settings
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore

GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveNotConfiguredError(RuntimeError):
    """Raised when Google Drive OAuth credentials are not configured locally."""


class GoogleDriveArtifactClient:
    """Thin authenticated wrapper around Google Drive v3 API for immutable artifacts."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._service: Any | None = None

    def is_configured(self) -> bool:
        return bool(
            self._settings.gdrive_oauth_token_path
            and self._settings.gdrive_oauth_token_path.exists()
        )

    def _build_service(self) -> Any:
        if self._service is not None:
            return self._service
        token_path = self._settings.gdrive_oauth_token_path
        if not token_path or not token_path.exists():
            raise GoogleDriveNotConfiguredError(
                "Google Drive OAuth token not found. Configure GDRIVE_OAUTH_TOKEN_PATH "
                "outside Git/Drive before downloading remote Drive artifacts."
            )
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(str(token_path), GDRIVE_SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json(), encoding="utf-8")
        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return self._service

    def download_by_file_id(
        self,
        *,
        external_file_id: str,
        dest_store: LocalArtifactStore,
        storage_key: str,
        expected_sha256: str,
    ) -> Path:
        """Download Drive file by exact ID into bounded local cache & verify SHA-256."""
        from googleapiclient.http import MediaIoBaseDownload

        service = self._build_service()
        request = service.files().get_media(fileId=external_file_id)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

        stored = dest_store.write_immutable_bytes(storage_key, buf.getvalue())
        if stored.sha256 != expected_sha256:
            stored.local_path.unlink(missing_ok=True)
            raise ArtifactIntegrityError(
                f"Downloaded Drive file {external_file_id} failed SHA-256 verification: "
                f"expected {expected_sha256}, got {stored.sha256}"
            )
        return stored.local_path
