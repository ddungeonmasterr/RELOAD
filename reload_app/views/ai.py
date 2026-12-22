from .theme import ui_button, expansion
from reload_app.web.context import web_io

"""AI decision support in the browser, backed by the same Python services as Qt."""
from copy import deepcopy
import json

import psycopg
from nicegui import ui

from reload_app.database.ai import run_and_save, recent_ai, fetch_ai
from reload_app.database.expert import recent_assessments, fetch_assessment
from reload_app.database.projects import fetch_all
from reload_app.services.ai import DEFAULT_MODEL, MODEL, request_body, self_check
from reload_app.services.expert import demo_assessment
from .theme import shell, section, table, column, notify_error


@ui.page("/ai")
async def ai_page():
    shell(
        "/ai",
        "ИИ-аналитик",
        "Сопоставьте рейтинг заказов с риском сроков и сохраните объяснение в PostgreSQL.",
    )
    state = {"data": None, "record": None}
    with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
        section(
            "Данные для анализа",
            "Выберите сохранённую экспертную оценку или загрузите учебный пример из текущих заказов.",
        )
        source_select = (
            ui.select({}, label="Сохранённая экспертная оценка")
            .props("outlined")
            .classes("w-full")
        )
        source_label = ui.label("Набор не выбран.").classes("reload-muted")

        async def load_sources():
            rows = await web_io(recent_assessments)
            source_select.set_options(
                {r["id"]: f"№{r['id']} · {r['title']}" for r in rows}
            )

        async def pick_source(event):
            if event.value is None:
                return
            try:
                row = await web_io(fetch_assessment, event.value)
                if not row:
                    raise ValueError("Оценка отсутствует.")
                state["data"] = deepcopy(row["input_data"])
                source_label.set_text(
                    f"{row['title']} · {row['source']} · заказов: {len(state['data']['alternatives'])}"
                )
            except (ValueError, psycopg.Error) as error:
                notify_error(error)

        source_select.on_value_change(pick_source)

        async def demo():
            try:
                projects = await web_io(fetch_all)
                state["data"] = demo_assessment(projects)
                source_label.set_text(
                    "Учебный пример: "
                    + ", ".join(a["name"] for a in state["data"]["alternatives"])
                )
            except (ValueError, psycopg.Error) as error:
                notify_error(error)

        with ui.row():
            ui_button("Загрузить учебный пример", icon="science", on_click=demo).props(
                "outline no-caps"
            )
            ui_button(
                "Обновить список оценок", icon="refresh", on_click=load_sources
            ).props("flat no-caps")
        provider = (
            ui.select(
                {
                    "local_ml": "Локальная обученная ML-модель",
                    "openai_api": "OpenAI API",
                },
                value="local_ml",
                label="Режим ИИ",
            )
            .props("outlined")
            .classes("w-full")
        )
        api_options = ui.column().classes("w-full gap-3")
        with api_options:
            model = (
                ui.input("Модель OpenAI", value=DEFAULT_MODEL)
                .props("outlined")
                .classes("w-full")
            )
            key = (
                ui.input(
                    "Личный API-ключ · не сохраняется",
                    password=True,
                    password_toggle_button=True,
                )
                .props("outlined")
                .classes("w-full")
            )
            consent = ui.checkbox(
                "Отправить обезличенные баллы, сроки и статусы в OpenAI API",
                value=False,
            )
            ui.label(
                "Названия, клиенты, бюджеты, задания и имена экспертов не передаются. Запрос может расходовать баланс API."
            ).classes("reload-muted text-sm")
        api_options.bind_visibility_from(
            provider, "value", lambda value: value == "openai_api"
        )
        ui.label(
            "Локальная модель: логистическая регрессия, обучение на 1600 синтетических наблюдениях. "
            f"На 400 отложенных синтетических наблюдениях accuracy {MODEL['metrics']['accuracy']:.3f}, "
            f"Brier {MODEL['metrics']['brier']:.3f}. Это учебная модель, не проверенный прогноз реальных заказов."
        ).classes("reload-muted text-sm")
        preview_output = ui.column().classes("w-full")

        def preview():
            try:
                if state["data"] is None:
                    raise ValueError("Сначала выберите набор для анализа.")
                body = request_body(state["data"], model.value.strip())
                preview_output.clear()
                with preview_output:
                    ui.label("Обезличенный JSON для OpenAI API").classes(
                        "font-semibold"
                    )
                    ui.code(body["input"], language="json").classes("w-full")
            except ValueError as error:
                notify_error(error)

        async def analyze_now():
            submit.disable()
            try:
                if state["data"] is None:
                    raise ValueError("Сначала выберите набор для анализа.")
                data = deepcopy(state["data"])
                record = await web_io(
                    run_and_save,
                    data,
                    provider.value,
                    key.value.strip(),
                    model.value.strip(),
                    consent.value,
                )
                show_record(record)
                await load_ai_history()
                ui.notify(f"Анализ ИИ №{record['id']} сохранён", type="positive")
            except (ValueError, psycopg.Error) as error:
                notify_error(error)
            finally:
                submit.enable()

        async def check():
            result = await web_io(self_check)
            output.clear()
            with output:
                section("Проверка ML на трёх наборах", result["limitation"])
                table(
                    [
                        column("dataset", "Набор"),
                        column("name", "Заказ"),
                        column("risk", "Индекс риска"),
                    ],
                    [
                        {
                            "id": f"{i}-{j}",
                            "dataset": d["dataset"],
                            "name": r["name"],
                            "risk": f"{r['risk']:.1%}",
                        }
                        for i, d in enumerate(result["datasets"])
                        for j, r in enumerate(d["results"])
                    ],
                    page_size=0,
                ).props("hide-bottom")

        with ui.row().classes("gap-3"):
            submit = ui_button(
                "Анализировать и сохранить", icon="auto_awesome", on_click=analyze_now
            ).props("no-caps text-color=black")
            ui_button(
                "Какие данные получает ИИ", icon="visibility", on_click=preview
            ).props("outline no-caps")
            ui_button(
                "Проверить ML на 3 наборах", icon="fact_check", on_click=check
            ).props("outline no-caps")
    output = ui.column().classes("w-full gap-4")

    def show_record(record):
        if not record:
            raise ValueError("Анализ отсутствует.")
        state["record"] = record
        data, result = record["input_data"], record["result"]
        names = {a["project_id"]: a["name"] for a in data["alternatives"]}
        output.clear()
        with output:
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                section(
                    f"Анализ ИИ №{record['id']} · {result['provider']}",
                    f"Модель: {result['model']} · {result['date']}",
                )
                ui.label(result["summary"]).classes("text-base")
                ui.label(
                    "Рекомендован: "
                    + names.get(
                        result["recommended_project_id"], "Нет активных заказов"
                    )
                ).classes("text-xl font-semibold text-lime-200")
                table(
                    [
                        column("name", "Заказ"),
                        column("level", "Риск срока"),
                        column("risk", "Индекс риска"),
                    ],
                    [
                        {
                            "id": r["project_id"],
                            "name": names[r["project_id"]],
                            "level": r["level"],
                            "risk": f"{r['risk']:.1%}"
                            if r["risk"] is not None
                            else "Не прогнозируется",
                        }
                        for r in result["items"]
                    ],
                    page_size=0,
                ).props("hide-bottom")
                for row in result["items"]:
                    with expansion(
                        names[row["project_id"]] + " · объяснение",
                        icon="insights",
                        value=True,
                    ).classes("w-full"):
                        ui.label(row["evidence"]).classes("reload-muted text-sm")
                        ui.label(row["reason"])
                        ui.label("Действие: " + row["action"]).classes("font-semibold")
                        if row["factors"]:
                            ui.label(
                                "Вклады в логит: "
                                + "; ".join(
                                    f"{f['name']}: {f['logit_contribution']:+.3f}"
                                    for f in row["factors"]
                                )
                            ).classes("reload-muted text-sm")
                for limit in result["limitations"]:
                    ui.label(limit).classes("reload-muted text-sm")
                ui_button(
                    "Скачать анализ JSON",
                    icon="download",
                    on_click=lambda: ui.download.content(
                        json.dumps(
                            {"id": record["id"], "input_data": data, "result": result},
                            ensure_ascii=False,
                            indent=2,
                        ),
                        "reload_ai_analysis.json",
                        "application/json",
                    ),
                ).props("outline no-caps")

    with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
        section(
            "История ИИ",
            "Запись содержит исходные данные, режим, модель, результат и ограничения. API-ключей здесь нет.",
        )
        history = (
            ui.select({}, label="Сохранённый анализ ИИ")
            .props("outlined")
            .classes("w-full")
        )

        async def load_ai_history():
            rows = await web_io(recent_ai)
            history.set_options(
                {
                    r[
                        "id"
                    ]: f"№{r['id']} · {r['provider']} · {r['created_at']:%d.%m.%Y %H:%M}"
                    for r in rows
                }
            )

        async def open_record(event):
            if event.value is None:
                return
            try:
                show_record(await web_io(fetch_ai, event.value))
            except (ValueError, psycopg.Error) as error:
                notify_error(error)

        history.on_value_change(open_record)
        ui_button(
            "Обновить историю ИИ", icon="refresh", on_click=load_ai_history
        ).props("flat no-caps")
    try:
        await load_sources()
        await load_ai_history()
    except psycopg.Error as error:
        notify_error(error)
