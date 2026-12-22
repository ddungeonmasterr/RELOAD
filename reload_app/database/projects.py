from reload_app.web.context import workspace_id, actor
from .activity import record
from .connection import connect
from .samples import demo_projects

FIELDS = ("name", "client", "service", "status", "deadline", "budget", "task")


def fetch_all(search="", status="", service=""):
    query = "SELECT projects.*, (SELECT name FROM accounts WHERE id=projects.assigned_to) AS assigned_name FROM projects WHERE workspace_id=%s"
    params = [workspace_id()]
    if search:
        pattern = (
            "%" + search.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        )
        query += " AND (name ILIKE %s ESCAPE '!' OR client ILIKE %s ESCAPE '!' OR service ILIKE %s ESCAPE '!')"
        params.extend([pattern] * 3)
    if status:
        query += " AND status = %s"
        params.append(status)
    if service:
        query += " AND service = %s"
        params.append(service)
    query += " ORDER BY deadline NULLS LAST, id"
    with connect() as connection:
        return connection.execute(query, params).fetchall()


def fetch_one(project_id):
    with connect() as connection:
        return connection.execute(
            "SELECT projects.*, (SELECT name FROM accounts WHERE id=projects.assigned_to) AS assigned_name FROM projects WHERE id = %s AND workspace_id=%s",
            (project_id, workspace_id()),
        ).fetchone()


def save_project(data, existing=None):
    values = tuple(data[key] for key in FIELDS)
    user_id = (actor.get() or {}).get("id")
    with connect() as connection:
        if existing is None:
            created = connection.execute(
                """
                INSERT INTO projects (name, client, service, status, deadline, budget, task, assigned_to)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
            """,
                (*values, user_id if data["status"] == "В работе" else None),
            ).fetchone()["id"]
            record(connection, "Создание", "Заказ", created, data["name"])
            return created
        row = connection.execute(
            """
            UPDATE projects SET name=%s, client=%s, service=%s, status=%s, deadline=%s,
                budget=%s, task=%s, assigned_to=CASE WHEN %s='В работе' AND status<>'В работе' AND assigned_to IS NULL THEN %s ELSE assigned_to END, updated_at=clock_timestamp()
            WHERE id=%s AND updated_at=%s AND workspace_id=%s RETURNING id
        """,
            (
                *values,
                data["status"],
                user_id,
                existing["id"],
                existing["updated_at"],
                workspace_id(),
            ),
        ).fetchone()
        if row is None:
            raise ValueError(
                "Заказ уже изменён или удалён. Закройте форму и обновите список."
            )
        record(connection, "Изменение", "Заказ", row["id"], data["name"])
        return row["id"]


def delete_project(existing):
    with connect() as connection:
        deleted = connection.execute(
            "DELETE FROM projects WHERE id=%s AND updated_at=%s AND workspace_id=%s",
            (existing["id"], existing["updated_at"], workspace_id()),
        ).rowcount
        if not deleted:
            raise ValueError("Заказ уже изменён или удалён. Обновите список.")

        record(connection, "Удаление", "Заказ", existing["id"], existing["name"])


def import_projects(rows, source, *, once=False):
    source = source if workspace_id() == 1 else f"{workspace_id()}:{source}"
    with connect() as connection:
        if once:
            inserted = connection.execute(
                """
                INSERT INTO data_imports (source) VALUES (%s) ON CONFLICT DO NOTHING
            """,
                (source,),
            ).rowcount
            if not inserted:
                return 0
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO projects (name, client, service, status, deadline, budget, task, created)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
                rows,
            )
        record(connection, "Импорт", "Заказы", detail=f"Записей: {len(rows)}")
        return len(rows)


def seed_demo():
    return import_projects(list(demo_projects()), "demo:v1", once=True)


def claim_project(project_id):
    """Atomic claim: a concurrent claimant cannot overwrite the first assignee."""
    user = actor.get()
    if not user:
        raise ValueError("Войдите в аккаунт, чтобы взять заказ.")
    with connect() as connection:
        row = connection.execute(
            """UPDATE projects SET assigned_to=%s,status='В работе',updated_at=clock_timestamp()
            WHERE id=%s AND workspace_id=%s AND assigned_to IS NULL AND status<>'Завершён'
            RETURNING id,name""",
            (user["id"], project_id, workspace_id()),
        ).fetchone()
        if not row:
            raise ValueError("Заказ уже взят, завершён или удалён. Обновите список.")
        record(connection, "Взятие в работу", "Заказ", row["id"], row["name"])
        return row["id"]
