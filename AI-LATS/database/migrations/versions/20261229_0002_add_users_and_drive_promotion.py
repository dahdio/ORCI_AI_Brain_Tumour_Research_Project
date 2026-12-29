"""Add invite-only users table and allow SHA-256-preserving Drive archival promotion.

Revision ID: 20261229_0002
Revises: 20261216_0001
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261229_0002"
down_revision = "20261216_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("users"):
        op.create_table(
            "users",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("full_name", sa.String(length=160), nullable=False),
            sa.Column("role", sa.String(length=32), nullable=False, server_default="researcher"),
            sa.Column("password_hash", sa.Text(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("role IN ('admin', 'researcher', 'reviewer')", name="ck_users_role"),
            sa.UniqueConstraint("email", name="uq_users_email"),
        )
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    # Preserve strict cryptographic immutability (sha256, case_id, scope, and existing external_file_id)
    # while permitting verified archival promotion from local_cache -> google_drive when SHA-256 is unchanged.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_immutable_artifact_mutation()
        RETURNS TRIGGER AS $$
        DECLARE
            is_drive_promotion BOOLEAN;
        BEGIN
            IF OLD.is_immutable THEN
                is_drive_promotion := (
                    OLD.storage_provider = 'local_cache'
                    AND NEW.storage_provider = 'google_drive'
                    AND OLD.external_file_id IS NULL
                    AND NEW.external_file_id IS NOT NULL
                    AND NEW.sha256 = OLD.sha256
                    AND NEW.case_id IS NOT DISTINCT FROM OLD.case_id
                    AND NEW.scope = OLD.scope
                );

                IF NOT is_drive_promotion THEN
                    IF NEW.sha256 IS DISTINCT FROM OLD.sha256
                       OR NEW.storage_key IS DISTINCT FROM OLD.storage_key
                       OR NEW.storage_provider IS DISTINCT FROM OLD.storage_provider
                       OR NEW.case_id IS DISTINCT FROM OLD.case_id
                       OR NEW.scope IS DISTINCT FROM OLD.scope
                       OR (OLD.external_file_id IS NOT NULL AND NEW.external_file_id IS DISTINCT FROM OLD.external_file_id)
                    THEN
                        RAISE EXCEPTION 'AI-LATS immutability violation: artifact % cannot mutate provenance fields', OLD.id;
                    END IF;
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_immutable_artifact_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            IF OLD.is_immutable THEN
                IF NEW.sha256 IS DISTINCT FROM OLD.sha256
                   OR NEW.storage_key IS DISTINCT FROM OLD.storage_key
                   OR NEW.storage_provider IS DISTINCT FROM OLD.storage_provider
                   OR NEW.case_id IS DISTINCT FROM OLD.case_id
                   OR NEW.scope IS DISTINCT FROM OLD.scope
                   OR (OLD.external_file_id IS NOT NULL AND NEW.external_file_id IS DISTINCT FROM OLD.external_file_id)
                THEN
                    RAISE EXCEPTION 'AI-LATS immutability violation: artifact % cannot mutate provenance fields', OLD.id;
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
