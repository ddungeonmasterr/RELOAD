"""Readable native analysis with grounded follow-up questions."""

from copy import deepcopy
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QScrollArea,
    QFrame,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QLineEdit,
    QCheckBox,
    QPlainTextEdit,
)
from .common import button, label
from .password_field import PasswordEdit
from reload_app.database.ai import run_and_save, recent_ai, fetch_ai
from reload_app.services.ai import (
    DEFAULT_MODEL,
    MODEL,
    request_body,
    report_text,
    self_check,
    answer_question,
)
from reload_app.services.expert import calculate


class AIPanel(QScrollArea):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.record = None
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("transparent")
        self.setWidget(content)
        root = QVBoxLayout(content)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)
        root.addWidget(label("Анализ, который можно объяснить", "section"))
        self.source_note = label(
            "Источник — заказы и баллы из раздела «Экспертная оценка». Результат сохраняется в PostgreSQL.",
            "muted",
        )
        root.addWidget(self.source_note)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.provider = QComboBox()
        self.provider.addItem("Локальная модель · без интернета", "local_ml")
        self.provider.addItem("Внешний OpenAI API", "openai_api")
        row.addWidget(self.provider, 1)
        demo = button("Учебный пример", self.load_demo, True)
        row.addWidget(demo)
        select = button("Выбрать заказы", self.select_orders, True)
        row.addWidget(select)
        root.addLayout(row)
        self.api_area = QWidget()
        api = QVBoxLayout(self.api_area)
        api.setContentsMargins(0, 0, 0, 0)
        api.setSpacing(10)
        credentials = QHBoxLayout()
        self.model = QLineEdit(DEFAULT_MODEL)
        self.model.setPlaceholderText("Модель API")
        self.key = PasswordEdit()
        self.key.setMaxLength(512)
        self.key.setPlaceholderText("Личный ключ · либо ключ из настроек владельца")
        credentials.addWidget(self.model, 1)
        credentials.addWidget(self.key, 2)
        api.addLayout(credentials)
        self.consent = QCheckBox(
            "Разрешаю отправить обезличенные баллы, сроки и состояния в OpenAI API"
        )
        api.addWidget(self.consent)
        root.addWidget(self.api_area)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.run_button = button("Анализировать и сохранить", self.run)
        self.preview_button = button("Что получает ИИ", self.preview, True)
        self.check_button = button("Проверить модель", self.check, True)
        for b in (self.run_button, self.preview_button, self.check_button):
            actions.addWidget(b)
        root.addLayout(actions)
        self.message = label("", "dangerText")
        root.addWidget(self.message)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMinimumHeight(320)
        self.output.setAccessibleName("Анализ и переписка с ИИ")
        self.output.setPlainText(
            "Здесь появятся подробные рекомендации.\n\nЛокальная модель обучена на 1600 синтетических наблюдениях. Проверка на 400 отдельных учебных наблюдениях: точность "
            + f"{MODEL['metrics']['accuracy']:.3f}"
            + ".\nКачество прогноза на реальной студии не установлено."
        )
        root.addWidget(self.output, 1)
        ask = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setMaxLength(500)
        self.question.setPlaceholderText(
            "Спросите: что делать сначала или почему такой риск?"
        )
        self.question.setAccessibleName("Вопрос по анализу")
        ask.addWidget(self.question, 1)
        self.ask_button = button("Спросить", self.ask, True)
        ask.addWidget(self.ask_button)
        root.addLayout(ask)
        self.question.returnPressed.connect(self.ask)
        root.addWidget(
            label(
                "Ответы на вопросы используют сохранённый анализ. Это объяснение данных, а не независимый прогноз.",
                "muted",
            )
        )
        history_row = QHBoxLayout()
        self.history = QComboBox()
        self.history.setMinimumWidth(160)
        self.history_reload = button("Обновить историю", self.reload_history, True)
        self.history_open = button("Открыть анализ", self.open_history, True)
        history_row.addWidget(self.history, 1)
        history_row.addWidget(self.history_reload)
        history_row.addWidget(self.history_open)
        root.addLayout(history_row)
        self.buttons = (
            self.run_button,
            self.preview_button,
            self.check_button,
            self.history_reload,
            self.history_open,
            self.ask_button,
            demo,
            select,
        )
        self.provider.currentIndexChanged.connect(self.toggle_provider)
        self.toggle_provider()

    def toggle_provider(self):
        enabled = self.provider.currentData() == "openai_api"
        self.api_area.setVisible(enabled)
        if not enabled:
            self.consent.setChecked(False)

    def select_orders(self):
        if owner := getattr(self.window, "desktop_owner", None):
            owner.navigate(4)
        else:
            self.window.tabs.setCurrentWidget(self.window.form_scroll)

    def load_demo(self):
        self.window.fill_demo()
        self.window.tabs.setCurrentWidget(self)
        self.source_note.setText(
            "Загружен учебный пример оценок по текущим заказам. Это не реальный опрос экспертов."
        )

    def input(self):
        data = self.window.read_input()
        calculate(data)
        return deepcopy(data)

    def run(self):
        try:
            data = self.input()
            provider = self.provider.currentData()
            key = self.key.text().strip()
            model = self.model.text().strip()
            consent = self.consent.isChecked()
            if provider == "openai_api" and not consent:
                raise ValueError("Подтвердите отправку обезличенных показателей.")
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.message.setText("Анализ выполняется…")
        self.window.task(
            lambda: run_and_save(data, provider, key, model, consent), self.show_record
        )

    def show_record(self, record):
        if not record:
            return
        self.record = record
        self.message.setText("")
        self.output.setPlainText(
            f"Анализ №{record['id']} · сохранён в PostgreSQL\n\n"
            + report_text(record["input_data"], record["result"]).replace(
                "Режим: local_ml", "Режим: локальная модель"
            )
        )
        self.output.verticalScrollBar().setValue(0)

    def ask(self):
        try:
            q = self.question.text().strip()
            answer = answer_question(self.record, q)
            self.output.appendPlainText("\nВы: " + q + "\n\nРели: " + answer)
            self.question.clear()
            self.message.setText("")
        except ValueError as error:
            self.message.setText(str(error))

    def preview(self):
        try:
            body = request_body(self.input(), self.model.text().strip())
            self.output.setPlainText(
                "Имена, клиенты, бюджеты и задания не передаются.\n\n" + body["input"]
            )
        except ValueError as error:
            self.message.setText(str(error))

    def check(self):
        def done(result):
            lines = ["Проверка локальной модели на трёх наборах", ""]
            for row in result["datasets"]:
                lines.append(row["dataset"])
                lines.extend(
                    f"{r['name']}: индекс риска {r['risk']:.1%}" for r in row["results"]
                )
                lines.append("")
            lines.append(result["limitation"])
            self.output.setPlainText("\n".join(lines))

        self.window.task(self_check, done)

    def reload_history(self):
        def done(rows):
            self.history.clear()
            for r in rows:
                self.history.addItem(
                    f"№{r['id']} · {r['created_at']:%d.%m.%Y %H:%M}", r["id"]
                )

        self.window.task(recent_ai, done)

    def open_history(self):
        key = self.history.currentData()
        if key is not None:
            self.window.task(lambda: fetch_ai(key), self.show_record)
