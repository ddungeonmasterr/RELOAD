from .theme import date_field, ui_button
from uuid import uuid4
from datetime import date
from nicegui import ui
import psycopg
from reload_app.web.context import web_io
from reload_app.database import activity, projects, expert, ai, experiments
from reload_app.services import reports
from .theme import shell, section, table, column, notify_error


@ui.page("/history")
async def history():
    shell(
        "/history",
        "История действий",
        "Изменения заказов, расчёты, экспорт и отправка отчётов.",
    )
    with ui.row().classes("w-full items-center"):
        search = (
            ui.input("Поиск по пользователю, объекту или описанию")
            .props("outlined dense debounce=300 clearable")
            .classes("grow")
        )
        action = (
            ui.select(
                [
                    "Создание",
                    "Изменение",
                    "Удаление",
                    "Расчёт",
                    "Экспорт",
                    "Отправка",
                    "Ошибка отправки",
                    "Импорт",
                    "Регистрация",
                    "Смена пароля",
                ],
                label="Действие",
            )
            .props("outlined dense clearable")
            .classes("w-52")
        )
    grid = table(
        [
            column("created", "Время"),
            column("actor_name", "Пользователь"),
            column("action", "Действие"),
            column("object_type", "Объект"),
            column("detail", "Описание"),
        ],
        [],
    )

    async def refresh():
        try:
            rows = await web_io(activity.recent, search.value or "", action.value or "")
            grid.rows = [
                {
                    **r,
                    "created": r["created_at"].astimezone().strftime("%d.%m.%Y %H:%M"),
                }
                for r in rows
            ]
        except (ValueError, psycopg.Error) as error:
            notify_error(error)

    search.on_value_change(refresh)
    action.on_value_change(refresh)
    await refresh()


@ui.page("/reports")
async def reports_page():
    shell(
        "/reports", "Отчёты", "Выберите данные, проверьте состав и сохраните результат."
    )
    state = {"attachment": None, "delivery": str(uuid4())}
    with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
        section(
            "Состав отчёта",
            "Бюджеты заказов и сохранённые результаты выбранного анализа.",
        )
        with ui.row().classes("w-full gap-4"):
            search = (
                ui.input("Заказ или клиент").props("outlined clearable").classes("grow")
            )
            start = date_field("Создан с")
            end = date_field("Создан по")
            fmt = (
                ui.select(["pdf", "docx", "csv", "json"], value="pdf", label="Формат")
                .props("outlined")
                .classes("w-32")
            )
        options = {}
        snapshots = {}
        for kind, fetch in [
            ("Эксперты", expert.recent_assessments),
            ("ИИ", ai.recent_ai),
            ("Стратегии", experiments.recent_runs),
        ]:
            for item in await web_io(fetch):
                key = f"{kind}:{item['id']}"
                options[key] = f"{kind} · №{item['id']}"
                snapshots[key] = (kind, item["id"])
        analysis = (
            ui.select(options, label="Дополнить сохранённым анализом")
            .props("outlined clearable")
            .classes("w-full")
        )
        preview = ui.column().classes("w-full gap-2")

        async def build():
            rows = await web_io(projects.fetch_all, search.value or "")
            if start.value and end.value and start.value > end.value:
                raise ValueError("Начало периода должно быть раньше конца.")
            if start.value:
                rows = [
                    r for r in rows if r["created"] >= date.fromisoformat(start.value)
                ]
            if end.value:
                rows = [
                    r for r in rows if r["created"] <= date.fromisoformat(end.value)
                ]
            snapshot = None
            if analysis.value:
                kind, key = snapshots[analysis.value]
                fetch = {
                    "Эксперты": expert.fetch_assessment,
                    "ИИ": ai.fetch_ai,
                    "Стратегии": experiments.fetch_run,
                }[kind]
                snapshot = await web_io(fetch, key)
            filters = f"Поиск: {search.value or 'любой'}; создан с {start.value or 'начала'} по {end.value or 'сегодня'}"
            return rows, filters, snapshot

        async def show_preview():
            try:
                rows, filters, snapshot = await build()
                preview.clear()
                with preview:
                    section(f"В отчёте {len(rows)} заказов", filters)
                    ui.label(
                        "Бюджеты: "
                        + __import__(
                            "reload_app.services.projects", fromlist=["money"]
                        ).money(sum(r["budget"] for r in rows))
                    )
                    for row in rows[:5]:
                        ui.label(row["name"] + " · " + row["client"]).classes(
                            "reload-muted text-sm"
                        )
                    if snapshot:
                        ui.label(
                            "Будет приложен выбранный сохранённый анализ."
                        ).classes("helper")
                    if fmt.value == "csv" and snapshot:
                        ui.label(
                            "CSV содержит только реестр заказов. Для анализа выберите PDF, DOCX или JSON."
                        ).classes("helper")
            except (ValueError, psycopg.Error) as error:
                notify_error(error)

        async def download():
            button.disable()
            try:
                rows, filters, snapshot = await build()
                state["attachment"] = await web_io(
                    reports.generate, fmt.value, rows, filters, snapshot
                )
                state["delivery"] = str(uuid4())
                content, filename, mime = state["attachment"]
                ui.download.content(content, filename, mime)
                ui.notify(
                    "Отчёт сформирован. Его можно отправить ниже.", type="positive"
                )
            except (ValueError, psycopg.Error, ImportError) as error:
                notify_error(error)
            finally:
                button.enable()

        with ui.row():
            ui_button(
                "Предварительный просмотр", icon="visibility", on_click=show_preview
            ).props("outline")
            button = ui_button(
                "Сформировать и скачать", icon="download", on_click=download
            ).props("unelevated text-color=black")
    with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
        section(
            "Отправить отчёт",
            "Отправляется последний сформированный файл. Для нового состава сформируйте его заново.",
        )
        recipient = (
            ui.input("Адрес получателя")
            .props("outlined type=email")
            .classes("w-full max-w-lg")
        )
        subject = (
            ui.input("Тема", value="RELOAD · Отчёт дизайн-студии")
            .props("outlined maxlength=160")
            .classes("w-full max-w-lg")
        )

        async def send():
            send_button.disable()
            try:
                if not state["attachment"]:
                    raise ValueError("Сначала сформируйте отчёт.")
                await web_io(
                    reports.send_report,
                    state["delivery"],
                    recipient.value,
                    subject.value,
                    state["attachment"],
                )
                ui.notify(
                    "Почтовый сервер принял письмо. Доставка получателю ещё не подтверждена.",
                    type="positive",
                )
            except (ValueError, psycopg.Error) as error:
                notify_error(error)
            finally:
                send_button.enable()

        send_button = ui_button(
            "Отправить отчёт", icon="mail_outline", on_click=send
        ).props("outline")


@ui.page("/settings")
async def settings():
    shell("/settings", "Настройки", "Подключения и параметры рабочего пространства.")
    with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
        section("Подключения")
        ui.label("PostgreSQL · подключение подтверждено при проверке сеанса")
        from reload_app.services.mail import mail_settings

        try:
            mail_settings()
            smtp = "Параметры заданы; реальная доставка требует проверки."
        except ValueError:
            smtp = "Не настроена. Укажите RELOAD_SMTP_* в окружении сервера."
        ui.label("Почта · " + smtp).classes("reload-muted")
        ui.label(
            "Внешний ИИ · личный ключ вводится в разделе «ИИ-аналитик» и не сохраняется."
        ).classes("reload-muted")
        ui.label(
            "Локальный ИИ доступен без внешнего ключа. Модель обучена на синтетических данных."
        ).classes("helper")
        ui.link("Открыть профиль и безопасность", "/profile")


@ui.page("/about")
async def about():
    shell(
        "/about", "О приложении", "RELOAD · система управления заказами дизайн-студии."
    )
    with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
        section("От брифа к обоснованному решению")
        ui.label(
            "Заказы, сроки, бюджеты, экспертная оценка и анализ стратегий в одной системе."
        ).classes("max-w-2xl")
        ui.label("Нигматьянов Вильнур · интерфейс и пользовательские сценарии")
        ui.label("Нариман Айдын · структура, PostgreSQL, расчёты и интеграции")
        ui.separator()
        ui.label(
            "Python · NiceGUI · PostgreSQL. Настольный интерфейс — PySide6."
        ).classes("reload-muted")
        ui.label(
            "ИИ поддерживает решение человека. Качество прогноза на реальной студии пока не установлено."
        ).classes("helper")
