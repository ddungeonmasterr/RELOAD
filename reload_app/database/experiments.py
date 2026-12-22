from reload_app.web.context import workspace_id
from .activity import record
from psycopg.types.json import Jsonb

from .connection import connect


def save_run(project, results):
    from .projects import fetch_one

    if fetch_one(project["id"]) is None:
        raise ValueError("Заказ недоступен.")
    with connect() as connection:
        saved = connection.execute(
            """
            INSERT INTO strategy_runs (project_id, project_name, results)
            VALUES (%s, %s, %s) RETURNING id
        """,
            (project["id"], project["name"], Jsonb(results)),
        ).fetchone()["id"]
        record(connection, "Расчёт", "Стратегии", saved, project["name"])
        return saved


def recent_runs():
    with connect() as connection:
        return connection.execute(
            """
            SELECT id, project_name, created_at FROM strategy_runs WHERE workspace_id=%s ORDER BY id DESC LIMIT 30
        """,
            (workspace_id(),),
        ).fetchall()


def fetch_run(run_id):
    with connect() as connection:
        return connection.execute(
            "SELECT * FROM strategy_runs WHERE id = %s AND workspace_id=%s",
            (run_id, workspace_id()),
        ).fetchone()
