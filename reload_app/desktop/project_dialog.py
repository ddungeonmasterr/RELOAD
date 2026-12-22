"""Validated native order form; writes are delegated to the window job queue."""

from datetime import date, timedelta
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QDateEdit,
    QPlainTextEdit,
    QWidget,
    QScrollArea,
    QFrame,
    QApplication,
)
from .numeric_fields import QSpinBox
from reload_app.services.catalog import STATUSES, SERVICES, MAX_BUDGET
from reload_app.services.projects import project_data
from .date_field import configure_calendar
from .common import label, button
from .components import StatusBox


class ProjectDialog(QDialog):
    def __init__(self, window, existing=None):
        super().__init__(window)
        self.owner = window
        self.existing = existing
        self.saving = False
        self.setWindowTitle("Изменить заказ" if existing else "Новый заказ")
        screen = window.screen() or QApplication.primaryScreen()
        available = screen.availableGeometry()
        self.resize(min(760, available.width() - 48), min(740, available.height() - 64))
        self.setMinimumSize(
            min(460, available.width() - 48), min(420, available.height() - 64)
        )
        self.setMaximumSize(available.width() - 24, available.height() - 32)
        self.move(available.center() - self.rect().center())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(16)
        self.form_scroll = QScrollArea()
        self.form_scroll.setWidgetResizable(True)
        self.form_scroll.setFrameShape(QFrame.NoFrame)
        self.form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("transparent")
        root = QVBoxLayout(content)
        root.setContentsMargins(0, 0, 8, 0)
        root.setSpacing(14)
        self.form_scroll.setWidget(content)
        outer.addWidget(self.form_scroll, 1)
        root.addWidget(label("Карточка заказа", "title"))
        root.addWidget(
            label(
                "Название, клиент и услуга обязательны. Остальное можно уточнить позже.",
                "muted",
            )
        )
        if existing:
            root.addWidget(
                label(
                    "Исполнитель: " + (existing.get("assigned_name") or "не назначен"),
                    "muted",
                )
            )
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setSpacing(8)
        root.addLayout(form)
        self.name = QLineEdit()
        self.client = QLineEdit()
        for item in (self.name, self.client):
            item.setMaxLength(160)
        self.service = QComboBox()
        self.service.setEditable(True)
        self.service.addItems(SERVICES)
        self.status = StatusBox()
        self.status.addItems(STATUSES)
        self.status.apply_theme()
        self.budget = QSpinBox()
        self.budget.setRange(0, MAX_BUDGET)
        self.budget.setSuffix(" ₸")
        self.budget.setSingleStep(1000)
        self.budget.setGroupSeparatorShown(True)
        self.has_deadline = QCheckBox("Указать срок сдачи")
        self.has_deadline.setChecked(True)
        self.deadline = QDateEdit()
        configure_calendar(self.deadline)
        day = date.today() + timedelta(days=7)
        self.deadline.setDate(QDate(day.year, day.month, day.day))
        self.has_deadline.toggled.connect(self.deadline.setEnabled)
        for name, widget in [
            ("Название", self.name),
            ("Клиент", self.client),
            ("Услуга", self.service),
            ("Статус", self.status),
            ("Бюджет", self.budget),
        ]:
            widget.setAccessibleName(name)
            if name in ("Название", "Клиент", "Услуга"):
                container = QWidget()
                container.setObjectName("transparent")
                field_layout = QVBoxLayout(container)
                field_layout.setContentsMargins(0, 0, 0, 0)
                field_layout.setSpacing(4)
                field_layout.addWidget(widget)
                error = label("", "dangerText")
                error.hide()
                field_layout.addWidget(error)
                widget.inline_error = error
                form.addRow(name, container)
            else:
                form.addRow(name, widget)
            form.labelForField(
                container if name in ("Название", "Клиент", "Услуга") else widget
            ).setObjectName("caption")
        dates = QHBoxLayout()
        dates.addWidget(self.has_deadline)
        dates.addWidget(self.deadline)
        form.addRow("Срок", dates)
        self.task = QPlainTextEdit()
        self.task.setPlaceholderText(
            "Задача, требования и примечания · до 5000 символов"
        )
        self.task.setMinimumHeight(110)
        self.task.setMaximumHeight(180)
        root.addWidget(self.task)
        self.message = label("", "dangerText")
        outer.addWidget(self.message)
        row = QHBoxLayout()
        row.addStretch()
        self.cancel = button("Отмена", self.reject, True)
        self.save_button = button("Сохранить заказ", self.submit)
        row.addWidget(self.cancel)
        row.addWidget(self.save_button)
        outer.addLayout(row)
        if existing:
            self.name.setText(existing["name"])
            self.client.setText(existing["client"])
            self.service.setCurrentText(existing["service"])
            self.status.setCurrentText(existing["status"])
            self.budget.setValue(existing["budget"])
            self.task.setPlainText(existing["task"])
            self.has_deadline.setChecked(existing["deadline"] is not None)
            self.deadline.setEnabled(existing["deadline"] is not None)
            if existing["deadline"]:
                day = existing["deadline"]
                self.deadline.setDate(QDate(day.year, day.month, day.day))

    def mark_invalid(self, message):
        matched = False
        for name, field in [
            ("Название", self.name),
            ("Клиент", self.client),
            ("Услуга", self.service),
        ]:
            invalid = name.casefold() in message.casefold()
            field.setProperty("invalid", invalid)
            field.style().unpolish(field)
            field.style().polish(field)
            field.inline_error.setText("Ошибка: " + message if invalid else "")
            field.inline_error.setVisible(invalid)
            if invalid:
                field.setFocus()
                matched = True
        self.message.setVisible(not matched)

    def values(self):
        return project_data(
            {
                "name": self.name.text(),
                "client": self.client.text(),
                "service": self.service.currentText(),
                "status": self.status.currentText(),
                "budget": self.budget.value(),
                "task": self.task.toPlainText(),
                "deadline": self.deadline.date().toString("yyyy-MM-dd")
                if self.has_deadline.isChecked()
                else None,
            }
        )

    def submit(self):
        if self.saving:
            return
        try:
            data = self.values()
        except ValueError as error:
            self.message.setText("Ошибка: " + str(error))
            self.mark_invalid(str(error))
            return
        self.saving = True
        self.save_button.setEnabled(False)
        self.cancel.setEnabled(False)
        self.message.setText("Сохранение…")
        self.owner.save_order(data, self.existing, self)

    def failed(self, message):
        self.saving = False
        self.save_button.setEnabled(True)
        self.cancel.setEnabled(True)
        self.message.show()
        self.message.setText("Ошибка: " + message)

    def reject(self):
        if not self.saving:
            super().reject()

    def closeEvent(self, event):
        if self.saving:
            event.ignore()
        else:
            event.accept()
