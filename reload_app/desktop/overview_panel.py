"""Native overview panels for the RELOAD workspace."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout

from reload_app.services.projects import money

from .common import button, label
from .components import ElidedLabel, StatusPill, clear
from .tokens import ASSETS, COLORS


class SummaryBand(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("summaryBand")
        self.setMinimumHeight(272)
        self.original_artwork = QPixmap(str(ASSETS / "layers-metal.webp"))
        self.artwork = self.original_artwork
        self.apply_theme()

    def apply_theme(self):
        if self.original_artwork.isNull():
            return
        self.artwork = self.original_artwork.copy()
        tint = QColor(COLORS["accent"])
        tint.setAlpha(43)
        with QPainter(self.artwork) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            painter.fillRect(self.artwork.rect(), tint)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.artwork.isNull():
            return
        size = self.artwork.size().scaled(
            int(self.width() * 0.53), int(self.height() * 0.79), Qt.KeepAspectRatio
        )
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.setOpacity(0.87)
            painter.drawPixmap(
                self.width() - size.width() - 11,
                2,
                size.width(),
                size.height(),
                self.artwork,
            )


class ActiveOrders(QFrame):
    def __init__(self, open_order, show_all):
        super().__init__()
        self.setObjectName("card")
        self.open_order = open_order
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(18, 12, 12, 8)
        head.addWidget(label("Заказы в работе", "section"), 1)
        self.show_all = button(
            "Смотреть все", show_all, True, variant="ghost", size="sm"
        )
        head.addWidget(self.show_all)
        layout.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 8)
        self.body.setSpacing(0)
        layout.addLayout(self.body)
        layout.addStretch()
        self.set_rows([])

    @staticmethod
    def make_row(parent, name):
        frame = QFrame()
        frame.setObjectName(name)
        row = QGridLayout(frame)
        row.setContentsMargins(18, 6, 18, 6)
        row.setHorizontalSpacing(10)
        row.setColumnStretch(0, 1)
        for col, width in [(1, 58), (2, 99), (3, 105)]:
            row.setColumnMinimumWidth(col, width)
        parent.addWidget(frame)
        return row

    def set_rows(self, rows):
        clear(self.body)
        self.show_all.setText(f"Смотреть все ({len(rows)})")
        if not rows:
            message = label("Заказов в работе пока нет.", "muted")
            message.setContentsMargins(18, 4, 18, 12)
            self.body.addWidget(message)
            return
        header = self.make_row(self.body, "overviewTableHead")
        for i, title in enumerate(("Заказ", "Срок", "Статус", "Бюджет")):
            header.addWidget(
                label(title, "caption"), 0, i, Qt.AlignRight if i == 3 else Qt.AlignLeft
            )
        for record in rows[:4]:
            row = self.make_row(self.body, "overviewTableRow")
            names = QVBoxLayout()
            names.setSpacing(1)
            name = button(
                record["name"].replace("&", "&&"),
                lambda checked=False, key=record["id"]: self.open_order(key),
                True,
                variant="overviewOrder",
                size="sm",
            )
            name.setMinimumWidth(0)
            name.setToolTip(record["name"])
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            names.addWidget(name)
            client = ElidedLabel(record["client"])
            client.setObjectName("muted")
            names.addWidget(client)
            row.addLayout(names, 0, 0)
            deadline = record["deadline"]
            row.addWidget(
                label(
                    deadline.strftime("%d.%m") if deadline else "Без срока", "caption"
                ),
                0,
                1,
            )
            row.addWidget(StatusPill(record["status"]), 0, 2, Qt.AlignLeft)
            row.addWidget(label(money(record["budget"])), 0, 3, Qt.AlignRight)
