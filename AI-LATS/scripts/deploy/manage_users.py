"""Invite-only user management CLI for AI-LATS Option A authentication.

Usage:
    python scripts/deploy/manage_users.py upsert \
        --email researcher@example.com \
        --name "Research Lead" \
        --role admin \
        --password "..."
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))

from sqlalchemy import func, select  # noqa: E402

from ailats_core.auth.security import hash_password  # noqa: E402
from ailats_core.database.models import User  # noqa: E402
from ailats_core.database.session import build_engine, get_session_factory  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage AI-LATS invite-only users")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_up = sub.add_parser("upsert", help="Create or update a user account")
    p_up.add_argument("--email", required=True)
    p_up.add_argument("--name", required=True)
    p_up.add_argument("--role", choices=["admin", "researcher", "reviewer"], default="researcher")
    p_up.add_argument("--password", default=None, help="If omitted, a strong random password is generated")
    p_up.add_argument("--inactive", action="store_true")

    sub.add_parser("list", help="List all invite-only users")

    args = parser.parse_args()
    engine = build_engine(args.database_url) if args.database_url else None
    session_factory = get_session_factory(engine)

    with session_factory() as db:
        if args.cmd == "list":
            users = list(db.scalars(select(User).order_by(User.created_at.asc())).all())
            for u in users:
                print(f"{u.id} | {u.email} | {u.full_name} | role={u.role} | active={u.is_active}")
            return

        if args.cmd == "upsert":
            email_norm = args.email.strip().lower()
            raw_pw = args.password or secrets.token_urlsafe(18)
            pw_hash = hash_password(raw_pw)
            user = db.scalar(select(User).where(func.lower(User.email) == email_norm))
            if user is None:
                user = User(
                    id=uuid.uuid4(),
                    email=email_norm,
                    full_name=args.name.strip(),
                    role=args.role,
                    password_hash=pw_hash,
                    is_active=not args.inactive,
                )
                db.add(user)
                action = "CREATED"
            else:
                user.full_name = args.name.strip()
                user.role = args.role
                user.password_hash = pw_hash
                user.is_active = not args.inactive
                action = "UPDATED"
            db.commit()
            print(f"[{action}] {user.email} (role={user.role}, active={user.is_active}, id={user.id})")
            if args.password is None:
                print(f"GENERATED_PASSWORD={raw_pw}")


if __name__ == "__main__":
    main()
