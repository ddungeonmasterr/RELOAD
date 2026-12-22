from .theme import ui_button, expansion
from reload_app.web.context import web_io
import psycopg
from nicegui import ui

from reload_app.database.experiments import fetch_run, recent_runs, save_run
from reload_app.database.projects import fetch_all
from reload_app.services import strategy as game
from reload_app.services.projects import integer, money
from .theme import column, notify_error, section, shell, table


def pair(values):
    return " / ".join(str(value) for value in values)


def format_outcomes(outcomes, names):
    return " · ".join(f"{names[0][a]} + {names[1][b]}" for a, b in outcomes) or "нет"


def matrix_result(matrix, names, units, selected=None):
    best_a, best_b = game.find_best_responses(matrix)
    rows = []
    for a in range(2):
        row = {"id": a, "strategy": names[0][a]}
        for b in range(2):
            marks = ", ".join(
                name
                for name, responses in [("A", best_a), ("B", best_b)]
                if (a, b) in responses
            )
            row[f"choice{b}"] = pair(matrix[a][b]) + (f" [{marks}]" if marks else "")
        rows.append(row)
    table(
        [
            column("strategy", "Стратегия A"),
            column("choice0", names[1][0]),
            column("choice1", names[1][1]),
        ],
        rows,
        page_size=0,
    ).props("hide-bottom")
    if selected:
        ui.label(f"Выбранный исход · {pair(selected)} {units}").classes("font-semibold")
    ui.label(
        "Равновесия Нэша · " + format_outcomes(game.find_nash_equilibria(matrix), names)
    ).classes("text-lime-200")
    ui.label(
        f"Выигрыши A / B в {units}. Метки [A] и [B] указывают лучшие ответы."
    ).classes("reload-muted text-sm")


def summary_result(summary):
    rows = [
        {
            "id": i,
            "pair": " / ".join(
                game.BEHAVIORS[strategy] for strategy in row["strategies"]
            ),
            "total": pair(row["totals"]),
            "mean": pair(f"{v:.2f}" for v in row["averages"]),
            "cooperation": pair(row["cooperation"]),
            "mutual": row["mutual"],
        }
        for i, row in enumerate(summary)
    ]
    table(
        [
            column("pair", "Стратегии A / B"),
            column("total", "Сумма A / B"),
            column("mean", "Среднее A / B"),
            column("cooperation", "Сотрудничества A / B"),
            column("mutual", "Оба сотрудничают"),
        ],
        rows,
        page_size=9,
    )


def experiment_results(results):
    with expansion("Результаты семи экспериментов", icon="science", value=True).classes(
        "w-full"
    ):
        for result in results:
            with expansion(
                f"{result['number']}. {result['name']}", value=result["number"] == 1
            ).classes("w-full"):
                data = result["parameters"]
                if "budget" in data:
                    ui.label(
                        f"Бюджет {money(data['budget'])} · бонус {money(data['bonus'])}"
                    ).classes("reload-muted")
                else:
                    ui.label(
                        " · ".join(f"{key} = {data[key]}" for key in game.DEFAULT_PD)
                    ).classes("reload-muted")
                if "summary" in result:
                    summary_result(result["summary"])
                else:
                    names = (
                        (game.ACTIONS, game.ACTIONS)
                        if result["number"] == 4
                        else game.PROJECT_STRATEGIES
                    )
                    matrix_result(
                        result["matrix"],
                        names,
                        "очках" if result["number"] == 4 else "тенге",
                    )
                if "comparison" in result:
                    comparison = result["comparison"]
                    options = " / ".join(
                        game.PROJECT_STRATEGIES[0][i] for i in comparison["safest"]
                    )
                    ui.label(f"Максимин для студии · {options}").classes(
                        "font-semibold"
                    )
                    ui.label(
                        f"Максимальная общая выгода · {money(comparison['joint_max'])} · "
                        + format_outcomes(comparison["joint"], names)
                    ).classes("reload-muted")


@ui.page("/strategy")
async def strategy_page():
    shell(
        "/strategy",
        "Стратегические решения",
        "Игра по заказу, дилемма заключённого и эксперименты СРСП №11.",
    )
    try:
        projects = {p["id"]: p for p in await web_io(fetch_all)}
    except psycopg.Error as error:
        notify_error(error)
        return
    project_options = {
        key: f"{record['name']} · {record['client']}"
        for key, record in projects.items()
    }
    initial_id = next(iter(projects), None)
    with ui.tabs().classes("w-full justify-start") as tabs:
        project_tab = ui.tab("Игра по заказу", icon="work_outline")
        dilemma_tab = ui.tab("Дилемма", icon="compare_arrows")
        experiments_tab = ui.tab("Эксперименты", icon="science")
    with (
        ui.tab_panels(tabs, value=project_tab)
        .props("keep-alive")
        .classes("w-full bg-transparent")
    ):
        with ui.tab_panel(project_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full gap-4 p-5"):
                section(
                    "Модель переговоров",
                    "Студия выбирает пакет, клиент согласовывает объём или просит правки.",
                )
                selected = (
                    ui.select(project_options, value=initial_id, label="Заказ")
                    .props("outlined")
                    .classes("w-full")
                )
                with ui.grid(columns=2).classes("w-full max-sm:grid-cols-1 gap-3"):
                    budget = ui.input(
                        "Бюджет модели, ₸",
                        value=str(projects[initial_id]["budget"]) if initial_id else "",
                    )
                    bonus = ui.input("Бонус студии, ₸", value="0")
                    a = ui.select(
                        dict(enumerate(game.PROJECT_STRATEGIES[0])),
                        value=0,
                        label="Ход студии A",
                    )
                    b = ui.select(
                        dict(enumerate(game.PROJECT_STRATEGIES[1])),
                        value=0,
                        label="Ход клиента B",
                    )
                    for field in (budget, bonus, a, b):
                        field.props("outlined")
                selected.on_value_change(
                    lambda event: budget.set_value(str(projects[event.value]["budget"]))
                )
                project_output = ui.column().classes("w-full gap-2")

                def data():
                    if selected.value not in projects:
                        raise ValueError("Создайте и выберите заказ.")
                    return {
                        "budget": integer(budget.value, "Бюджет модели"),
                        "bonus": integer(bonus.value, "Бонус"),
                    }

                def calculate():
                    try:
                        model = data()
                        matrix = game.build_payoff_matrix(model)
                    except ValueError as error:
                        notify_error(error)
                        return
                    project_output.clear()
                    with project_output:
                        matrix_result(
                            matrix,
                            game.PROJECT_STRATEGIES,
                            "тенге",
                            matrix[a.value][b.value],
                        )

                ui_button(
                    "Рассчитать матрицу", on_click=calculate, icon="calculate"
                ).props("unelevated no-caps text-color=black")
                if not projects:
                    ui.link("Добавить первый заказ", "/projects?new=1").classes(
                        "text-lime-200"
                    )

        with ui.tab_panel(dilemma_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                section(
                    "Дилемма заключённого",
                    "Настройте выигрыши и сравните поведение игроков.",
                )
                with ui.grid(columns=4).classes("w-full max-sm:grid-cols-2 gap-3"):
                    parameters = {
                        key: ui.input(key, value=str(value)).props("outlined")
                        for key, value in game.DEFAULT_PD.items()
                    }
                ui.label(
                    "T — односторонний отказ, R — сотрудничество, P — взаимный отказ, S — одностороннее сотрудничество."
                ).classes("reload-muted text-sm")
                with ui.grid(columns=2).classes("w-full max-sm:grid-cols-1 gap-3"):
                    move_a = ui.select(
                        dict(enumerate(game.ACTIONS)), value=0, label="Ход A"
                    ).props("outlined")
                    move_b = ui.select(
                        dict(enumerate(game.ACTIONS)), value=0, label="Ход B"
                    ).props("outlined")

                def pd_data():
                    return {
                        key: integer(field.value, key)
                        for key, field in parameters.items()
                    }

                def one_round():
                    try:
                        matrix = game.dilemma_matrix(pd_data())
                    except ValueError as error:
                        notify_error(error)
                        return
                    round_output.clear()
                    with round_output:
                        matrix_result(
                            matrix,
                            (game.ACTIONS, game.ACTIONS),
                            "очках",
                            matrix[move_a.value][move_b.value],
                        )

                ui_button("Один раунд", icon="calculate", on_click=one_round).props(
                    "outline no-caps"
                )
                round_output = ui.column().classes("w-full gap-2")
                ui.separator()
                with ui.grid(columns=3).classes("w-full max-sm:grid-cols-1 gap-3"):
                    rounds = ui.input("Число раундов", value="10").props("outlined")
                    player_a = ui.select(
                        dict(enumerate(game.BEHAVIORS)), value=0, label="Поведение A"
                    ).props("outlined")
                    player_b = ui.select(
                        dict(enumerate(game.BEHAVIORS)), value=2, label="Поведение B"
                    ).props("outlined")

                def repeat():
                    try:
                        result = game.run_repeated_game(
                            integer(rounds.value, "Раунды"),
                            player_a.value,
                            player_b.value,
                            pd_data(),
                        )
                    except ValueError as error:
                        notify_error(error)
                        return
                    repeat_output.clear()
                    with repeat_output:
                        summary_result(game.compare_strategies([result]))
                        rows = [
                            {
                                "id": row["round"],
                                "a": game.ACTIONS[row["actions"][0]],
                                "b": game.ACTIONS[row["actions"][1]],
                                "score": pair(row["payoffs"]),
                            }
                            for row in result["history"]
                        ]
                        table(
                            [
                                column("id", "Раунд"),
                                column("a", "Ход A"),
                                column("b", "Ход B"),
                                column("score", "Очки A / B"),
                            ],
                            rows,
                        )

                ui_button("Запустить серию", icon="play_arrow", on_click=repeat).props(
                    "unelevated no-caps text-color=black"
                )
                repeat_output = ui.column().classes("w-full gap-3")

        with ui.tab_panel(experiments_tab).classes("p-0"):
            with ui.card().props("flat bordered").classes("w-full p-5 gap-4"):
                section(
                    "Семь экспериментов",
                    "Параметры берутся из первых двух вкладок. Результаты сохраняются в PostgreSQL.",
                )
                history = (
                    ui.select({}, label="Сохранённые расчёты")
                    .props("outlined clearable")
                    .classes("w-full")
                )

                async def refresh_history():
                    records = await web_io(recent_runs)
                    history.set_options(
                        {
                            row[
                                "id"
                            ]: f"№{row['id']} · {row['project_name']} · {row['created_at']:%d.%m.%Y %H:%M}"
                            for row in records
                        }
                    )

                async def open_run(event):
                    if not event.value:
                        return
                    try:
                        saved = await web_io(fetch_run, event.value)
                        if saved is None:
                            raise ValueError("Расчёт отсутствует.")
                    except (ValueError, psycopg.Error) as error:
                        notify_error(error)
                        return
                    output.clear()
                    with output:
                        experiment_results(saved["results"])

                async def perform():
                    button.disable()
                    try:
                        result = game.run_experiments(data(), pd_data())
                        run_id = await web_io(
                            save_run, projects[selected.value], result
                        )
                        await refresh_history()
                        history.set_value(run_id)
                        ui.notify(f"Расчёт №{run_id} сохранён", type="positive")
                    except (ValueError, psycopg.Error) as error:
                        notify_error(error)
                    finally:
                        button.enable()

                button = ui_button(
                    "Выполнить и сохранить", icon="science", on_click=perform
                ).props("unelevated no-caps text-color=black")
                output = ui.column().classes("w-full")
                history.on_value_change(open_run)
                try:
                    await refresh_history()
                except psycopg.Error as error:
                    notify_error(error)
