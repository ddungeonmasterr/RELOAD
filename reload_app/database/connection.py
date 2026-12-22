import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from reload_app.config import connection_options


def connect(**options):
    from reload_app.web.context import workspace_id

    connection = psycopg.connect(
        **(options or connection_options()), row_factory=dict_row, connect_timeout=4
    )
    connection.execute(
        "SELECT set_config('reload.workspace',%s,false)", (str(workspace_id()),)
    )
    connection.execute("SET statement_timeout = '12s'")
    connection.execute("SET lock_timeout = '3s'")
    return connection


def provision_database(host, port, admin, admin_password, password):
    """Create the dedicated role and its database through the maintenance connection."""
    with psycopg.connect(
        host=host,
        port=port,
        dbname="postgres",
        user=admin,
        password=admin_password,
        autocommit=True,
        connect_timeout=5,
    ) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", ("reload_app",)
        ).fetchone()
        if not exists:
            connection.execute(
                sql.SQL("CREATE ROLE reload_app LOGIN PASSWORD {}").format(
                    sql.Literal(password)
                )
            )
        owner = connection.execute(
            """
            SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s
        """,
            ("reload",),
        ).fetchone()
        if owner is None:
            connection.execute("CREATE DATABASE reload OWNER reload_app")
        elif owner[0] != "reload_app":
            raise ValueError(
                "База reload уже принадлежит другому пользователю. Укажите своё подключение."
            )
    with connect(
        host=host, port=port, dbname="reload", user="reload_app", password=password
    ):
        pass
