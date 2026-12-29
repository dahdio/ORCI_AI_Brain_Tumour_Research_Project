"""Shared pytest configuration.

Legacy Phase 2-10 integration tests exercise FastAPI endpoints directly via TestClient
without login cookies. Option A authentication enforcement (401/200/cookie/Bearer)
is explicitly verified with AILATS_AUTH_ENABLED=True in tests/test_cloud_auth_and_drive.py.
"""

from __future__ import annotations

import os

os.environ.setdefault("AILATS_AUTH_ENABLED", "false")
