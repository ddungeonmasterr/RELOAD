from reload_app.web.context import workspace_id
from .activity import record
from uuid import uuid4

from psycopg.types.json import Jsonb

from .connection import connect
from reload_app.services.expert import calculate


def save_assessment(data, result, request_id=None):
    # The DB boundary recalculates the snapshot so callers cannot persist a mismatched result.
    from datetime import date

    verified = calculate(data, date.fromisoformat(result["date"]))
    if verified != result:
        raise ValueError("Результат не соответствует исходным оценкам.")
    from .projects import fetch_one

    if any(fetch_one(a["project_id"]) is None for a in data["alternatives"]):
        raise ValueError(
            "В оценке есть заказ из другого пространства или удалённый заказ."
        )
    token = request_id or str(uuid4())
    with connect() as connection:
        row = connection.execute(
            """
            INSERT INTO expert_assessments (request_id, title, source, input_data, result)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (request_id) DO UPDATE SET request_id=EXCLUDED.request_id
            WHERE expert_assessments.workspace_id=EXCLUDED.workspace_id AND expert_assessments.input_data=EXCLUDED.input_data
              AND expert_assessments.result=EXCLUDED.result
            RETURNING id
        """,
            (token, data["title"], data["basis"], Jsonb(data), Jsonb(result)),
        ).fetchone()
        if row is None:
            raise ValueError(
                "Этот запрос уже сохранён с другими данными. Повторите расчёт."
            )
        record(connection, "Расчёт", "Экспертная оценка", row["id"], data["title"])
        return row["id"]


def recent_assessments():
    with connect() as connection:
        return connection.execute(
            """
            SELECT id, title, source, created_at FROM expert_assessments WHERE workspace_id=%s ORDER BY id DESC LIMIT 100
        """,
            (workspace_id(),),
        ).fetchall()


def fetch_assessment(key):
    with connect() as connection:
        return connection.execute(
            "SELECT * FROM expert_assessments WHERE id=%s AND workspace_id=%s",
            (key, workspace_id()),
        ).fetchone()
