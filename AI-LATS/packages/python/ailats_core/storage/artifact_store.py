"""Local immutable artifact store with SHA-256 verification and bounded LRU cache."""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ailats_core.provenance.checksums import sha256_file


class ArtifactIntegrityError(ValueError):
    """Raised when an artifact fails SHA-256 verification or attempts unsafe overwrite."""


@dataclass(frozen=True)
class StoredFileInfo:
    storage_key: str
    local_path: Path
    sha256: str
    size_bytes: int


class LocalArtifactStore:
    """Manages immutable files under a controlled local directory (e.g., F:\\ailats_data)."""

    def __init__(self, root_dir: Path, *, cache_max_bytes: int | None = None) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.cache_max_bytes = cache_max_bytes

    def resolve_safe_path(self, storage_key: str) -> Path:
        clean_key = storage_key.replace("\\", "/")
        # Normalize any legacy Windows drive prefix (e.g. F:/ailats_data/AI-LATS/...) safely
        lower = clean_key.lower()
        for legacy_prefix in ("f:/ailats_data/", "c:/ailats_data/"):
            if lower.startswith(legacy_prefix):
                clean_key = clean_key[len(legacy_prefix) :]
                break
        clean_key = clean_key.lstrip("/")
        candidate = (self.root_dir / clean_key).resolve()
        try:
            candidate.relative_to(self.root_dir)
        except ValueError as exc:
            raise ArtifactIntegrityError(f"Path traversal blocked for storage_key: {storage_key}") from exc
        return candidate

    def import_temp_file_verified(
        self, tmp_path: Path, storage_key: str, expected_sha256: str
    ) -> StoredFileInfo:
        """Verify SHA-256 of a streamed temp file on disk and atomically store it (low-RAM)."""
        dest = self.resolve_safe_path(storage_key)
        try:
            digest = sha256_file(tmp_path)
            if digest != expected_sha256:
                raise ArtifactIntegrityError(
                    f"Downloaded artifact '{storage_key}' failed SHA-256 verification: "
                    f"expected {expected_sha256}, got {digest}"
                )
            size = tmp_path.stat().st_size
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                existing_sha = sha256_file(dest)
                if existing_sha == expected_sha256:
                    tmp_path.unlink(missing_ok=True)
                    os.utime(dest, None)
                    return StoredFileInfo(
                        storage_key=storage_key.lstrip("/\\").replace("\\", "/"),
                        local_path=dest,
                        sha256=existing_sha,
                        size_bytes=dest.stat().st_size,
                    )
                raise ArtifactIntegrityError(
                    f"Immutable artifact already exists at '{storage_key}' with different digest"
                )
            try:
                os.replace(tmp_path, dest)
            except OSError:
                shutil.move(str(tmp_path), str(dest))
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        self._evict_lru_if_needed(protect=dest)
        return StoredFileInfo(
            storage_key=storage_key.lstrip("/\\").replace("\\", "/"),
            local_path=dest,
            sha256=digest,
            size_bytes=size,
        )

    def write_immutable_bytes(self, storage_key: str, data: bytes) -> StoredFileInfo:
        dest = self.resolve_safe_path(storage_key)
        if dest.exists():
            raise ArtifactIntegrityError(
                f"Immutable artifact already exists at '{storage_key}'; refusing overwrite"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".ailats_tmp_", dir=str(dest.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            digest = sha256_file(tmp_path)
            size = tmp_path.stat().st_size
            os.replace(tmp_path, dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        self._evict_lru_if_needed(protect=dest)
        return StoredFileInfo(
            storage_key=storage_key.lstrip("/\\").replace("\\", "/"),
            local_path=dest,
            sha256=digest,
            size_bytes=size,
        )

    def copy_immutable_file(self, src_path: Path, storage_key: str) -> StoredFileInfo:
        dest = self.resolve_safe_path(storage_key)
        if dest.exists():
            raise ArtifactIntegrityError(
                f"Immutable artifact already exists at '{storage_key}'; refusing overwrite"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".ailats_tmp_", dir=str(dest.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            shutil.copy2(src_path, tmp_path)
            digest = sha256_file(tmp_path)
            size = tmp_path.stat().st_size
            os.replace(tmp_path, dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        self._evict_lru_if_needed(protect=dest)
        return StoredFileInfo(
            storage_key=storage_key.lstrip("/\\").replace("\\", "/"),
            local_path=dest,
            sha256=digest,
            size_bytes=size,
        )

    def verify_file(self, storage_key: str, expected_sha256: str) -> Path:
        path = self.resolve_safe_path(storage_key)
        if not path.is_file():
            raise FileNotFoundError(f"Artifact file not found in local store: {storage_key}")
        actual = sha256_file(path)
        if actual != expected_sha256:
            raise ArtifactIntegrityError(
                f"SHA-256 mismatch for '{storage_key}': expected {expected_sha256}, got {actual}"
            )
        # Touch mtime for LRU tracking
        os.utime(path, None)
        return path

    def _evict_lru_if_needed(self, *, protect: Path | None = None) -> None:
        if self.cache_max_bytes is None:
            return
        files = [p for p in self.root_dir.rglob("*") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        if total <= self.cache_max_bytes:
            return
        # Evict oldest-accessed files first, skipping the newly written file
        files.sort(key=lambda p: p.stat().st_mtime)
        for p in files:
            if total <= self.cache_max_bytes:
                break
            if protect is not None and p.resolve() == protect.resolve():
                continue
            size = p.stat().st_size
            p.unlink(missing_ok=True)
            total -= size
