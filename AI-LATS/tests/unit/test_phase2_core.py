"""Unit tests for Phase 2 core primitives: geometry, checksums, HMAC signing, immutable store."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from ailats_core.geometry.image_geometry import (
    GeometryMismatchError,
    assert_same_physical_space,
    make_geometry,
)
from ailats_core.provenance.checksums import sha256_bytes, sha256_json
from ailats_core.provenance.manifest_signer import (
    ManifestSignatureError,
    sign_manifest,
    verify_manifest_signature,
)
from ailats_core.storage.artifact_store import ArtifactIntegrityError, LocalArtifactStore


IDENTITY_AFFINE = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)


def test_geometry_compatible_passes() -> None:
    ref = make_geometry((240, 240, 155), (1.0, 1.0, 1.0), "RAS", IDENTITY_AFFINE, "mm2/s")
    other = make_geometry((240, 240, 155), (1.0001, 1.0, 1.0), "ras", IDENTITY_AFFINE, "mm2/s")
    assert_same_physical_space(ref, other)


def test_geometry_rejects_affine_or_orientation_mismatch() -> None:
    ref = make_geometry((240, 240, 155), (1.0, 1.0, 1.0), "RAS", IDENTITY_AFFINE)
    flipped_orient = make_geometry((240, 240, 155), (1.0, 1.0, 1.0), "LPS", IDENTITY_AFFINE)
    with pytest.raises(GeometryMismatchError, match="Orientation mismatch"):
        assert_same_physical_space(ref, flipped_orient)

    shifted_affine = (
        (1.0, 0.0, 0.0, 2.5),
        (0.0, 1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )
    shifted = make_geometry((240, 240, 155), (1.0, 1.0, 1.0), "RAS", shifted_affine)
    with pytest.raises(GeometryMismatchError, match="affine matrix mismatch"):
        assert_same_physical_space(ref, shifted)


def test_geometry_rejects_non_finite_spacing() -> None:
    with pytest.raises(GeometryMismatchError, match="Invalid voxel spacing"):
        make_geometry((64, 64, 32), (1.0, float("nan"), 1.0), "RAS", IDENTITY_AFFINE)


def test_manifest_hmac_sign_verify_and_tamper_detection() -> None:
    payload = {
        "manifest_schema_version": "1.0.0",
        "job_id": "11111111-1111-1111-1111-111111111111",
        "attempt_number": 1,
        "outputs": [{"sha256": sha256_bytes(b"voxel-data")}],
    }
    signed = sign_manifest(payload, key_id="key-v1", secret="super-secret-dev")
    verify_manifest_signature(signed, expected_key_id="key-v1", secret="super-secret-dev")

    # Wrong key_id
    with pytest.raises(ManifestSignatureError, match="Unknown hmac_key_id"):
        verify_manifest_signature(signed, expected_key_id="key-v2", secret="super-secret-dev")

    # Tampered payload field
    tampered = dict(signed)
    tampered["attempt_number"] = 2
    with pytest.raises(ManifestSignatureError, match="Invalid manifest HMAC signature"):
        verify_manifest_signature(tampered, expected_key_id="key-v1", secret="super-secret-dev")


def test_canonical_json_hash_order_independent() -> None:
    a = {"b": 2, "a": [1, {"y": True, "x": False}]}
    b = {"a": [1, {"x": False, "y": True}], "b": 2}
    assert sha256_json(a) == sha256_json(b)


def test_local_artifact_store_immutability_traversal_and_lru(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "cache", cache_max_bytes=25)

    # Path traversal must be rejected
    with pytest.raises(ArtifactIntegrityError, match="Path traversal blocked"):
        store.resolve_safe_path("../escape.nii.gz")

    # Immutable write + SHA-256 verification
    info1 = store.write_immutable_bytes("case1/t1.bin", b"0123456789")
    assert info1.size_bytes == 10
    verified_path = store.verify_file("case1/t1.bin", info1.sha256)
    assert verified_path.read_bytes() == b"0123456789"

    # Refuses overwrite
    with pytest.raises(ArtifactIntegrityError, match="refusing overwrite"):
        store.write_immutable_bytes("case1/t1.bin", b"different")

    # Detects corruption / tampering
    with pytest.raises(ArtifactIntegrityError, match="SHA-256 mismatch"):
        store.verify_file("case1/t1.bin", "0" * 64)

    # LRU eviction keeps newest files within cache_max_bytes=25
    old_mtime = time.time() - 60
    os.utime(info1.local_path, (old_mtime, old_mtime))

    info2 = store.write_immutable_bytes("case1/t2.bin", b"abcdefghij")  # total 20 <= 25
    assert info1.local_path.exists()
    assert info2.local_path.exists()

    info3 = store.write_immutable_bytes("case1/adc.bin", b"ABCDEFGHIJ")  # total 30 > 25 -> evict info1
    assert not info1.local_path.exists()
    assert info2.local_path.exists()
    assert info3.local_path.exists()
