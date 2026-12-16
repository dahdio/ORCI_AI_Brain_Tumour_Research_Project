-- =============================================================================
-- AI-LATS Phase 1 — Native Windows PostgreSQL 19 Dev Database Initialization
-- Run with:
--   & "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U postgres -f "AI-LATS\database\scripts\init_dev_db.sql"
--
-- Note: Replace the placeholder development password before running locally.
-- Keep PGDATA on C:\Program Files\PostgreSQL\19\data (never on Google Drive).
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'ailats_app') THEN
        CREATE ROLE ailats_app
            WITH LOGIN
            PASSWORD 'ailats_dev_pw'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE;
    END IF;
END
$$;

SELECT 'CREATE DATABASE ailats_dev OWNER ailats_app'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'ailats_dev')\gexec

\connect ailats_dev

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Verification output
SELECT current_database() AS active_db,
       current_user AS active_user,
       version() AS postgres_version;
