"""Native PySide6 interface sharing RELOAD scoring and PostgreSQL persistence."""

from copy import deepcopy
from datetime import date
import sys
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QTabWidget,
    QTableWidgetItem,
    QComboBox,
    QLineEdit,
    QHeaderView,
    QMessageBox,
    QAbstractItemView,
    QFileDialog,
    QProgressBar,
    QScrollArea,
)
from .numeric_fields import QDoubleSpinBox

from reload_app.database.projects import fetch_all
from reload_app.database.expert import (
    save_assessment,
    recent_assessments,
    fetch_assessment,
)
from reload_app.services.expert import (
    CRITERIA,
    RULES,
    calculate,
    demo_assessment,
    sensitivity,
)
from reload_app.services.expert_export import csv_report
from .ai_panel import AIPanel
from .common import STYLE, polish_table
from .components import RoundedTable
from .tokens import install_font
from .components import icon


class ExpertWindow(QMainWindow):
    def __init__(self, session_token=None):
        super().__init__()
        self.setWindowTitle("RELOAD · Экспертная оценка")
        self.resize(1260, 860)
        self.projects = {}
        self.snapshot = None
        self.result = None
        from .common import Jobs

        self.jobs = Jobs(self, session_token=session_token)
        self.threads = self.jobs.threads
        self.jobs.error.connect(
            lambda message: QMessageBox.warning(self, "RELOAD", message)
        )
        self.jobs.busy.connect(self.task_busy)
        install_font()
        self.setStyleSheet(STYLE)
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        self.header = QLabel("Экспертная оценка заказов")
        self.header.setObjectName("title")
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(24)
        root.addWidget(self.header)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.form = QWidget()
        layout = QVBoxLayout(self.form)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        self.form_scroll = QScrollArea()
        self.form_scroll.setWidgetResizable(True)
        self.form_scroll.setWidget(self.form)
        self.tabs.addTab(self.form_scroll, "Оценка")
        self.title = QLineEdit("Очередность заказов дизайн-студии")
        self.basis = QLineEdit()
        self.basis.setPlaceholderText(
            "Источник оценок, например опрос участников команды"
        )
        title_label = QLabel("Название оценки")
        title_label.setObjectName("caption")
        layout.addWidget(title_label)
        layout.addWidget(self.title)
        basis_label = QLabel("Источник оценок")
        basis_label.setObjectName("caption")
        layout.addWidget(basis_label)
        layout.addWidget(self.basis)
        self.experts = [QLineEdit(f"Эксперт {i + 1}") for i in range(3)]
        row = QHBoxLayout()
        for expert in self.experts:
            row.addWidget(expert)
        layout.addLayout(row)
        self.criteria = RoundedTable(4, 2)
        self.criteria.setHorizontalHeaderLabels(["Критерий", "Вес"])
        self.criteria.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.criteria.setFixedHeight(252)
        polish_table(self.criteria, True)
        self.weights = []
        for i, c in enumerate(CRITERIA):
            item = QTableWidgetItem(c["name"])
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.criteria.setItem(i, 0, item)
            weight = QDoubleSpinBox()
            weight.setRange(0, 100)
            weight.setValue(c["weight"])
            self.weights.append(weight)
            self.criteria.setCellWidget(i, 1, weight)
        layout.addWidget(self.criteria)
        self.selects = [QComboBox() for _ in range(3)]
        choices = QHBoxLayout()
        for combo in self.selects:
            choices.addWidget(combo)
        layout.addLayout(choices)
        self.scores = RoundedTable(9, 4)
        self.scores.setHorizontalHeaderLabels([c["name"] for c in CRITERIA])
        self.scores.setVerticalHeaderLabels(
            [f"Заказ {a + 1} / эксперт {e + 1}" for a in range(3) for e in range(3)]
        )
        self.scores.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.score_inputs = []
        for a in range(3):
            values = []
            for e in range(3):
                fields = []
                for c in range(4):
                    spin = QDoubleSpinBox()
                    spin.setRange(0, 10)
                    spin.setSpecialValueText("—")
                    spin.setDecimals(1)
                    spin.setSingleStep(1)
                    fields.append(spin)
                    self.scores.setCellWidget(a * 3 + e, c, spin)
                values.append(fields)
            self.score_inputs.append(values)
        polish_table(self.scores, True)
        self.scores.verticalHeader().setVisible(True)
        self.scores.verticalHeader().setDefaultSectionSize(44)
        self.scores.setFixedHeight(454)
        layout.addWidget(self.scores, 1)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.load_button = QPushButton("Обновить заказы")
        self.demo_button = QPushButton("Учебный пример")
        self.calculate_button = QPushButton("Рассчитать и сохранить")
        self.calculate_button.setObjectName("primary")
        self.calculate_button.setIcon(icon("check", "on_accent"))
        for button in (self.load_button, self.demo_button, self.calculate_button):
            actions.addWidget(button)
        self.load_button.clicked.connect(self.load_projects)
        self.demo_button.clicked.connect(self.fill_demo)
        self.calculate_button.clicked.connect(self.submit)
        self.result_widget = QWidget()
        result_layout = QVBoxLayout(self.result_widget)
        result_layout.setContentsMargins(24, 24, 24, 24)
        result_layout.setSpacing(16)
        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setWidget(self.result_widget)
        self.tabs.addTab(self.result_scroll, "Результаты и рекомендации")
        self.leader = QLabel("Выполните расчёт на вкладке «Оценка».")
        self.leader.setWordWrap(True)
        result_layout.addWidget(self.leader)
        self.rating = RoundedTable()
        self.rating.setMaximumHeight(256)
        polish_table(self.rating)
        self.rating.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rating.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        result_layout.addWidget(self.rating)
        self.bars = QVBoxLayout()
        result_layout.addLayout(self.bars)
        self.breakdown = RoundedTable()
        polish_table(self.breakdown)
        self.breakdown.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.breakdown.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        result_layout.addWidget(self.breakdown, 1)
        self.explanation = QLabel()
        self.explanation.setWordWrap(True)
        self.explanation.setTextInteractionFlags(Qt.TextSelectableByMouse)
        result_layout.addWidget(self.explanation)
        export = QPushButton("Экспорт рейтинга CSV")
        export.clicked.connect(self.export)
        result_layout.addWidget(export)
        self.history_widget = QWidget()
        history_layout = QVBoxLayout(self.history_widget)
        history_layout.setContentsMargins(24, 24, 24, 24)
        history_layout.setSpacing(16)
        history_title = QLabel("Сохранённые оценки")
        history_title.setObjectName("section")
        history_layout.addWidget(history_title)
        history_note = QLabel(
            "Выберите расчёт и откройте его исходные данные и результат."
        )
        history_note.setObjectName("muted")
        history_layout.addWidget(history_note)
        self.tabs.addTab(self.history_widget, "История")
        self.history = QComboBox()
        history_layout.addWidget(self.history)
        self.history_reload = QPushButton("Обновить историю")
        self.history_open = QPushButton("Открыть оценку")
        history_layout.addWidget(self.history_reload)
        history_layout.addWidget(self.history_open)
        history_layout.addStretch()
        self.history_reload.clicked.connect(self.load_history)
        self.history_open.clicked.connect(self.open_history)
        rules = QWidget()
        rules_layout = QVBoxLayout(rules)
        self.tabs.addTab(rules, "Правила")
        rules_layout.setContentsMargins(24, 24, 24, 24)
        rules_layout.setSpacing(16)
        for code, text in RULES:
            label = QLabel(f"{code} · {text}")
            label.setWordWrap(True)
            rules_layout.addWidget(label)
        rules_layout.addStretch()
        self.ai_panel = AIPanel(self)
        self.tabs.addTab(self.ai_panel, "ИИ-аналитик")
        self.statusBar().showMessage("Подключение к PostgreSQL…")
        self.load_projects()

    def task(self, operation, callback):
        return self.jobs.run(operation, callback)

    def task_busy(self, busy):
        for item in (
            self.load_button,
            self.calculate_button,
            self.demo_button,
            self.history_reload,
            self.history_open,
            *self.ai_panel.buttons,
        ):
            item.setEnabled(not busy)

    def closeEvent(self, event):
        if self.threads:
            self.statusBar().showMessage("Дождитесь завершения операции с базой.")
            event.ignore()
        else:
            event.accept()

    def load_projects(self):
        def populate(rows):
            self.projects = {p["id"]: p for p in rows}
            for i, select in enumerate(self.selects):
                previous = select.currentData()
                select.clear()
                for p in rows:
                    select.addItem(f"{p['name']} · {p['client']}", p["id"])
                idx = select.findData(previous)
                select.setCurrentIndex(idx if idx >= 0 else min(i, len(rows) - 1))
            self.statusBar().showMessage(f"PostgreSQL · загружено заказов {len(rows)}")

        self.task(fetch_all, populate)

    def fill_demo(self):
        try:
            data = demo_assessment(list(self.projects.values()))
        except ValueError as error:
            QMessageBox.warning(self, "RELOAD", str(error))
            return
        self.set_input(data)

    def set_input(self, data):
        self.title.setText(data["title"])
        self.basis.setText(data["basis"])
        for field, name in zip(self.experts, data["experts"]):
            field.setText(name)
        for spin, c in zip(self.weights, data["criteria"]):
            spin.setValue(c["weight"])
        for a, alt in enumerate(data["alternatives"][:3]):
            self.selects[a].setCurrentIndex(self.selects[a].findData(alt["project_id"]))
            for e, row in enumerate(alt["scores"]):
                for c, value in enumerate(row):
                    self.score_inputs[a][e][c].setValue(value)

    def read_input(self):
        alternatives = []
        for a, select in enumerate(self.selects):
            p = self.projects.get(select.currentData())
            if p is None:
                raise ValueError("В реестре должны быть минимум три заказа.")
            alternatives.append(
                {
                    "project_id": p["id"],
                    "name": p["name"],
                    "client": p["client"],
                    "status": p["status"],
                    "budget": p["budget"],
                    "deadline": str(p["deadline"]) if p["deadline"] else None,
                    "scores": [
                        [spin.value() for spin in row] for row in self.score_inputs[a]
                    ],
                }
            )
        return {
            "title": self.title.text().strip(),
            "basis": self.basis.text().strip(),
            "experts": [e.text().strip() for e in self.experts],
            "criteria": [
                {**c, "weight": spin.value()} for c, spin in zip(CRITERIA, self.weights)
            ],
            "alternatives": alternatives,
        }

    def submit(self):
        try:
            data = self.read_input()
            result = calculate(data)
        except ValueError as error:
            QMessageBox.warning(self, "Проверка ввода", str(error))
            return
        token = str(uuid4())
        if data == self.snapshot and result == self.result:
            token = self.last_token

        def saved(key):
            self.snapshot, self.result, self.last_token = deepcopy(data), result, token
            self.display(data, result)
            self.statusBar().showMessage(f"Оценка №{key} сохранена в PostgreSQL")

        self.task(lambda: save_assessment(data, result, token), saved)

    def display(self, data, result):
        self.snapshot, self.result = deepcopy(data), result
        winners = " / ".join(
            r["name"] for r in result["ranking"] if r["project_id"] in result["winners"]
        )
        self.leader.setText(
            f"Лидер · {winners or 'Все заказы завершены'}\n{data['basis']}"
        )
        short = {
            "urgency": "Срочность",
            "value": "Ценность",
            "readiness": "Материалы",
            "feasibility": "Срок",
        }
        headers = [
            "Место",
            "Заказ",
            "Итог",
            *[short.get(c["key"], c["name"]) for c in data["criteria"]],
            "Правила",
        ]
        self.rating.setColumnCount(len(headers))
        self.rating.setHorizontalHeaderLabels(headers)
        self.rating.verticalHeader().setVisible(False)
        for i, criterion in enumerate(data["criteria"], start=3):
            self.rating.horizontalHeaderItem(i).setToolTip(criterion["name"])
        self.rating.setRowCount(len(result["ranking"]))
        self.rating.setFixedHeight(56 + 48 * len(result["ranking"]))
        details = []
        for i, r in enumerate(result["ranking"]):
            values = [
                str(r["rank"] or "Завершён"),
                r["name"],
                f"{r['score']:.3f}",
                *[f"{r['averages'][c['key']]:.2f}" for c in data["criteria"]],
                ", ".join(rule["code"] for rule in r["rules"]),
            ]
            for j, text in enumerate(values):
                item = QTableWidgetItem(text)
                if j not in (1, len(values) - 1):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.rating.horizontalHeaderItem(j).setTextAlignment(
                        Qt.AlignRight | Qt.AlignVCenter
                    )
                self.rating.setItem(i, j, item)
            details.extend([f"{r['name']} · {rule['text']}" for rule in r["rules"]])
        while self.bars.count():
            item = self.bars.takeAt(0)
            item.widget().deleteLater()
        for r in result["ranking"]:
            progress = QProgressBar()
            progress.setRange(0, 10000)
            progress.setValue(round(r["score"] * 1000))
            progress.setFormat(f"{r['name']} · {r['score']:.3f} / 10")
            progress.setAccessibleName("Итоговая оценка " + r["name"])
            self.bars.addWidget(progress)
        self.breakdown.setColumnCount(2 + len(result["ranking"]))
        self.breakdown.setHorizontalHeaderLabels(
            ["Критерий", "Вес", *[r["name"] for r in result["ranking"]]]
        )
        self.breakdown.verticalHeader().setVisible(False)
        self.breakdown.setRowCount(len(data["criteria"]))
        self.breakdown.setFixedHeight(56 + 48 * len(data["criteria"]))
        for i, c in enumerate(data["criteria"]):
            values = [
                c["name"],
                f"{100 * result['weights'][c['key']]:.1f}%",
                *[f"{r['contributions'][c['key']]:.3f}" for r in result["ranking"]],
            ]
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                if j:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.breakdown.horizontalHeaderItem(j).setTextAlignment(
                        Qt.AlignRight | Qt.AlignVCenter
                    )
                self.breakdown.setItem(i, j, item)
        self.breakdown.setToolTip("Вклад каждого критерия во взвешенную сумму заказа.")
        scenarios = sensitivity(data, today=date.fromisoformat(result["date"]))
        details.append(
            f"Лидер устойчив в {sum(s['stable'] for s in scenarios)} из {len(scenarios)} сценариев ±20%."
        )
        self.explanation.setText("\n".join(details))
        self.tabs.setCurrentWidget(self.result_scroll)

    def load_history(self):
        def populate(rows):
            self.history.clear()
            for row in rows:
                self.history.addItem(
                    f"№{row['id']} · {row['title']} · {row['created_at']:%d.%m.%Y %H:%M}",
                    row["id"],
                )

        self.task(recent_assessments, populate)

    def open_history(self):
        key = self.history.currentData()
        if key is None:
            return

        def show(row):
            if row:
                self.last_token = str(row["request_id"])
                self.display(row["input_data"], row["result"])

        self.task(lambda: fetch_assessment(key), show)

    def export(self):
        if self.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт", "reload_expert_rating.csv", "CSV (*.csv)"
        )
        if path:
            try:
                with open(path, "wb") as stream:
                    stream.write(csv_report(self.result))
            except OSError as error:
                QMessageBox.warning(self, "Экспорт", str(error))


def open_expert_window():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = ExpertWindow()
    window.show()
    return app.exec()
