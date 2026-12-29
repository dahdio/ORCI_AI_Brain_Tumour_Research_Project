"""AI-LATS Option A authentication utilities (PostgreSQL users + HS256 JWT cookie/Bearer)."""

from ailats_core.auth.security import (
    AuthTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

__all__ = [
    "AuthTokenError",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "verify_password",
]
