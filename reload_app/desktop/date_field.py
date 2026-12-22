"""Shared calendar appearance for Qt date fields."""

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QPalette, QTextCharFormat
from PySide6.QtWidgets import QCalendarWidget, QToolButton

from .components import icon
from .tokens import COLORS


def configure_calendar(field):
    field.setCalendarPopup(True)
    field.setDisplayFormat("dd.MM.yyyy")
    calendar = QCalendarWidget(field)
    calendar.setLocale(QLocale(QLocale.Russian, QLocale.Kazakhstan))
    calendar.setFirstDayOfWeek(Qt.Monday)
    calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    calendar.setMinimumWidth(300)
    calendar.setMinimumHeight(270)

    field.setCalendarWidget(calendar)
    apply_calendar_theme(calendar)


def apply_calendar_theme(calendar):
    palette = calendar.palette()
    palette.setColor(QPalette.Window, QColor(COLORS["surface_2"]))
    palette.setColor(QPalette.Base, QColor(COLORS["surface_2"]))
    palette.setColor(QPalette.Text, QColor(COLORS["text_primary"]))
    palette.setColor(QPalette.Highlight, QColor(COLORS["accent"]))
    palette.setColor(QPalette.HighlightedText, QColor(COLORS["on_accent"]))
    calendar.setPalette(palette)
    weekend = QTextCharFormat()
    weekend.setForeground(QColor(COLORS["info"]))
    for day in (Qt.Saturday, Qt.Sunday):
        calendar.setWeekdayTextFormat(day, weekend)

    for name, direction in (
        ("qt_calendar_prevmonth", "chevron-left"),
        ("qt_calendar_nextmonth", "chevron-right"),
    ):
        control = calendar.findChild(QToolButton, name)
        if control:
            control.setIcon(icon(direction, "text_primary"))
