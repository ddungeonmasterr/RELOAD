"""Explicit private installer payload; never changes an initialized owner's password."""

import json
from pathlib import Path
from psycopg.types.json import Jsonb
from reload_app.database.connection import connect

PAYLOAD = Path(__file__).resolve().parents[2] / "owner_bootstrap.json"


def apply_owner_bundle(path=None):
    source = Path(path) if path else PAYLOAD
    if not source.is_file():
        return None
    data = json.loads(source.read_text(encoding="utf-8"))
    from .accounts import email_address

    email = email_address(data["email"])
    hashed = data["password_hash"]
    name = str(data["name"]).strip()
    if not hashed.startswith("scrypt$32768$8$1$") or not 1 <= len(name) <= 160:
        raise ValueError("Проверьте установочный файл владельца.")
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(7211286)")
        previous = c.execute(
            "SELECT value FROM application_meta WHERE key='owner_initialized'"
        ).fetchone()
        if previous:
            return c.execute(
                "SELECT id,name,email FROM accounts WHERE id=%s AND role='Владелец'",
                (previous["value"]["id"],),
            ).fetchone()
        collision = c.execute(
            "SELECT id FROM accounts WHERE email=%s", (email,)
        ).fetchone()
        if collision:
            raise ValueError(
                "Логин подготовленного владельца занят. Существующий пароль не изменён."
            )
        c.execute("UPDATE accounts SET role='Пользователь' WHERE role='Владелец'")
        row = c.execute(
            """INSERT INTO accounts(workspace_id,name,email,password_hash,role) VALUES(1,%s,%s,%s,'Владелец') RETURNING id,name,email""",
            (name, email, hashed),
        ).fetchone()
        c.execute(
            "INSERT INTO application_meta(key,value) VALUES('owner_initialized',%s)",
            (Jsonb({"id": row["id"]}),),
        )
        # Existing accounts keep passwords and data; refresh their sessions after role changes.
        c.execute("DELETE FROM web_sessions")
        return row
