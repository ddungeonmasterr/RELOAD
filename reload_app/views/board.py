from .theme import ui_button
from nicegui import ui
import psycopg
from reload_app.web.context import web_io
from reload_app.database.projects import fetch_all, save_project, claim_project
from reload_app.services.catalog import STATUSES
from reload_app.services.projects import deadline_state, money
from .projects import project_details
from .theme import badge, notify_error, shell


@ui.page("/board")
async def board_page():
    shell(
        "/board",
        "Доска заказов",
        "Переносите заказы между состояниями или используйте меню в карточке.",
    )
    search = (
        ui.input("Поиск по заказу или клиенту")
        .props("outlined dense clearable debounce=300")
        .classes("w-full max-w-lg")
    )
    content = ui.row().classes("w-full items-start flex-nowrap overflow-x-auto gap-4")
    drag = {"order": None}
    sync = {"snapshot": None, "busy": False}

    async def take(key):
        try:
            await web_io(claim_project, key)
            ui.notify("Заказ закреплён за вами.", type="positive")
        except (ValueError, psycopg.Error) as error:
            notify_error(error)
        await refresh()

    async def move(snapshot, status):
        if snapshot["status"] == status:
            return
        try:
            await web_io(save_project, {**snapshot, "status": status}, snapshot)
            ui.notify("Состояние заказа сохранено.", type="positive")
        except (ValueError, psycopg.Error) as error:
            notify_error(error)
        finally:
            await refresh()

    async def refresh():
        try:
            records = await web_io(fetch_all, search.value or "")
        except (ValueError, psycopg.Error) as error:
            notify_error(error)
            return
        signature = [
            (r["id"], r["updated_at"], r.get("assigned_name")) for r in records
        ]
        if signature == sync["snapshot"] or drag["order"] is not None:
            return
        sync["snapshot"] = signature
        content.clear()
        with content:
            for status in STATUSES:
                orders = [r for r in records if r["status"] == status]
                with ui.column().classes("board-column") as lane:
                    lane.on("dragover.prevent", lambda: None, throttle=0.4)

                    async def drop(_, target=status):
                        snapshot = drag["order"]
                        drag["order"] = None
                        if snapshot:
                            await move(snapshot, target)

                    lane.on("drop.prevent", drop)
                    with ui.row().classes("w-full items-center justify-between mb-3"):
                        badge(status)
                        ui.label(str(len(orders))).classes("reload-muted text-xs")
                    for p in orders:
                        with (
                            ui.card()
                            .props("flat bordered draggable=true tabindex=0")
                            .classes("board-card w-full p-4 gap-3") as card
                        ):
                            card.on(
                                "dragstart", lambda _, order=p: drag.update(order=order)
                            )
                            ui.label(p["service"]).classes("reload-muted text-xs")
                            ui.label(p["name"]).classes("font-bold break-words")
                            ui.label(p["client"]).classes("reload-muted text-sm")
                            ui.label(
                                "Исполнитель: "
                                + (p.get("assigned_name") or "не назначен")
                            ).classes("reload-muted text-xs")
                            if not p.get("assigned_to") and p["status"] != "Завершён":
                                ui_button(
                                    "Взять в работу",
                                    on_click=lambda _, key=p["id"]: take(key),
                                ).props("flat dense")
                            with ui.row().classes(
                                "w-full justify-between items-center"
                            ):
                                ui.label(money(p["budget"])).classes(
                                    "font-semibold text-sm"
                                )
                                ui.label(
                                    p["deadline"].strftime("%d.%m")
                                    if p["deadline"]
                                    else "Без срока"
                                ).classes("reload-muted text-xs")
                            if risk := deadline_state(p):
                                badge(risk)
                            with ui.row().classes(
                                "w-full items-center justify-between"
                            ):
                                ui_button(
                                    "Открыть",
                                    on_click=lambda _, key=p["id"]: project_details(
                                        key, refresh
                                    ),
                                ).props("flat dense")
                                select = (
                                    ui.select(STATUSES, value=status, label="Состояние")
                                    .props("outlined dense")
                                    .classes("w-full")
                                )

                                async def changed(event, snapshot=p):
                                    await move(snapshot, event.value)

                                select.on_value_change(changed)
                    if not orders:
                        ui.label(
                            "Перетащите заказ сюда или измените его состояние в карточке."
                        ).classes("helper py-4")

    search.on_value_change(refresh)
    await refresh()

    async def poll():
        if sync["busy"]:
            return
        sync["busy"] = True
        try:
            await refresh()
        finally:
            sync["busy"] = False

    ui.timer(5, poll)
