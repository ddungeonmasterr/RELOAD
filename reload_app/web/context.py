"""Explicit account context; trusted maintenance defaults to workspace one."""

from contextvars import ContextVar
from functools import partial

actor = ContextVar("reload_actor", default=None)


def workspace_id():
    user = actor.get()
    return user["workspace_id"] if user else 1


async def web_io(function, *args, **kwargs):
    from nicegui import run, ui
    from reload_app.services.accounts import session_user

    token = getattr(ui.context.client, "reload_token", "")
    if not token:
        raise ValueError("Сеанс завершён. Войдите снова.")

    def secured():
        user = session_user(token)
        if not user:
            raise ValueError("Сеанс завершён. Войдите снова.")
        marker = actor.set(user)
        try:
            return function(*args, **kwargs)
        finally:
            actor.reset(marker)

    return await run.io_bound(partial(secured))
