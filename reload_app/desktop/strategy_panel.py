"""Explainable strategy workbench; preserves the seven educational experiments."""

from pathlib import Path
import json
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QComboBox,
    QTabWidget,
    QPlainTextEdit,
    QTableWidgetItem,
    QFileDialog,
    QScrollArea,
    QFrame,
    QGridLayout,
)
from .numeric_fields import QSpinBox
from reload_app.services import strategy as game
from reload_app.services.projects import money
from reload_app.services.catalog import MAX_BUDGET
from reload_app.database.experiments import save_run, recent_runs, fetch_run
from .common import label, button, grid, card
from .tokens import COLORS


def tab(tabs, name):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("transparent")
    layout = QVBoxLayout(content)
    layout.setContentsMargins(0, 20, 0, 0)
    layout.setSpacing(20)
    layout.setAlignment(Qt.AlignTop)
    area.setWidget(content)
    tabs.addTab(area, name)
    return layout


def form():
    f = QFormLayout()
    f.setRowWrapPolicy(QFormLayout.WrapAllRows)
    f.setVerticalSpacing(12)
    return f


def add_field(f, title, widget):
    widget.setAccessibleName(title)
    f.addRow(title, widget)
    f.labelForField(widget).setObjectName("caption")


class StrategyPanel(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.projects = {}
        self.results = None
        self.last_analysis = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        model = tab(self.tabs, "Стратегия заказа")
        model.addWidget(
            label("Выберите решение и проверьте его устойчивость", "section")
        )
        model.addWidget(
            label(
                "Учебная модель переговоров. Размеры эффектов условны; они не являются прогнозом прибыли студии.",
                "muted",
            )
        )
        columns = QGridLayout()
        columns.setSpacing(20)
        model.addLayout(columns)
        controls, v = card("Параметры решения")
        f = form()
        v.addLayout(f)
        self.project = QComboBox()
        self.project.setMinimumWidth(220)
        self.budget = QSpinBox()
        self.budget.setRange(1, MAX_BUDGET)
        self.budget.setSingleStep(1000)
        self.budget.setGroupSeparatorShown(True)
        self.budget.setSuffix(" ₸")
        self.bonus = QSpinBox()
        self.bonus.setRange(0, game.MAX_BONUS)
        self.bonus.setSingleStep(1000)
        self.bonus.setGroupSeparatorShown(True)
        self.bonus.setSuffix(" ₸")
        self.criterion = QComboBox()
        self.criterion.addItem("Осторожный выбор · максимин", "maximin")
        self.criterion.addItem("Минимальное сожаление", "regret")
        self.criterion.addItem("Ожидаемый результат", "expected")
        self.probability = QSpinBox()
        self.probability.setRange(0, 100)
        self.probability.setValue(50)
        self.probability.setSuffix("%")
        for title, w in [
            ("Заказ", self.project),
            ("Бюджет модели", self.budget),
            ("Бонус студии", self.bonus),
            ("Критерий", self.criterion),
            ("Вероятность согласования объёма", self.probability),
        ]:
            add_field(f, title, w)
        v.addWidget(
            label(
                "Вероятность задаёте вы как допущение. Приложение не оценивает её по истории клиентов.",
                "muted",
            )
        )
        self.calculate_button = button("Сравнить варианты", self.calculate)
        v.addWidget(self.calculate_button)
        self.save_button = button("Сохранить разбор", self.save_analysis, True)
        v.addWidget(self.save_button)
        result, vr = card("Результат сравнения")
        self.matrix = grid(["Студия / клиент", *game.PROJECT_STRATEGIES[1]])
        self.matrix.setFixedHeight(158)
        vr.addWidget(self.matrix)
        self.decision_table = grid(
            ["Вариант", "Худший эффект", "Макс. сожаление", "Ожидаемый эффект"]
        )
        self.decision_table.setFixedHeight(158)
        vr.addWidget(self.decision_table)
        self.summary = label(
            "Выберите заказ, задайте условия и сравните варианты.", "secondaryText"
        )
        vr.addWidget(self.summary)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(200)
        vr.addWidget(self.detail)
        columns.addWidget(controls, 0, 0, Qt.AlignTop)
        columns.addWidget(result, 0, 1)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 2)
        self.project.currentIndexChanged.connect(self.sync_budget)
        repeated = tab(self.tabs, "Сотрудничество · дилемма")
        repeated.addWidget(label("Как поведение влияет на результат", "section"))
        repeated.addWidget(
            label(
                "Сравните сотрудничество, отказ и взаимность на одинаковых правилах. Это модель взаимодействия, а не характеристика реального клиента.",
                "muted",
            )
        )
        params, vp = card("Правила повторяющейся игры")
        repeated.addWidget(params)
        inputs = QGridLayout()
        inputs.setSpacing(16)
        vp.addLayout(inputs)
        self.payoffs = {}
        for i, (key, value) in enumerate(game.DEFAULT_PD.items()):
            box = QVBoxLayout()
            box.setSpacing(6)
            box.addWidget(
                label(
                    {
                        "T": "Искушение T",
                        "R": "Сотрудничество R",
                        "P": "Наказание P",
                        "S": "Уступка S",
                    }[key],
                    "caption",
                )
            )
            w = QSpinBox()
            w.setRange(-1000, 1000)
            w.setValue(value)
            self.payoffs[key] = w
            box.addWidget(w)
            inputs.addLayout(box, 0, i)
        self.rounds = QSpinBox()
        self.rounds.setRange(10, 1000)
        self.rounds.setValue(10)
        self.a = QComboBox()
        self.b = QComboBox()
        for combo in (self.a, self.b):
            combo.addItems(game.BEHAVIORS)
        self.b.setCurrentIndex(2)
        for j, (title, w) in enumerate(
            [
                ("Раундов", self.rounds),
                ("Поведение студии", self.a),
                ("Поведение клиента", self.b),
            ]
        ):
            box = QVBoxLayout()
            box.setSpacing(6)
            box.addWidget(label(title, "caption"))
            box.addWidget(w)
            inputs.addLayout(box, 1, j, 1, 2 if j == 2 else 1)
        vp.addWidget(
            label(
                "Условие модели: T > R > P > S. Все значения — условные баллы.", "muted"
            )
        )
        row = QHBoxLayout()
        self.repeat_button = button("Выполнить игру", self.repeat)
        row.addWidget(self.repeat_button)
        for title, a, b in [
            ("Сотрудничество", 0, 0),
            ("Взаимность", 2, 2),
            ("Проверка конфликта", 1, 2),
        ]:
            row.addWidget(
                button(title, lambda checked=False, x=a, y=b: self.preset(x, y), True)
            )
        vp.addLayout(row)
        self.dilemma_summary = label("", "secondaryText")
        repeated.addWidget(self.dilemma_summary)
        self.round_table = grid(
            ["Раунд", "Действие студии", "Действие клиента", "Выигрыш студии / клиента"]
        )
        self.round_table.setMinimumHeight(260)
        repeated.addWidget(self.round_table)
        self.tournament = grid(
            [
                "Поведение студии",
                "Поведение клиента",
                "Среднее студии",
                "Среднее клиента",
                "Оба сотрудничают",
            ]
        )
        self.tournament.setMinimumHeight(280)
        repeated.addWidget(label("Сравнение всех девяти сочетаний", "section"))
        repeated.addWidget(self.tournament)
        experiments = tab(self.tabs, "Эксперименты и история")
        experiments.addWidget(label("Семь учебных экспериментов", "section"))
        experiments.addWidget(
            label(
                "Бюджет, бонус, матрицы и повторяющиеся игры. Каждый снимок сохраняется вместе с исходными параметрами.",
                "muted",
            )
        )
        row = QHBoxLayout()
        self.run_button = button("Выполнить 7 экспериментов", self.run_experiments)
        self.export_button = button("Сохранить JSON", self.export, True)
        row.addWidget(self.run_button)
        row.addWidget(self.export_button)
        experiments.addLayout(row)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMinimumHeight(330)
        experiments.addWidget(self.output, 1)
        row = QHBoxLayout()
        self.history = QComboBox()
        row.addWidget(self.history, 1)
        self.history_reload = button("Обновить историю", self.load_history, True)
        self.history_open = button("Открыть", self.open_history, True)
        row.addWidget(self.history_reload)
        row.addWidget(self.history_open)
        experiments.addLayout(row)
        self.message = label("", "dangerText")
        root.addWidget(self.message)
        self.buttons = (
            self.calculate_button,
            self.save_button,
            self.repeat_button,
            self.run_button,
            self.export_button,
            self.history_reload,
            self.history_open,
        )

    def set_projects(self, rows):
        previous = self.project.currentData()
        self.projects = {r["id"]: r for r in rows}
        self.project.blockSignals(True)
        self.project.clear()
        for r in rows:
            self.project.addItem(f"{r['name']} · {r['client']}", r["id"])
        self.project.setCurrentIndex(max(0, self.project.findData(previous)))
        self.project.blockSignals(False)
        self.sync_budget()

    def sync_budget(self):
        if p := self.projects.get(self.project.currentData()):
            self.budget.setValue(max(1, p["budget"]))

    def data(self):
        return {"budget": self.budget.value(), "bonus": self.bonus.value()}

    def pd_data(self):
        return {key: w.value() for key, w in self.payoffs.items()}

    def calculate(self):
        try:
            result = game.project_recommendation(
                self.data(),
                self.probability.value() / 100,
                self.criterion.currentData(),
            )
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.message.setText("")
        self.last_analysis = result
        self.last_project_id = self.project.currentData()
        self.matrix.setRowCount(2)
        self.decision_table.setRowCount(2)
        for i in range(2):
            self.matrix.setItem(i, 0, QTableWidgetItem(game.PROJECT_STRATEGIES[0][i]))
            for j in range(2):
                a, b = result["matrix"][i][j]
                item = QTableWidgetItem(
                    money(a)
                    + " / "
                    + money(b)
                    + (" · Нэш" if (i, j) in result["pure_nash"] else "")
                )
                if (i, j) in result["pure_nash"]:
                    item.setBackground(QColor(COLORS["surface_3"]))
                self.matrix.setItem(i, j + 1, item)
            values = [
                game.PROJECT_STRATEGIES[0][i],
                money(result["worst_cases"][i]),
                money(result["max_regrets"][i]),
                money(round(result["expected"][i])),
            ]
            for j, value in enumerate(values):
                self.decision_table.setItem(i, j, QTableWidgetItem(str(value)))
        names = " / ".join(game.PROJECT_STRATEGIES[0][i] for i in result["recommended"])
        self.summary.setText(
            "Рекомендуется: "
            + names
            + ". "
            + f"Выбор совпал в {result['stable_scenarios']} из 5 сценариев чувствительности."
        )
        criterion = {
            "maximin": "Наибольший из худших эффектов.",
            "regret": "Наименьшая максимальная потеря относительно лучшего ответа.",
            "expected": "Наибольший средний эффект при заданной вероятности клиента.",
        }[result["criterion"]]
        lines = [
            "Почему выбран вариант: " + criterion,
            "Вероятность согласования: "
            + str(round(result["scenario_probability"] * 100))
            + "% — ваше допущение.",
            "",
        ]
        lines.append(
            "Чистые равновесия Нэша: "
            + (
                "; ".join(
                    game.PROJECT_STRATEGIES[0][i]
                    + " + "
                    + game.PROJECT_STRATEGIES[1][j]
                    for i, j in result["pure_nash"]
                )
                or "отсутствуют"
            )
        )
        if m := result["mixed_nash"]:
            lines.append(
                f"Полносмешанное равновесие: базовый пакет {m['studio_first']:.1%}, согласование объёма {m['client_first']:.1%}."
            )
        else:
            lines.append(
                "Изолированное полносмешанное равновесие не выделено; в вырожденных случаях возможны множества равновесий."
            )
        if result["switch_probability"] is not None:
            lines.append(
                f"Порог смены ожидаемого выбора: {result['switch_probability']:.1%}."
            )
        lines += ["", "Проверка чувствительности:"] + [
            s["name"]
            + ": "
            + " / ".join(game.PROJECT_STRATEGIES[0][i] for i in s["recommended"])
            for s in result["sensitivity"]
        ]
        lines += [
            "",
            "Практический шаг: закрепите объём работ, условия правок и промежуточные проверки в брифе.",
            result["limitation"],
        ]
        self.detail.setPlainText("\n".join(lines))

    def save_analysis(self):
        if not self.last_analysis:
            self.message.setText("Сначала сравните варианты.")
            return
        project = self.projects.get(self.project.currentData())
        if not project:
            self.message.setText("Добавьте и выберите заказ.")
            return
        result = self.last_analysis
        if (
            self.project.currentData() != getattr(self, "last_project_id", None)
            or self.data() != result["parameters"]
            or self.criterion.currentData() != result["criterion"]
            or self.probability.value() / 100 != result["scenario_probability"]
        ):
            self.message.setText(
                "Параметры изменены. Сравните варианты заново перед сохранением."
            )
            return
        payload = [
            {
                "number": 1,
                "name": "Расширенный выбор стратегии",
                "parameters": result["parameters"],
                "analysis": result,
                "matrix": result["matrix"],
                "equilibria": result["pure_nash"],
            }
        ]
        self.owner.jobs.run(
            lambda: save_run(project, payload),
            lambda key: self.message.setText(f"Разбор №{key} сохранён."),
            self.message.setText,
        )

    def preset(self, a, b):
        self.a.setCurrentIndex(a)
        self.b.setCurrentIndex(b)
        self.repeat()

    def repeat(self):
        try:
            data = self.pd_data()
            result = game.run_repeated_game(
                self.rounds.value(), self.a.currentIndex(), self.b.currentIndex(), data
            )
            summary = game.compare_strategies([result])[0]
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.message.setText("")
        self.dilemma_summary.setText(
            f"Всего: {summary['totals'][0]} / {summary['totals'][1]} баллов · оба сотрудничают {summary['mutual']} из {summary['rounds']} раундов · в среднем {summary['averages'][0]:.2f} / {summary['averages'][1]:.2f}"
        )
        self.round_table.setRowCount(len(result["history"]))
        for i, r in enumerate(result["history"]):
            for j, value in enumerate(
                [
                    r["round"],
                    game.ACTIONS[r["actions"][0]],
                    game.ACTIONS[r["actions"][1]],
                    f"{r['payoffs'][0]} / {r['payoffs'][1]}",
                ]
            ):
                self.round_table.setItem(i, j, QTableWidgetItem(str(value)))
        rows = game.compare_strategies(
            [
                game.run_repeated_game(self.rounds.value(), a, b, data)
                for a in range(3)
                for b in range(3)
            ]
        )
        self.tournament.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, value in enumerate(
                [
                    game.BEHAVIORS[r["strategies"][0]],
                    game.BEHAVIORS[r["strategies"][1]],
                    f"{r['averages'][0]:.2f}",
                    f"{r['averages'][1]:.2f}",
                    str(r["mutual"]),
                ]
            ):
                self.tournament.setItem(i, j, QTableWidgetItem(value))

    def run_experiments(self):
        project = self.projects.get(self.project.currentData())
        if not project:
            self.message.setText("Добавьте заказ и выберите его в первой вкладке.")
            return
        try:
            results = game.run_experiments(self.data(), self.pd_data())
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.owner.jobs.run(
            lambda: save_run(project, results),
            lambda key: self.display(
                results, f"Серия №{key} · {project['name']} сохранена в PostgreSQL"
            ),
            self.message.setText,
        )

    def display(self, results, title):
        self.results = results
        lines = [title, ""]
        for r in results:
            lines += [
                str(r["number"]) + ". " + r["name"],
                "Параметры: " + json.dumps(r["parameters"], ensure_ascii=False),
            ]
            if "matrix" in r:
                lines += [
                    " | ".join(f"{c[0]} / {c[1]}" for c in row) for row in r["matrix"]
                ]
                lines.append("Равновесия Нэша: " + str(r["equilibria"]))
            if "analysis" in r:
                lines.append(
                    "Рекомендуемые варианты: " + str(r["analysis"]["recommended"])
                )
            if "summary" in r:
                for s in r["summary"]:
                    lines.append(
                        " / ".join(game.BEHAVIORS[i] for i in s["strategies"])
                        + f": сумма {s['totals']}; оба сотрудничают {s['mutual']}"
                    )
            if "comparison" in r:
                lines.append(
                    "Максимин: "
                    + " / ".join(
                        game.PROJECT_STRATEGIES[0][i] for i in r["comparison"]["safest"]
                    )
                )
            lines.append("")
        self.output.setPlainText("\n".join(lines))

    def load_history(self):
        def done(rows):
            self.history.clear()
            for r in rows:
                self.history.addItem(
                    f"№{r['id']} · {r['project_name']} · {r['created_at']:%d.%m.%Y %H:%M}",
                    r["id"],
                )

        self.owner.jobs.run(recent_runs, done, self.message.setText)

    def open_history(self):
        key = self.history.currentData()
        if key is None:
            return

        def done(row):
            if row:
                self.display(
                    row["results"],
                    f"Серия №{row['id']} · {row['project_name']} · история PostgreSQL",
                )

        self.owner.jobs.run(lambda: fetch_run(key), done, self.message.setText)

    def export(self):
        payload = self.results or self.last_analysis
        if payload is None:
            self.message.setText("Сначала выполните расчёт.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить стратегию", "RELOAD_strategy.json", "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except OSError:
                self.message.setText("Файл не сохранён. Проверьте папку и повторите.")
