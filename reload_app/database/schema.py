from psycopg import sql

from reload_app.services.catalog import MAX_BUDGET, STATUSES
from .connection import connect


def init_db():
    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(7211286)")
        connection.execute(
            sql.SQL("""
            CREATE TABLE IF NOT EXISTS projects (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                name TEXT NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 160),
                client TEXT NOT NULL CHECK (length(btrim(client)) BETWEEN 1 AND 160),
                service TEXT NOT NULL CHECK (length(btrim(service)) BETWEEN 1 AND 160),
                status TEXT NOT NULL CHECK (status IN ({})),
                deadline DATE,
                budget INTEGER NOT NULL DEFAULT 0 CHECK (budget BETWEEN 0 AND {}),
                task TEXT NOT NULL DEFAULT '' CHECK (length(task) <= 5000),
                created DATE NOT NULL DEFAULT CURRENT_DATE,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """).format(
                sql.SQL(", ").join(map(sql.Literal, STATUSES)), sql.Literal(MAX_BUDGET)
            )
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS projects_status_deadline_idx ON projects (status, deadline)"
        )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS strategy_runs (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                project_id BIGINT REFERENCES projects (id) ON DELETE SET NULL,
                project_name TEXT NOT NULL,
                results JSONB NOT NULL CHECK (jsonb_typeof(results) = 'array'),
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS data_imports (
                source TEXT PRIMARY KEY,
                imported_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS expert_assessments (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                request_id UUID NOT NULL UNIQUE,
                title TEXT NOT NULL,
                source TEXT NOT NULL,
                input_data JSONB NOT NULL CHECK (jsonb_typeof(input_data) = 'object'),
                result JSONB NOT NULL CHECK (jsonb_typeof(result) = 'object'),
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ai_analyses (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                request_id UUID NOT NULL UNIQUE,
                provider TEXT NOT NULL CHECK (provider IN ('local_ml', 'openai_api')),
                model TEXT NOT NULL,
                input_data JSONB NOT NULL CHECK (jsonb_typeof(input_data) = 'object'),
                result JSONB NOT NULL CHECK (jsonb_typeof(result) = 'object'),
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

    from pathlib import Path

    migration = Path(__file__).parent / "migrations/002_accounts.sql"
    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(7211286)")
        connection.execute(migration.read_text(encoding="utf-8"))

    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(7211286)")
        connection.execute(
            (Path(__file__).parent / "migrations/003_roles.sql").read_text(
                encoding="utf-8"
            )
        )

    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(7211286)")
        connection.execute(
            (Path(__file__).parent / "migrations/004_shared_studio.sql").read_text(
                encoding="utf-8"
            )
        )
