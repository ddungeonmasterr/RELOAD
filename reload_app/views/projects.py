from .theme import ui_button
from reload_app.web.context import web_io
from datetime import date, timedelta

import psycopg
from nicegui import ui

from reload_app.database import projects as repo
from reload_app.services.catalog import SERVICES, STATUSES
from reload_app.services.projects import (
    deadline_state,
    export_csv,
    import_csv,
    money,
    project_data,
)
from .theme import badge, column, date_field, notify_error, section, shell, table

ERRORS = (ValueError, psycopg.Error)


def serialize(row):
    return {
        **{key: row[key] for key in ("id", "name", "client", "service", "status")},
        "deadline": row["deadline"].isoformat() if row["deadline"] else "—",
        "risk": deadline_state(row),
        "budget": row["budget"],
        "budget_label": money(row["budget"]),
        "assigned_name": row.get("assigned_name") or "Не назначен",
    }


def project_dialog(on_saved, existing=None):
    saved = existing or {}
    deadline = saved.get("deadline") if existing else date.today() + timedelta(days=14)
    with ui.dialog() as dialog, ui.card().classes("w-full max-w-[630px] p-6 gap-3"):
        section("Редактировать заказ" if existing else "Новый заказ")
        with ui.grid(columns=2).classes("w-full max-sm:grid-cols-1 gap-3"):
            fields = {
                "name": ui.input("Название *", value=saved.get("name", "")).props(
                    "maxlength=160 outlined"
                ),
                "client": ui.input("Клиент *", value=saved.get("client", "")).props(
                    "maxlength=160 outlined"
                ),
                "service": ui.select(
                    sorted(set(SERVICES) | {saved.get("service", SERVICES[0])}),
                    value=saved.get("service", SERVICES[0]),
                    label="Услуга",
                ).props("outlined"),
                "status": ui.select(
                    STATUSES, value=saved.get("status", STATUSES[0]), label="Статус"
                ).props("outlined"),
                "deadline": date_field(
                    "Срок сдачи", deadline.isoformat() if deadline else None
                ),
                "budget": ui.input(
                    "Бюджет, ₸", value=str(saved.get("budget", 0))
                ).props("inputmode=numeric outlined"),
            }
        fields["task"] = (
            ui.textarea("Описание задачи", value=saved.get("task", ""))
            .props("outlined autogrow maxlength=5000")
            .classes("w-full")
        )
        form_error = ui.label("").classes("form-error").props("role=alert")
        with ui.row().classes("justify-end w-full"):
            ui_button("Отмена", on_click=dialog.close).props("flat no-caps")

            async def submit():
                save.disable()
                try:
                    data = project_data(
                        {key: item.value for key, item in fields.items()}
                    )
                    await web_io(repo.save_project, data, existing)
                except ERRORS as error:
                    form_error.set_text(
                        str(error)
                        if isinstance(error, ValueError)
                        else "Сохранение не выполнено. Проверьте подключение."
                    )
                    notify_error(error)
                else:
                    dialog.close()
                    ui.notify(
                        "Изменения сохранены" if existing else "Заказ создан",
                        type="positive",
                    )
                    await on_saved()
                finally:
                    save.enable()

            save = ui_button("Сохранить", icon="check", on_click=submit).props(
                "unelevated no-caps text-color=black"
            )
    dialog.open()


async def project_details(project_id, on_changed):
    try:
        record = await web_io(repo.fetch_one, project_id)
        if record is None:
            raise ValueError("Заказ уже удалён.")
    except ERRORS as error:
        notify_error(error)
        return

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-[610px] p-6 gap-4"):
        with ui.row().classes("w-full items-start justify-between"):
            with ui.column().classes("gap-1 min-w-0"):
                ui.label(record["name"]).classes("text-2xl font-bold break-all")
                ui.label(f"{record['client']} · {record['service']}").classes(
                    "reload-muted"
                )
            ui_button(icon="close", on_click=dialog.close).props(
                "flat round color=white"
            ).tooltip("Закрыть")
        ui.label(
            "Исполнитель: " + (record.get("assigned_name") or "не назначен")
        ).classes("reload-muted")
        if not record.get("assigned_to") and record["status"] != "Завершён":

            async def take():
                take_button.disable()
                try:
                    await web_io(repo.claim_project, record["id"])
                    dialog.close()
                    await on_changed()
                except ERRORS as error:
                    notify_error(error)
                    take_button.enable()

            take_button = ui_button("Взять в работу", on_click=take)
        with ui.row().classes("items-center"):
            badge(record["status"])
            if risk := deadline_state(record):
                badge(risk)
        with ui.grid(columns=2).classes("w-full"):
            for title, value in (
                ("Бюджет", money(record["budget"])),
                ("Срок", record["deadline"] or "Без срока"),
            ):
                with ui.column().classes("gap-0"):
                    ui.label(title).classes("reload-muted text-sm")
                    ui.label(str(value)).classes("font-semibold")
        if record["task"]:
            ui.label(record["task"]).classes("whitespace-pre-wrap break-words w-full")
        with ui.row().classes("justify-between w-full"):

            def edit():
                dialog.close()
                project_dialog(on_changed, record)

            def confirm_delete():
                with ui.dialog() as confirm, ui.card().classes("p-5"):
                    section("Удалить заказ?")
                    ui.label(record["name"]).classes("break-all")

                    async def remove():
                        remove_button.disable()
                        try:
                            await web_io(repo.delete_project, record)
                        except ERRORS as error:
                            notify_error(error)
                        else:
                            confirm.close()
                            dialog.close()
                            ui.notify("Заказ удалён", type="positive")
                            await on_changed()
                        finally:
                            remove_button.enable()

                    with ui.row().classes("justify-end w-full"):
                        ui_button("Отмена", on_click=confirm.close).props(
                            "flat no-caps"
                        )
                        remove_button = ui_button("Удалить", on_click=remove).props(
                            "unelevated no-caps color=negative"
                        )
                confirm.open()

            ui_button("Удалить", icon="delete_outline", on_click=confirm_delete).props(
                "flat no-caps color=negative"
            )
            ui_button("Редактировать", icon="edit", on_click=edit).props(
                "unelevated no-caps text-color=black"
            )
    dialog.open()


@ui.page("/projects")
async def projects_page(
    new: bool = False, q: str = "", status: str = "", risk: str = "", open: int = 0
):
    shell(
        "/projects", "Реестр заказов", "Поиск, сроки и карточки заказов дизайн-студии."
    )
    with ui.card().classes("w-full p-4 md:p-5 gap-4").props("flat bordered"):
        with ui.row().classes("w-full items-center gap-3"):
            search = (
                ui.input("Поиск по заказу, клиенту или услуге", value=q)
                .props("outlined dense debounce=300 clearable")
                .classes("grow min-w-[225px]")
            )
            with search.add_slot("prepend"):
                __import__("reload_app.views.theme", fromlist=["icon"]).icon("search")
            statuses = (
                ui.select(
                    STATUSES,
                    value=status if status in STATUSES else None,
                    label="Статус",
                )
                .props("outlined dense clearable")
                .classes("min-w-[145px]")
            )
            services = (
                ui.select(SERVICES, label="Услуга")
                .props("outlined dense clearable")
                .classes("min-w-[150px]")
            )
            risks = (
                ui.select(
                    ["Просрочено", "До 7 дней", "Без срока"],
                    value="Просрочено" if risk == "late" else None,
                    label="Срок",
                )
                .props("outlined dense clearable")
                .classes("min-w-[130px]")
            )
        with ui.row().classes("items-center w-full"):
            minimum = (
                ui.number("Бюджет от, ₸", min=0)
                .props("outlined dense clearable")
                .classes("w-40")
            )
            maximum = (
                ui.number("Бюджет до, ₸", min=0)
                .props("outlined dense clearable")
                .classes("w-40")
            )
            sorting = (
                ui.select(
                    {
                        "deadline": "По сроку",
                        "budget_desc": "По бюджету ↓",
                        "budget_asc": "По бюджету ↑",
                        "created": "Сначала новые",
                    },
                    value="deadline",
                    label="Порядок",
                )
                .props("outlined dense")
                .classes("w-48")
            )

            def reset():
                for element in (search, statuses, services, risks, minimum, maximum):
                    element.set_value(None)
                sorting.set_value("deadline")

            ui_button("Сбросить", on_click=reset).props("flat no-caps")

            count = ui.label("").classes("reload-muted text-sm")
            ui.space()
            ui_button(
                "Импорт CSV", icon="upload_file", on_click=lambda: open_import()
            ).props("flat no-caps")
            ui_button(
                "Экспорт CSV", icon="download", on_click=lambda: download()
            ).props("flat no-caps")
    grid = table(
        [
            column("name", "Заказ"),
            column("client", "Клиент"),
            column("service", "Услуга"),
            column("status", "Статус"),
            column("assigned_name", "Исполнитель"),
            column("deadline", "Срок"),
            column("risk", "Контроль"),
            column("budget_label", "Бюджет", numeric=True, sortable=False),
        ],
        [],
        clickable=True,
    )
    data = []
    revision = 0

    async def refresh():
        nonlocal data, revision
        revision += 1
        current = revision
        try:
            rows = await web_io(
                repo.fetch_all,
                (search.value or "").strip(),
                statuses.value or "",
                services.value or "",
            )
        except ERRORS as error:
            if current == revision:
                notify_error(error)
            return
        if current != revision:
            return
        data = [
            row
            for row in rows
            if not risks.value
            or (
                row["deadline"] is None
                if risks.value == "Без срока"
                else deadline_state(row) == risks.value
            )
        ]
        if minimum.value is not None:
            data = [row for row in data if row["budget"] >= minimum.value]
        if maximum.value is not None:
            data = [row for row in data if row["budget"] <= maximum.value]
        if sorting.value == "budget_desc":
            data.sort(key=lambda row: -row["budget"])
        elif sorting.value == "budget_asc":
            data.sort(key=lambda row: row["budget"])
        elif sorting.value == "created":
            data.sort(key=lambda row: (row["created"], row["id"]), reverse=True)
        grid.rows = [serialize(row) for row in data]
        count.set_text(f"Найдено заказов · {len(data)}")

    def download():
        ui.download.content(export_csv(data), "reload_projects.csv", "text/csv")

    def open_import():
        with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-md"):
            section(
                "Импорт заказов",
                "Выберите CSV из RELOAD. Повторный импорт тех же записей пропускается.",
            )

            async def upload(event):
                try:
                    count = await web_io(import_csv, await event.file.read())
                except ERRORS as error:
                    notify_error(error)
                    uploader.reset()
                else:
                    dialog.close()
                    ui.notify(
                        f"Импортировано заказов · {count}"
                        if count
                        else "Этот набор уже импортирован",
                        type="positive",
                    )
                    await refresh()

            uploader = ui.upload(
                on_upload=upload,
                auto_upload=True,
                max_file_size=8_000_000,
                on_rejected=lambda: ui.notify(
                    "Выберите CSV размером до 8 МБ.", type="warning"
                ),
            )
            uploader.props("accept=.csv").classes("w-full")
            ui_button("Закрыть", on_click=dialog.close).props("flat no-caps")
        dialog.open()

    async def open_row(event):
        await project_details(event.args[1]["id"], refresh)

    grid.on("rowClick", open_row, [[], ["id"]])
    grid.add_slot(
        "body-cell-name",
        '<q-td :props="props"><button class="table-order-link" @click.stop="$parent.$emit(\'open-order\',props.row.id)">{{props.row.name}}</button></q-td>',
    )

    async def open_accessible(event):
        await project_details(event.args, refresh)

    grid.on("open-order", open_accessible)

    for element in (search, statuses, services, risks, minimum, maximum, sorting):
        element.on_value_change(refresh)
    await refresh()
    ui.timer(5, refresh)
    if new:
        project_dialog(refresh)
    if open:
        await project_details(open, refresh)
