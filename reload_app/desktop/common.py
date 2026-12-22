"""Shared presentation helpers and unchanged background-job contract."""

from PySide6.QtCore import QObject, Signal, Slot, Qt, QRectF
from PySide6.QtGui import QPainter, QFont
from PySide6.QtWidgets import (
    QFrame,
    QVBoxLayout,
    QPushButton,
    QHeaderView,
    QAbstractItemView,
    QTableWidgetItem,
)
from .components import icon as icon
from .tokens import stylesheet
from .components import color, font, text, RoundedTable, ErrorLabel

STYLE = stylesheet()


def label(value, kind=None):
    return ErrorLabel(value) if kind == "dangerText" else text(value, kind)


def card(title=None):
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(16)
    if title:
        layout.addWidget(label(title, "section"))
    return frame, layout


def button(text, callback=None, secondary=False, variant=None, size="md"):
    item = QPushButton(text)
    item.setObjectName(variant or ("secondary" if secondary else "primary"))
    item.setMinimumHeight(32 if size == "sm" else 40)
    if callback:
        item.clicked.connect(callback)
    return item


def polish_table(table, editable=False):
    table.setShowGrid(False)
    table.setAlternatingRowColors(False)
    table.setMouseTracking(True)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(48)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.horizontalHeader().setHighlightSections(False)
    if not editable:
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return table


def grid(headers):
    table = RoundedTable(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setWordWrap(False)
    return polish_table(table)


class SortItem(QTableWidgetItem):
    def __lt__(self, other):
        left, right = self.data(Qt.UserRole + 1), other.data(Qt.UserRole + 1)
        if left is not None and right is not None:
            return left < right
        return super().__lt__(other)


class ResultBus(QObject):
    completed = Signal(int, object, object)


class Jobs(QObject):
    """QRunnable workers; all callbacks and widget mutations return to the GUI.

    Completed work is removed before callbacks can enqueue follow-up work.
    An account-bound queue revalidates its session in each worker.
    """

    busy = Signal(bool)
    error = Signal(str)

    def __init__(self, parent=None, session_token=None):
        super().__init__(parent)
        from PySide6.QtCore import QThreadPool

        self.pool = QThreadPool.globalInstance()
        self.sequence = 0
        self.threads = {}
        self.callbacks = {}
        self.session_token = session_token
        self.bus = ResultBus(self)
        self.bus.completed.connect(self._completed, Qt.QueuedConnection)

    def run(self, operation, callback, on_error=None):
        from contextvars import copy_context
        from PySide6.QtCore import QRunnable

        self.sequence += 1
        key = self.sequence
        bus = self.bus
        context = copy_context()
        session_token = self.session_token

        class Work(QRunnable):
            def run(self):
                def execute():
                    from reload_app.web.context import actor

                    marker = None
                    if session_token:
                        from reload_app.services.accounts import session_user

                        user = session_user(session_token)
                        if not user:
                            raise ValueError("Сеанс завершён. Войдите снова.")
                        marker = actor.set(user)
                    try:
                        return operation()
                    finally:
                        if marker is not None:
                            actor.reset(marker)

                try:
                    bus.completed.emit(key, context.run(execute), None)
                except Exception as error:
                    import psycopg

                    message = (
                        "База данных не ответила вовремя. Повторите действие."
                        if isinstance(error, psycopg.Error)
                        else str(error)
                        if isinstance(error, (ValueError, OSError))
                        else "Операция не выполнена. Повторите действие."
                    )
                    bus.completed.emit(key, None, message)

        worker = Work()
        self.threads[key] = worker
        self.callbacks[key] = (callback, on_error)
        self.busy.emit(True)
        self.pool.start(worker)
        return key

    @Slot(int, object, object)
    def _completed(self, key, value, message):
        self.threads.pop(key, None)
        callback, on_error = self.callbacks.pop(key, (None, None))
        try:
            if message is not None:
                (on_error or self.error.emit)(message)
            elif callback:
                callback(value)
        except Exception as error:
            self.error.emit(
                str(error)
                if isinstance(error, ValueError)
                else "Не удалось обновить экран. Нажмите «Обновить»."
            )
        finally:
            self.busy.emit(bool(self.threads))


class BarChart(QFrame):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.title = title
        self.values = []
        self.currency = False
        self.setMinimumHeight(270)
        self.setObjectName("card")
        self.setMouseTracking(True)

    def set_values(self, values, currency=False):
        self.values = values
        self.currency = currency
        self.setMinimumHeight(max(245, len(values) * 42 + 80))
        self.update()

    def mouseMoveEvent(self, event):
        index = int((event.position().y() - 65) // 42)
        if 0 <= index < len(self.values):
            name, value = self.values[index]
            self.setToolTip(
                name
                + " · "
                + f"{value:,}".replace(",", " ")
                + (" ₸" if self.currency else "")
            )
        else:
            self.setToolTip("")
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(color("text_primary"))
        p.setFont(font(18, QFont.DemiBold))
        p.drawText(24, 36, self.title)
        if not self.values:
            p.setPen(color("text_muted"))
            p.setFont(font(13))
            p.drawText(24, 90, "Данных пока нет")
            p.end()
            return
        maximum = max(v for _, v in self.values) or 1
        start = min(210, self.width() // 3)
        available = max(30, self.width() - start - (145 if self.currency else 65))
        tones = ["info", "neutral", "warning", "success"]
        for i, (name, value) in enumerate(self.values):
            y = 65 + i * 42
            p.setFont(font(12))
            p.setPen(color("text_secondary"))
            p.drawText(
                24, y + 15, p.fontMetrics().elidedText(name, Qt.ElideRight, start - 36)
            )
            p.setPen(Qt.NoPen)
            p.setBrush(color("surface_3"))
            p.drawRoundedRect(QRectF(start, y, available, 18), 5, 5)
            from .components import STATUS

            semantic = STATUS.get(name, (tones[i % len(tones)], ""))[0]
            p.setBrush(color("budget_bar" if self.currency else semantic))
            p.drawRoundedRect(QRectF(start, y, available * value / maximum, 18), 5, 5)
            p.setPen(color("text_primary"))
            number = f"{value:,}".replace(",", " ") + (" ₸" if self.currency else "")
            p.drawText(
                QRectF(
                    start + available + 12,
                    y - 3,
                    self.width() - start - available - 36,
                    24,
                ),
                Qt.AlignRight | Qt.AlignVCenter,
                number,
            )
        p.end()
