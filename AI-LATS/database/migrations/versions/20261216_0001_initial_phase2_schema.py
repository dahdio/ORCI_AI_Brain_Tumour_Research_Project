"""Initial AI-LATS Phase 2 PostgreSQL 19 schema (22 tables + composite FKs + immutability trigger).

Revision ID: 20261216_0001
Revises:
Create Date: 2026-12-16
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from ailats_core.database.session import Base
import ailats_core.database.models  # noqa: F401

revision = "20261216_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Create all 22 SQLAlchemy-declared tables with composite FKs, unique constraints, and checks
    Base.metadata.create_all(bind=bind, checkfirst=True)

    # Application & DB-level artifact immutability guard:
    # Once created, core provenance columns on `artifacts` cannot be mutated.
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

        DROP TRIGGER IF EXISTS trg_artifacts_immutable ON artifacts;
        CREATE TRIGGER trg_artifacts_immutable
            BEFORE UPDATE ON artifacts
            FOR EACH ROW
            EXECUTE FUNCTION prevent_immutable_artifact_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_artifacts_immutable ON artifacts;")
    op.execute("DROP FUNCTION IF EXISTS prevent_immutable_artifact_mutation();")
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
