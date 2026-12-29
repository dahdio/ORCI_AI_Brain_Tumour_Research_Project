"""Pure-stdlib password hashing (scrypt) and HMAC-SHA256 JWT tokens for Option A auth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


class AuthTokenError(ValueError):
    """Raised when a session JWT is malformed, tampered, or expired."""


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using stdlib scrypt with a 16-byte random salt."""
    if not plain_password or len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    try:
        scheme, n_s, r_s, p_s, salt_hex, expected_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
        derived = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    secret: str,
    ttl_hours: int = 24,
) -> str:
    """Create a compact HS256 JWT signed with `secret`."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": "ai-lats",
        "sub": user_id,
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + max(1, int(ttl_hours * 3600)),
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str, *, secret: str) -> dict[str, Any]:
    """Verify signature & expiry of an HS256 JWT and return its payload claims."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise AuthTokenError("Malformed token")
    h_b64, p_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            raise AuthTokenError("Unsupported JWT algorithm")
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise AuthTokenError("Invalid token signature")
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    except AuthTokenError:
        raise
    except Exception as exc:
        raise AuthTokenError("Invalid token encoding") from exc

    exp = payload.get("exp")
    if not isinstance(exp, int) or int(time.time()) >= exp:
        raise AuthTokenError("Token expired")
    if payload.get("iss") != "ai-lats" or not payload.get("sub"):
        raise AuthTokenError("Invalid token claims")
    return payload
