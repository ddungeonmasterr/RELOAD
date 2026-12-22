"""Native theme picker with miniature previews of each color scheme."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QMenu

from .tokens import BASE_COLORS, THEME_NAMES, THEMES


class AppearanceMenu(QMenu):
    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.setObjectName("appearanceMenu")
        self.setAccessibleName("Цветовая тема")
        self.setMinimumWidth(218)
        self.choices = QActionGroup(self)
        for key, title in THEME_NAMES.items():
            action = self.addAction(title)
            action.setData(key)
            action.setCheckable(True)
            self.choices.addAction(action)
        self.select_theme(theme)
        self.aboutToShow.connect(self.focus_current_theme)

    def select_theme(self, theme):
        for action in self.actions():
            action.setChecked(action.data() == theme)
        self.update()

    def focus_current_theme(self):
        self.setActiveAction(self.choices.checkedAction())

    @staticmethod
    def theme_icon(theme):
        palette = BASE_COLORS | THEMES[theme]
        dot = QPixmap(28, 28)
        dot.fill(Qt.transparent)
        with QPainter(dot) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette["accent_soft"]))
            painter.drawEllipse(QRectF(1, 1, 26, 26))
            painter.setBrush(QColor(palette["accent"]))
            painter.drawEllipse(QRectF(7, 7, 14, 14))
        dot.setDevicePixelRatio(2)
        return QIcon(dot)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            for action in self.actions():
                rect = self.actionGeometry(action)
                palette = BASE_COLORS | THEMES[action.data()]
                accent = QColor(palette["accent"])
                x, y = rect.left() + 12, rect.center().y() - 10
                painter.setPen(QPen(QColor(palette["border_strong"]), 1))
                painter.setBrush(QColor(palette["bg_base"]))
                painter.drawRoundedRect(QRectF(x, y, 30, 21), 5, 5)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(palette["surface_3"]))
                painter.drawRoundedRect(QRectF(x + 4, y + 4, 5, 13), 2, 2)
                painter.setBrush(QColor(palette["surface_2"]))
                painter.drawRoundedRect(QRectF(x + 12, y + 4, 14, 13), 2, 2)
                painter.setBrush(accent)
                painter.drawRoundedRect(QRectF(x + 15, y + 11, 8, 2), 1, 1)

                if action.isChecked():
                    center = QPointF(rect.right() - 19, rect.center().y())
                    painter.setBrush(QColor(palette["accent_soft"]))
                    painter.drawEllipse(center, 8, 8)
                    pen = QPen(accent)
                    pen.setWidthF(1.5)
                    pen.setCapStyle(Qt.RoundCap)
                    pen.setJoinStyle(Qt.RoundJoin)
                    painter.setPen(pen)
                    painter.drawPolyline(
                        QPolygonF(
                            [
                                center + QPointF(-3.2, 0),
                                center + QPointF(-1.1, 2.1),
                                center + QPointF(3.4, -2.5),
                            ]
                        )
                    )
