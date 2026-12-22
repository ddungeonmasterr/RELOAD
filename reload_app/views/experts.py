from .theme import ui_button, expansion
from reload_app.web.context import web_io
from copy import deepcopy
from datetime import date
from uuid import uuid4

import psycopg
from nicegui import ui

from reload_app.database.expert import (
    fetch_assessment,
    recent_assessments,
    save_assessment,
)
from reload_app.database.projects import fetch_all
from reload_app.services.expert import (
    CRITERIA,
    RULES,
    calculate,
    demo_assessment,
    sensitivity,
)
from reload_app.services.expert_export import csv_report, json_report
from .theme import column, notify_error, section, shell, table

ERRORS = (ValueError, psycopg.Error)


def show_results(data, result):
    ranking = result["ranking"]
    winners = " / ".join(
        r["name"] for r in ranking if r["project_id"] in result["winners"]
    )
    with ui.row().classes("reload-hero items-center justify-between w-full p-5 gap-4"):
        with ui.column().classes("gap-1"):
            ui.label("Рекомендуемая очередь").classes("text-lime-200 text-sm")
            ui.label(winners or "Все выбранные заказы завершены").classes(
                "text-2xl font-bold"
            )
            ui.label(data["basis"]).classes("reload-muted text-sm")
        if result["gap"] is not None:
            ui.label(f"Отрыв от второго места · {result['gap']:.2f}").classes(
                "font-semibold"
            )
    table(
        [
            column("rank", "Место"),
            column("name", "Заказ"),
            column("score", "Итог из 10"),
            column("rules", "Сработавшие правила"),
        ],
        [
            {
                "id": r["project_id"],
                "rank": r["rank"] or "Завершён",
                "name": r["name"],
                "score": f"{r['score']:.3f}",
                "rules": ", ".join(x["code"] for x in r["rules"]) or "—",
            }
            for r in ranking
        ],
        page_size=0,
    ).props("hide-bottom")
    for row in ranking:
        with expansion(
            f"{row['name']} · {row['score']:.3f} балла",
            icon="insights",
            value=row["rank"] == 1,
        ).classes("w-full"):
            table(
                [
                    column("name", "Критерий"),
                    column("weight", "Вес"),
                    column("mean", "Средний балл"),
                    column("part", "Вклад в итог"),
                    column("range", "Размах"),
                    column("sd", "Отклонение"),
                ],
                [
                    {
                        "id": c["key"],
                        "name": c["name"],
                        "weight": f"{100 * result['weights'][c['key']]:.1f}%",
                        "mean": f"{row['averages'][c['key']]:.3f}",
                        "part": f"{row['contributions'][c['key']]:.3f}",
                        "range": f"{row['spread'][c['key']]:.1f}",
                        "sd": f"{row['deviation'][c['key']]:.3f}",
                    }
                    for c in data["criteria"]
                ],
                page_size=0,
            ).props("hide-bottom")
            for rule in row["rules"]:
                ui.label(f"{rule['code']} · {rule['text']}").classes("text-sm")
            if not row["rules"]:
                ui.label(
                    "Специальные условия правил не сработали. Следуйте рейтингу."
                ).classes("reload-muted")
    scenarios = sensitivity(data, today=date.fromisoformat(result["date"]))
    stable = sum(row["stable"] for row in scenarios)
    ui.label(
        f"Устойчивость лидера · {stable} из {len(scenarios)} сценариев изменения весов на ±20%"
    ).classes("text-lg font-semibold")
    with expansion("Проверка чувствительности весов", icon="tune").classes("w-full"):
        table(
            [
                column("criterion", "Изменяемый критерий"),
                column("change", "Изменение веса"),
                column("winner", "Лидер"),
                column("stable", "Лидер сохранён"),
            ],
            [
                {
                    "id": i,
                    "criterion": s["criterion"],
                    "change": f"{s['change']:+.0f}%",
                    "winner": " / ".join(
                        r["name"] for r in ranking if r["project_id"] in s["winners"]
                    ),
                    "stable": "Да" if s["stable"] else "Нет",
                }
                for i, s in enumerate(scenarios)
            ],
            page_size=0,
        ).props("hide-bottom")
    with ui.row():
        ui_button(
            "Скачать CSV",
            icon="download",
            on_click=lambda: ui.download.content(
                csv_report(result), "reload_expert_rating.csv", "text/csv"
            ),
        ).props("outline no-caps")
        ui_button(
            "Скачать расчёт JSON",
            icon="data_object",
            on_click=lambda: ui.download.content(
                json_report(data, result),
                "reload_expert_assessment.json",
                "application/json",
            ),
        ).props("flat no-caps")


@ui.page("/experts")
async def experts_page():
    shell(
        "/experts",
        "Экспертная оценка",
        "Выберите заказы, соберите оценки и получите объяснимую очередь работ.",
    )
    try:
        projects = {p["id"]: p for p in await web_io(fetch_all)}
    except psycopg.Error as error:
        notify_error(error)
        return
    if len(projects) < 3:
        ui.label(
            "Добавьте минимум три заказа в реестр, затем вернитесь к оценке."
        ).classes("reload-banner p-5")
        ui.link("Открыть заказы", "/projects").classes("text-lime-200")
        return
    model = {"scores": {}, "result": None, "data": None, "request_id": None}
    with ui.tabs().classes("w-full") as tabs:
        input_tab = ui.tab("Оценка", icon="edit_note")
        history_tab = ui.tab("История", icon="history")
        rules_tab = ui.tab("Правила", icon="account_tree")
    with (
        ui.tab_panels(tabs, value=input_tab)
        .props("keep-alive")
        .classes("bg-transparent w-full")
    ):
        with ui.tab_panel(input_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                title = (
                    ui.input(
                        "Название оценки", value="Очередность заказов дизайн-студии"
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                basis = (
                    ui.input(
                        "Источник оценок",
                        placeholder="Например, опрос трёх участников команды",
                    )
                    .props("outlined")
                    .classes("w-full")
                )
                selected = (
                    ui.select(
                        {
                            key: f"{p['name']} · {p['client']}"
                            for key, p in projects.items()
                        },
                        multiple=True,
                        label="Заказы для сравнения",
                        value=[],
                    )
                    .props("outlined use-chips")
                    .classes("w-full")
                )
                section(
                    "Критерии и веса",
                    "Баллы от 1 до 10. Больший балл означает более предпочтительное значение.",
                )
                ui.label(
                    "Выполнимость 10 — заказ легко завершить в срок. Веса автоматически нормируются."
                ).classes("reload-muted text-sm")
                with ui.grid(columns=4).classes("w-full max-md:grid-cols-2 gap-3"):
                    weights = [
                        ui.number(
                            c["name"], value=c["weight"], min=0, max=100, step=1
                        ).props("outlined")
                        for c in CRITERIA
                    ]
                with ui.grid(columns=3).classes("w-full max-md:grid-cols-1 gap-3"):
                    experts = [
                        ui.input(f"Эксперт {i + 1}", value=f"Эксперт {i + 1}").props(
                            "outlined"
                        )
                        for i in range(3)
                    ]
                scores_area = ui.column().classes("w-full gap-3")

                def capture_scores():
                    for key, fields in model["scores"].items():
                        cached[key] = [[field.value for field in row] for row in fields]

                cached = {}

                def rebuild():
                    capture_scores()
                    scores_area.clear()
                    model["scores"] = {}
                    with scores_area:
                        for key in selected.value or []:
                            values = cached.get(key, [[None] * 4 for _ in range(3)])
                            with expansion(
                                projects[key]["name"], icon="folder_open", value=True
                            ).classes("w-full"):
                                fields = []
                                for e in range(3):
                                    ui.label(f"Оценки эксперта {e + 1}").classes(
                                        "reload-muted text-sm"
                                    )
                                    with ui.grid(columns=4).classes(
                                        "w-full max-md:grid-cols-2 gap-2"
                                    ):
                                        fields.append(
                                            [
                                                ui.number(
                                                    c["name"],
                                                    value=values[e][j],
                                                    min=1,
                                                    max=10,
                                                    step=1,
                                                ).props("outlined dense")
                                                for j, c in enumerate(CRITERIA)
                                            ]
                                        )
                                model["scores"][key] = fields

                selected.on_value_change(rebuild)

                def populate_demo():
                    try:
                        sample = demo_assessment(list(projects.values()))
                    except ValueError as error:
                        notify_error(error)
                        return
                    capture_scores()
                    model["scores"] = {}
                    cached.clear()
                    cached.update(
                        {a["project_id"]: a["scores"] for a in sample["alternatives"]}
                    )
                    basis.set_value(sample["basis"])
                    for field, name in zip(experts, sample["experts"]):
                        field.set_value(name)
                    for field, c in zip(weights, sample["criteria"]):
                        field.set_value(c["weight"])
                    selected.set_value(
                        [a["project_id"] for a in sample["alternatives"]]
                    )
                    rebuild()
                    ui.notify(
                        "Загружены модельные оценки. Для реального опроса замените источник, экспертов и баллы.",
                        type="info",
                    )

                ui_button(
                    "Заполнить учебный пример", icon="science", on_click=populate_demo
                ).props("outline no-caps")
                ui.label(
                    "Для отчёта по реальному опросу введите полученные от экспертов баллы."
                ).classes("reload-muted text-sm")

                def read_data():
                    alternatives = []
                    for key in selected.value or []:
                        p = projects[key]
                        alternatives.append(
                            {
                                "project_id": key,
                                "name": p["name"],
                                "client": p["client"],
                                "status": p["status"],
                                "budget": p["budget"],
                                "deadline": str(p["deadline"])
                                if p["deadline"]
                                else None,
                                "scores": [
                                    [f.value for f in row]
                                    for row in model["scores"][key]
                                ],
                            }
                        )
                    return {
                        "title": title.value.strip(),
                        "basis": basis.value.strip(),
                        "experts": [f.value.strip() for f in experts],
                        "criteria": [
                            {**c, "weight": f.value} for c, f in zip(CRITERIA, weights)
                        ],
                        "alternatives": alternatives,
                    }

                async def calculate_and_save():
                    submit.disable()
                    try:
                        data = read_data()
                        result = calculate(data)
                        if data != model["data"] or result != model["result"]:
                            model["request_id"] = str(uuid4())
                        saved_id = await web_io(
                            save_assessment, data, result, model["request_id"]
                        )
                        model.update(data=deepcopy(data), result=deepcopy(result))
                        output.clear()
                        with output:
                            ui.label(
                                f"Оценка №{saved_id} сохранена в PostgreSQL · {result['date']}"
                            ).classes("text-lime-200 text-sm")
                            show_results(data, result)
                        await load_history()
                        ui.notify(f"Оценка №{saved_id} сохранена", type="positive")
                    except ERRORS as error:
                        notify_error(error)
                    finally:
                        submit.enable()

                submit = ui_button(
                    "Рассчитать и сохранить",
                    icon="auto_awesome",
                    on_click=calculate_and_save,
                ).props("unelevated no-caps text-color=black")
            output = ui.column().classes("w-full gap-4")

        with ui.tab_panel(history_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                section(
                    "Сохранённые оценки",
                    "История хранит критерии, баллы, рейтинг и сработавшие правила на дату расчёта.",
                )
                history_select = (
                    ui.select({}, label="Выберите оценку")
                    .props("outlined")
                    .classes("w-full")
                )
                ui_button(
                    "Обновить историю", icon="refresh", on_click=lambda: load_history()
                ).props("flat no-caps")
                historical = ui.column().classes("w-full gap-4")

                async def load_history():
                    rows = await web_io(recent_assessments)
                    history_select.set_options(
                        {
                            r[
                                "id"
                            ]: f"№{r['id']} · {r['title']} · {r['created_at']:%d.%m.%Y %H:%M}"
                            for r in rows
                        }
                    )

                async def open_history(event):
                    if event.value is None:
                        return
                    try:
                        saved = await web_io(fetch_assessment, event.value)
                        if not saved:
                            raise ValueError("Оценка отсутствует.")
                        historical.clear()
                        with historical:
                            show_results(saved["input_data"], saved["result"])
                    except ERRORS as error:
                        notify_error(error)

                history_select.on_value_change(open_history)
                try:
                    await load_history()
                except psycopg.Error as error:
                    notify_error(error)

        with ui.tab_panel(rules_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                section(
                    "Как формируется рекомендация",
                    "Итог — сумма произведений нормированных весов на средние баллы экспертов.",
                )
                ui.label(
                    "Завершённые заказы показываются в результате и исключаются из очереди. При равенстве баллов лидеров может быть несколько."
                ).classes("reload-muted")
                for code, rule in RULES:
                    with ui.row().classes(
                        "items-start gap-3 w-full py-2 border-b border-[#353e31]"
                    ):
                        ui.badge(code, color="light-green-3").props("text-color=black")
                        ui.label(rule).classes("grow text-sm")
