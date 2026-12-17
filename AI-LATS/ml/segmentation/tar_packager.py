"""Partitioned plain `.tar` archive packager & SHA-256 verifier for Google Drive -> Colab staging.

Why plain `.tar` (not `.tar.gz`):
- `.nii.gz` files are already gzip-compressed; re-compressing them wastes CPU in Colab and
  yields ~0% size savings.
- Partitioning into bounded plain `.tar` shards avoids Google Drive's large-folder I/O penalties
  (hundreds/thousands of tiny file lookups) and enables resumable SHA-256 verified transfer into
  Colab's fast local `/content/work/` filesystem.
"""

from __future__ import annotations

import json
import tarfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ailats_core.provenance.checksums import sha256_file


@dataclass(frozen=True)
class TarShardInfo:
    shard_name: str
    shard_index: int
    file_count: int
    size_bytes: int
    sha256: str


def package_directory_to_tar_shards(
    source_dir: Path,
    output_dir: Path,
    *,
    archive_prefix: str = "Dataset501_Glioma",
    max_shard_bytes: int = 512 * 1024 * 1024,
) -> dict[str, Any]:
    """Pack all files under `source_dir` into partitioned plain `.tar` shards + SHA-256 manifest."""
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in source_dir.rglob("*") if p.is_file())
    if not files:
        raise ValueError(f"No files found under {source_dir}")

    buckets: list[list[Path]] = [[]]
    current_bytes = 0
    for fpath in files:
        fsize = fpath.stat().st_size
        if buckets[-1] and current_bytes + fsize > max_shard_bytes:
            buckets.append([])
            current_bytes = 0
        buckets[-1].append(fpath)
        current_bytes += fsize

    shards: list[TarShardInfo] = []
    for idx, bucket in enumerate(buckets):
        shard_name = f"{archive_prefix}_part{idx + 1:03d}of{len(buckets):03d}.tar"
        shard_path = output_dir / shard_name
        with tarfile.open(shard_path, mode="w") as tf:
            for fpath in bucket:
                arcname = f"{source_dir.name}/{fpath.relative_to(source_dir).as_posix()}"
                tf.add(fpath, arcname=arcname, recursive=False)
        shards.append(
            TarShardInfo(
                shard_name=shard_name,
                shard_index=idx + 1,
                file_count=len(bucket),
                size_bytes=shard_path.stat().st_size,
                sha256=sha256_file(shard_path),
            )
        )

    manifest = {
        "schema_version": "1.0.0",
        "archive_prefix": archive_prefix,
        "compression": "none (plain tar over pre-compressed .nii.gz)",
        "source_root_name": source_dir.name,
        "total_files": len(files),
        "total_shard_count": len(shards),
        "total_bytes": sum(s.size_bytes for s in shards),
        "shards": [asdict(s) for s in shards],
    }
    manifest_path = output_dir / f"{archive_prefix}_tar_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def extract_and_verify_tar_shards(
    manifest_path: Path,
    dest_dir: Path,
) -> Path:
    """Verify every `.tar` shard SHA-256 against manifest and extract safely to `dest_dir`."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shard_dir = manifest_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    for shard in manifest["shards"]:
        spath = shard_dir / shard["shard_name"]
        if not spath.is_file():
            raise FileNotFoundError(f"Missing tar shard: {spath}")
        actual = sha256_file(spath)
        if actual != shard["sha256"]:
            raise ValueError(
                f"SHA-256 mismatch on {shard['shard_name']}: expected {shard['sha256']}, got {actual}"
            )
        with tarfile.open(spath, mode="r") as tf:
            for member in tf.getmembers():
                target = (dest_resolved / member.name).resolve()
                target.relative_to(dest_resolved)  # Blocks path traversal
            tf.extractall(path=dest_resolved, filter="data")

    return dest_resolved / manifest["source_root_name"]
