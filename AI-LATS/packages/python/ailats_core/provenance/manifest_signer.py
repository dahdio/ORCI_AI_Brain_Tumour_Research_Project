"""Authenticated HMAC-SHA256 signing for Colab job and result manifests.

Security Rule:
- The HMAC secret is NEVER embedded in the manifest, Git repository, or Google Drive.
- Secrets live in local Windows environment / secrets store and Colab Secrets.
- Signature covers a canonical JSON representation of all manifest fields except
  `hmac_signature` itself.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from ailats_core.provenance.checksums import canonical_json_bytes


class ManifestSignatureError(ValueError):
    """Raised when a manifest signature is missing, invalid, or uses an unknown key."""


def compute_manifest_hmac(payload: dict[str, Any], secret: str) -> str:
    unsigned = {k: v for k, v in payload.items() if k != "hmac_signature"}
    msg = canonical_json_bytes(unsigned)
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def sign_manifest(payload: dict[str, Any], *, key_id: str, secret: str) -> dict[str, Any]:
    signed = dict(payload)
    signed["hmac_key_id"] = key_id
    signed["hmac_signature"] = compute_manifest_hmac(signed, secret)
    return signed


def verify_manifest_signature(
    payload: dict[str, Any],
    *,
    expected_key_id: str,
    secret: str,
) -> None:
    key_id = payload.get("hmac_key_id")
    signature = payload.get("hmac_signature")
    if not key_id or not signature:
        raise ManifestSignatureError("Manifest missing hmac_key_id or hmac_signature")
    if key_id != expected_key_id:
        raise ManifestSignatureError(
            f"Unknown hmac_key_id '{key_id}' (expected '{expected_key_id}')"
        )
    expected = compute_manifest_hmac(payload, secret)
    if not hmac.compare_digest(str(signature), expected):
        raise ManifestSignatureError("Invalid manifest HMAC signature (possible tampering)")
