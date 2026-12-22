from reload_app.web.context import workspace_id
from .activity import record

"""AI snapshots stored independently from weighted assessments; no API keys."""
from copy import deepcopy
from uuid import uuid4

from psycopg.types.json import Jsonb

from .connection import connect
from reload_app.services.ai import analyze


def run_and_save(
    data,
    provider="local_ml",
    key="",
    model="gpt-4.1-mini",
    consent=False,
    request_id=None,
):
    from .projects import fetch_one

    if any(fetch_one(a["project_id"]) is None for a in data["alternatives"]):
        raise ValueError("В анализе есть недоступный заказ.")
    snapshot = deepcopy(data)
    result = analyze(snapshot, provider, key, model, consent)
    token = request_id or str(uuid4())
    with connect() as connection:
        row = connection.execute(
            """
            INSERT INTO ai_analyses (request_id, provider, model, input_data, result)
            VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT (request_id) DO UPDATE SET request_id=EXCLUDED.request_id
            WHERE ai_analyses.workspace_id=EXCLUDED.workspace_id AND ai_analyses.input_data=EXCLUDED.input_data AND ai_analyses.result=EXCLUDED.result
            RETURNING id
        """,
            (
                token,
                result["provider"],
                result["model"],
                Jsonb(snapshot),
                Jsonb(result),
            ),
        ).fetchone()
        if row is None:
            raise ValueError(
                "Идентификатор запроса уже использован для другого анализа."
            )
        record(connection, "Расчёт", "ИИ-анализ", row["id"])
        return {"id": row["id"], "input_data": snapshot, "result": result}


def recent_ai():
    with connect() as connection:
        return connection.execute(
            "SELECT id,provider,model,created_at FROM ai_analyses WHERE workspace_id=%s ORDER BY id DESC LIMIT 100",
            (workspace_id(),),
        ).fetchall()


def fetch_ai(key):
    with connect() as connection:
        return connection.execute(
            "SELECT * FROM ai_analyses WHERE id=%s AND workspace_id=%s",
            (key, workspace_id()),
        ).fetchone()
