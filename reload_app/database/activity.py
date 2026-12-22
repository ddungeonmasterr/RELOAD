from reload_app.web.context import actor, workspace_id
from .connection import connect


def record(connection, action, object_type, object_id="", detail=""):
    user = actor.get()
    connection.execute(
        """INSERT INTO activity_log(workspace_id,actor_id,actor_name,action,object_type,object_id,detail)
        VALUES(%s,%s,%s,%s,%s,%s,%s)""",
        (
            workspace_id(),
            user["id"] if user else None,
            user["name"] if user else "Настольное приложение",
            action,
            object_type,
            str(object_id),
            detail[:500],
        ),
    )


def recent(search="", action=""):
    with connect() as connection:
        return connection.execute(
            """SELECT * FROM activity_log WHERE workspace_id=%s
            AND (%s='' OR position(lower(%s) in lower(actor_name||' '||object_type||' '||detail))>0)
            AND (%s='' OR action=%s) ORDER BY id DESC LIMIT 300""",
            (workspace_id(), search, search, action, action),
        ).fetchall()
