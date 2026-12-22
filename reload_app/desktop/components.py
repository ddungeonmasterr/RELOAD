"""Presentation-only widgets. No SQL, API requests or business mutations."""

from datetime import date
from functools import lru_cache
from PySide6.QtCore import (
    Qt,
    QRectF,
    QSize,
    QVariantAnimation,
    QEasingCurve,
    QTimer,
    QMimeData,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QFont,
    QIcon,
    QPixmap,
    QDrag,
    QTransform,
    QRegion,
    QPainterPath,
    QCursor,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QStyledItemDelegate,
    QStyle,
    QApplication,
    QGraphicsOpacityEffect,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QComboBox,
    QSizePolicy,
)
from .tokens import COLORS as C, ASSETS, FAMILY, REDUCED_MOTION

ICONS = {
    "overview": "panels-top-left",
    "orders": "folder-open",
    "board": "columns-3",
    "chart": "chart-no-axes-combined",
    "expert": "users-round",
    "ai": "sparkles",
    "strategy": "git-branch",
    "about": "info",
    "budget": "wallet",
    "late": "triangle-alert",
    "active": "clock-3",
    "total": "folder-open",
    "refresh": "refresh-cw",
}
STATUS = {
    "Планируется": ("planned", "circle-dashed"),
    "В работе": ("info", "clock-3"),
    "На проверке": ("warning", "circle-help"),
    "Завершён": ("success", "circle-check"),
    "Просрочено": ("danger", "triangle-alert"),
    "До 7 дней": ("warning", "clock-3"),
}


def color(key):
    value = C.get(key, key)
    if value.startswith("rgba("):
        return QColor(*[int(v) for v in value[5:-1].split(",")])
    return QColor(value)


def font(size=14, weight=QFont.Normal):
    f = QFont(FAMILY)
    f.setPixelSize(size)
    f.setWeight(weight)
    f.setFeature(QFont.Tag.fromString("tnum"), 1)
    return f


def icon(kind, tone="text_secondary", size=18):
    return colored_icon(kind, C[tone], size)


@lru_cache(maxsize=256)
def colored_icon(kind, ink, size):
    path = ASSETS / "icons" / (ICONS.get(kind, kind) + ".svg")
    if not path.exists():
        path = ASSETS / "icons" / "circle-help.svg"
    data = (
        path.read_text()
        .replace("currentColor", ink)
        .replace('stroke-width="2"', 'stroke-width="1.75"')
    )
    render = QSvgRenderer(data.encode())
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    render.render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def text(value, kind=None):
    w = QLabel(str(value))
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    if kind:
        w.setObjectName(kind)
    if kind in ("title", "section"):
        typography = w.font()
        typography.setLetterSpacing(QFont.PercentageSpacing, 99)
        w.setFont(typography)
    return w


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def initials(value):
    return (
        "".join(
            next((c for c in word if c.isalnum()), "") for word in value.split()[:2]
        ).upper()
        or "—"
    )


def relative(record):
    day = record.get("deadline")
    if not day:
        return "Срок не указан", "neutral"
    if record.get("status") == "Завершён":
        return "Заказ завершён", "success"
    delta = (day - date.today()).days
    if delta < 0:
        return f"просрочено на {abs(delta)} дн.", "danger"
    if delta == 0:
        return "срок сегодня", "warning"
    if delta == 1:
        return "остался 1 день", "warning"
    return f"осталось {delta} дн.", "warning" if delta <= 7 else "text_muted"


class Avatar(QLabel):
    def __init__(self, name, size=32, parent=None):
        super().__init__(initials(name), parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(size, size)
        self.setToolTip(name)
        self.setObjectName("avatar")
        self.setStyleSheet(f"border-radius:{size // 2}px;")


class ElidedLabel(QLabel):
    def __init__(self, value, parent=None):
        super().__init__(value, parent)
        self.full_text = value
        self.setMinimumWidth(0)
        self.setToolTip(value)

    def resizeEvent(self, event):
        self.setText(
            self.fontMetrics().elidedText(self.full_text, Qt.ElideRight, self.width())
        )
        super().resizeEvent(event)


class ChoiceBox(QComboBox):
    """Always show the drop-down affordance, including with the Fusion style."""

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            pen = QPen(color("accent" if self.hasFocus() else "text_secondary"))
            pen.setWidthF(1.6)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            x, y = self.width() - 16, self.height() // 2
            painter.drawLine(x - 4, y - 2, x, y + 2)
            painter.drawLine(x, y + 2, x + 4, y - 2)


class StatusBox(ChoiceBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIconSize(QSize(15, 15))
        self.setFocusPolicy(Qt.StrongFocus)

    def apply_theme(self):
        for index in range(self.count()):
            status = self.itemText(index)
            if status in STATUS:
                tone, glyph = STATUS[status]
                self.setItemIcon(index, icon(glyph, tone, 15))

    def wheelEvent(self, event):
        # Scrolling the board should never commit an order update.
        if not self.view().isVisible():
            event.ignore()
            return
        super().wheelEvent(event)


class StatusPill(QLabel):
    def __init__(self, value, parent=None):
        super().__init__(parent)
        tone, kind = STATUS.get(value, ("neutral", "circle-dashed"))
        self.setText(value)
        self.setObjectName("statusPill")
        self.setProperty("tone", tone)
        self.setAccessibleName("Состояние: " + value)
        self.setProperty("statusIcon", kind)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        tone, kind = STATUS.get(self.text().strip(), ("neutral", "circle-dashed"))
        icon(kind, tone, 13).paint(p, 8, (self.height() - 13) // 2, 13, 13)
        p.end()


class ErrorLabel(QLabel):
    def __init__(self, value="", parent=None):
        super().__init__(value, parent)
        self.setObjectName("dangerText")
        self.setWordWrap(True)
        self.setContentsMargins(20, 0, 0, 0)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.text():
            p = QPainter(self)
            icon("triangle-alert", "danger", 13).paint(p, 0, 3, 13, 13)
            p.end()


class RoundedTable(QTableWidget):
    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.viewport().update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 16, 16)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))


class EmptyState(QFrame):
    def __init__(
        self,
        title="Заказов пока нет",
        detail="Создайте первый заказ или измените фильтры.",
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("flatCard")
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 32, 24, 32)
        mark = QLabel()
        mark.setPixmap(icon("orders", "text_muted", 28).pixmap(28, 28))
        mark.setAlignment(Qt.AlignCenter)
        v.addWidget(mark)
        for value, kind in [(title, "section"), (detail, "muted")]:
            w = text(value, kind)
            w.setAlignment(Qt.AlignCenter)
            v.addWidget(w)
        self.setMinimumHeight(160)


class Skeleton(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("flatCard")
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(16)
        for width in (240, 420, 320):
            line = QFrame()
            line.setObjectName("skeleton")
            line.setFixedHeight(18)
            line.setMaximumWidth(width)
            v.addWidget(line)
        self.setAccessibleName("Загрузка данных")


class NavButton(QPushButton):
    def __init__(self, title, kind, parent=None):
        super().__init__(title, parent)
        self.full_title = title
        self.kind = kind
        self.compact = False
        self.count = None
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setIconSize(QSize(18, 18))
        self.setFixedHeight(39)
        self.setToolTip(title)
        self.toggled.connect(self.sync_icon)
        self.sync_icon()

    def sync_icon(self, *_):
        self.setIcon(
            icon(self.kind, "accent" if self.isChecked() else "text_secondary")
        )

    def set_compact(self, value):
        self.compact = value
        self.setText("" if value else self.full_title)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count is not None and not self.compact:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.width() - 38, 12, 27, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(color("surface_3"))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(color("text_secondary"))
            p.setFont(font(11))
            p.drawText(r, Qt.AlignCenter, str(self.count))
            p.end()


class KpiCard(QFrame):
    clicked = Signal()

    def __init__(self, title, kind, parent=None):
        super().__init__(parent)
        budget = kind == "budget"
        self.setObjectName("overviewBudget" if budget else "overviewMetric")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(title)
        self.setMinimumWidth(0)
        self.setMinimumHeight(75 if budget else 58)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0 if budget else 5, 3, 5, 3)
        layout.setSpacing(2)
        caption = text(title, "caption")
        value_styles = {
            "budget": "overviewBudgetValue",
            "active": "overviewActiveValue",
            "late": "overviewLateValue",
        }
        self.value = text("—", value_styles.get(kind, "overviewMetricValue"))
        self.value.setWordWrap(False)
        self.value.setMinimumWidth(0)
        self.value.setSizePolicy(
            QSizePolicy.Ignored if budget else QSizePolicy.Preferred,
            QSizePolicy.Preferred,
        )
        contents = (self.value, caption) if budget else (caption, self.value)
        for widget in contents:
            layout.addWidget(widget)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(330)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._tick)
        self.last = None
        self.currency = False

    def _tick(self, value):
        number = f"{round(value):,}".replace(",", " ")
        if self.currency:
            self.value.setTextFormat(Qt.RichText)
            self.value.setText(f'{number} <span style="color:{C["accent"]}">₸</span>')
        else:
            self.value.setText(number)

    def recolor(self):
        if self.currency and self.last is not None:
            self._tick(self.last)

    def set_value(self, value, currency=False):
        self.currency = currency
        if value == self.last:
            return
        previous = self.last or 0
        self.last = value
        self.anim.stop()
        if REDUCED_MOTION or QApplication.instance().property("reloadReduceMotion"):
            self._tick(value)
        else:
            self.anim.setStartValue(float(previous))
            self.anim.setEndValue(float(value))
            self.anim.start()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class OrderDelegate(QStyledItemDelegate):
    """Rich table rendering; original item IDs and sort values stay intact."""

    def __init__(self, records, parent=None):
        super().__init__(parent)
        self.records = records

    def paint(self, p, option, index):
        record = self.records().get(index.data(Qt.UserRole))
        if not record:
            return super().paint(p, option, index)
        col = index.column()
        r = option.rect.adjusted(16, 0, -16, 0)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        selected = bool(option.state & QStyle.State_Selected)
        table = self.parent()
        hover = bool(option.state & QStyle.State_MouseOver)
        if isinstance(table, QTableWidget) and table.viewport().underMouse():
            hover = (
                table.rowAt(table.viewport().mapFromGlobal(QCursor.pos()).y())
                == index.row()
            )
        p.fillRect(
            option.rect,
            color("surface_3" if selected else "surface_2" if hover else "surface_1"),
        )
        p.setPen(QPen(color("border_subtle"), 1))
        p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        p.setFont(font(13))
        p.setPen(color("text_primary"))

        def line(
            value,
            rect,
            tone="text_primary",
            bold=False,
            align=Qt.AlignLeft | Qt.AlignVCenter,
            size=12,
        ):
            p.setFont(
                font(14 if bold else size, QFont.DemiBold if bold else QFont.Normal)
            )
            p.setPen(color(tone))
            p.drawText(
                rect,
                align,
                p.fontMetrics().elidedText(
                    str(value), Qt.ElideRight, int(rect.width())
                ),
            )

        if col == 1:
            line(record["name"], QRectF(r.x(), r.y() + 7, r.width(), 22), bold=True)
            line(
                record["service"],
                QRectF(r.x(), r.y() + 29, r.width(), 18),
                "text_muted",
            )
        elif col == 2:
            av = QRectF(r.x(), r.center().y() - 14, 28, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(color("accent_soft"))
            p.drawEllipse(av)
            p.setFont(font(10, QFont.DemiBold))
            p.setPen(color("accent"))
            p.drawText(av, Qt.AlignCenter, initials(record["client"]))
            line(
                record["client"],
                QRectF(r.x() + 38, r.y(), r.width() - 38, r.height()),
                "text_primary",
                size=14,
            )
        elif col == 4:
            value = record["status"]
            tone, kind = STATUS.get(value, ("neutral", "circle-dashed"))
            p.setFont(font(12, QFont.DemiBold))
            w = min(r.width(), p.fontMetrics().horizontalAdvance(value) + 37)
            box = QRectF(
                r.x(),
                r.y() + (3 if record.get("assigned_name") else (r.height() - 28) / 2),
                w,
                28,
            )
            p.setPen(Qt.NoPen)
            p.setBrush(color(tone + "_soft"))
            p.drawRoundedRect(box, 8, 8)
            icon(kind, tone, 13).paint(p, int(box.x() + 8), int(box.y() + 7), 13, 13)
            p.setPen(color(tone))
            p.drawText(
                QRectF(box.x() + 27, box.y(), box.width() - 33, 28),
                Qt.AlignLeft | Qt.AlignVCenter,
                p.fontMetrics().elidedText(
                    value, Qt.ElideRight, max(0, int(box.width() - 33))
                ),
            )
            if record.get("assigned_name"):
                line(
                    record["assigned_name"],
                    QRectF(r.x(), r.y() + 32, r.width(), 16),
                    "text_muted",
                    size=10,
                )
        elif col == 5:
            day = record["deadline"]
            value = day.strftime("%d.%m.%Y") if day else "—"
            rel, tone = relative(record)
            line(value, QRectF(r.x(), r.y() + 7, r.width(), 22), size=14)
            icon("triangle-alert" if tone == "danger" else "clock-3", tone, 12).paint(
                p, int(r.x()), int(r.y() + 32), 12, 12
            )
            line(rel, QRectF(r.x() + 17, r.y() + 29, r.width() - 17, 18), tone)
        elif col == 6:
            line(
                f"{record['budget']:,}".replace(",", " ") + " ₸",
                r,
                bold=True,
                align=Qt.AlignRight | Qt.AlignVCenter,
            )
        elif col == 7:
            if hover or selected or option.widget.hasFocus():
                icon("ellipsis", "text_secondary").paint(
                    p, int(r.center().x() - 9), int(r.center().y() - 9), 18, 18
                )
        else:
            line(index.data() or "", r)
        if option.state & QStyle.State_HasFocus:
            # Avatar and status painting leave a solid brush on this painter.
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color("accent"), 1))
            p.drawRoundedRect(option.rect.adjusted(1, 1, -1, -1), 4, 4)
        p.restore()


def order_table(records, compact=False):
    t = RoundedTable(0, 8)
    t.setHorizontalHeaderLabels(
        ["ID", "Заказ", "Клиент", "Услуга", "Состояние", "Срок", "Бюджет", ""]
    )
    t.setShowGrid(False)
    t.setMouseTracking(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setItemDelegate(OrderDelegate(records, t))
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(56)
    header = t.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    header.setHighlightSections(False)
    t.setColumnHidden(0, True)
    t.setColumnHidden(3, True)
    for col, width in [(1, 245), (2, 180), (4, 164), (5, 185), (6, 158), (7, 48)]:
        t.setColumnWidth(col, width)
    header.setSectionResizeMode(1, QHeaderView.Stretch)
    header.setSectionResizeMode(2, QHeaderView.Stretch)
    header.moveSection(header.visualIndex(5), header.visualIndex(4))
    t.horizontalHeaderItem(6).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if compact:
        t.setColumnHidden(7, True)
        t.setColumnHidden(2, True)
        t.setColumnWidth(5, 167)
        t.setColumnWidth(4, 158)
        t.setColumnWidth(6, 125)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return t


class StatusSegments(QFrame):
    def __init__(self, values, parent=None):
        super().__init__(parent)
        self.values = [(tone, count) for tone, count in values if count > 0]
        self.setFixedHeight(8)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), 3, 3)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setClipPath(path)
            painter.fillRect(self.rect(), color("surface_3"))
            usable = self.width() - 4 * (len(self.values) - 1)
            total = sum(count for _, count in self.values)
            x = 0.0
            for tone, count in self.values:
                width = count * usable / total
                painter.fillRect(QRectF(x, 0, width, self.height()), color(tone))
                x += width + 4


class StatusChart(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("overviewStatus")
        self.layout_body = QVBoxLayout(self)
        self.layout_body.setContentsMargins(19, 17, 19, 18)
        self.layout_body.setSpacing(9)
        self.set_values([])

    def set_values(self, values, *, status_note=None):
        layout = self.layout_body
        clear(layout)
        layout.addWidget(text("Статусы заказов", "section"))
        tones = [STATUS.get(name, ("neutral", "circle-dashed")) for name, _ in values]
        layout.addSpacing(3)
        layout.addWidget(
            StatusSegments(
                [(tone, count) for (tone, _), (_, count) in zip(tones, values)]
            )
        )
        self.marks = []
        for (tone, glyph), (name, value) in zip(tones, values):
            rule = QFrame()
            rule.setObjectName("overviewRule")
            layout.addWidget(rule)
            line = QHBoxLayout()
            mark = QLabel()
            self.marks.append((mark, glyph, tone))
            line.addWidget(mark)
            line.addWidget(text(name, "secondaryText"), 1)
            line.addWidget(text(value))
            layout.addLayout(line)
        layout.addStretch()
        if status_note:
            layout.addWidget(text(status_note, "overviewHealth"))
        self.apply_theme()

    def apply_theme(self):
        for mark, glyph, tone in self.marks:
            mark.setPixmap(icon(glyph, tone, 14).pixmap(14, 14))
        self.update()


class Timeline(QFrame):
    def __init__(self, open_order, all_orders, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.open_order = open_order
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 15)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(text("Ближайшие сроки", "section"), 1)
        link = QPushButton("Все заказы")
        link.setObjectName("ghost")
        link.setIcon(icon("arrow-right"))
        link.clicked.connect(all_orders)
        head.addWidget(link)
        root.addLayout(head)
        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(0)
        root.addLayout(self.rows_layout)
        self.set_rows([])

    def set_rows(self, rows):
        clear(self.rows_layout)
        if not rows:
            self.rows_layout.addWidget(text("Предстоящих сроков пока нет", "muted"))
            return
        months = (
            "янв",
            "фев",
            "мар",
            "апр",
            "май",
            "июн",
            "июл",
            "авг",
            "сен",
            "окт",
            "ноя",
            "дек",
        )
        for row in rows:
            date = row["deadline"]
            due, tone = relative(row)
            item = QPushButton()
            item.setObjectName("overviewDeadline")
            item.setMinimumHeight(56)
            item.setCursor(Qt.PointingHandCursor)
            item.setToolTip(f"{row['name']} · {row['client']} · {due}")
            item.setAccessibleName(item.toolTip())
            line = QHBoxLayout(item)
            line.setContentsMargins(0, 6, 4, 6)
            line.setSpacing(12)
            chip = text(
                f"{date.day} {months[date.month - 1]}",
                "overviewSoon" if tone == "warning" else "overviewDate",
            )
            chip.setFixedSize(67, 30)
            chip.setAlignment(Qt.AlignCenter)
            line.addWidget(chip)
            name = ElidedLabel(row["name"])
            name.setObjectName("deadlineName")
            client = ElidedLabel(row["client"])
            client.setObjectName("muted")
            lines = QVBoxLayout()
            lines.setSpacing(2)
            lines.addWidget(name)
            lines.addWidget(client)
            line.addLayout(lines, 1)
            suffix = text(due.capitalize(), "caption")
            line.addWidget(suffix)
            for caption in (chip, name, client, suffix):
                caption.setAttribute(Qt.WA_TransparentForMouseEvents)
            item.clicked.connect(
                lambda checked=False, key=row["id"]: self.open_order(key)
            )
            self.rows_layout.addWidget(item)


class BoardCard(QFrame):
    def __init__(self, record, open_order, move_order, parent=None, claim_order=None):
        super().__init__(parent)
        self.record = record
        self.drag_start = None
        self.setObjectName("orderCard")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip("Перетащите в другой столбец или измените состояние ниже")
        self.setFixedHeight(300 if claim_order else 260)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(StatusPill(record["status"]))
        head.addStretch()
        mark = QLabel()
        mark.setPixmap(icon("grip-vertical", "text_muted", 14).pixmap(14, 14))
        head.addWidget(mark)
        v.addLayout(head)
        name_button = QPushButton(record["name"].replace("&", "&&"))
        name_button.setObjectName("ghost")
        name_button.setStyleSheet(
            "text-align:left;padding:0px;min-height:28px;font-size:18px;"
        )
        name_button.setToolTip(record["name"])
        name_button.clicked.connect(lambda: open_order(record["id"]))
        v.addWidget(name_button)
        client = QHBoxLayout()
        client.addWidget(Avatar(record["client"], 28))
        client.addWidget(text(record["client"], "muted"), 1)
        v.addLayout(client)
        v.addWidget(text(f"{record['budget']:,} ₸".replace(",", " ")))
        rel, tone = relative(record)
        deadline = text(
            (
                record["deadline"].strftime("%d.%m.%Y") + " · "
                if record["deadline"]
                else ""
            )
            + rel,
            "muted",
        )
        deadline.setObjectName("boardDeadline")
        deadline.setProperty("tone", tone)
        v.addWidget(deadline)
        assignee = ElidedLabel(
            "Исполнитель: " + (record.get("assigned_name") or "не назначен")
        )
        assignee.setObjectName("muted")
        assignee.setToolTip(assignee.text())
        v.addWidget(assignee)
        self.claim_button = None
        if claim_order:
            self.claim_button = QPushButton(
                "Заказ завершён"
                if record["status"] == "Завершён"
                else "Заказ закреплён"
                if record.get("assigned_to")
                else "Взять в работу"
            )
            self.claim_button.setEnabled(
                not record.get("assigned_to") and record["status"] != "Завершён"
            )
            self.claim_button.clicked.connect(lambda: claim_order(record["id"]))
            v.addWidget(self.claim_button)
        v.addStretch()
        from reload_app.services.catalog import STATUSES

        select = StatusBox()
        self.selector = select
        select.addItems(STATUSES)
        select.apply_theme()
        select.setCurrentText(record["status"])
        select.setAccessibleName("Состояние заказа " + record["name"])
        select.activated.connect(
            lambda index: move_order(record["id"], STATUSES[index])
        )
        v.addWidget(select)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self.drag_start is not None
            and event.buttons() & Qt.LeftButton
            and (event.position().toPoint() - self.drag_start).manhattanLength()
            >= QApplication.startDragDistance()
        ):
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData("application/x-reload-order", str(self.record["id"]).encode())
            drag.setMimeData(mime)
            pix = self.grab()
            drag.setPixmap(
                pix.scaledToWidth(
                    min(260, pix.width()), Qt.SmoothTransformation
                ).transformed(QTransform().rotate(-2), Qt.SmoothTransformation)
            )
            drag.setHotSpot(self.drag_start)
            drag.exec(Qt.MoveAction)
            self.drag_start = None
        super().mouseMoveEvent(event)


class BoardColumn(QFrame):
    def __init__(self, state, move_order, parent=None):
        super().__init__(parent)
        self.state = state
        self.move_order = move_order
        self.setObjectName("boardColumn")
        self.setAcceptDrops(True)
        self.setMinimumWidth(220)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-reload-order"):
            event.acceptProposedAction()
            self.setStyleSheet(f"QFrame#boardColumn{{border:1px solid {C['accent']};}}")

    def dragLeaveEvent(self, event):
        self.setStyleSheet("")
        event.accept()

    def dropEvent(self, event):
        self.setStyleSheet("")
        try:
            key = int(
                bytes(event.mimeData().data("application/x-reload-order")).decode()
            )
        except ValueError:
            return
        self.move_order(key, self.state)
        event.acceptProposedAction()


def reveal(widget, delay=0):
    if REDUCED_MOTION or widget.window().property("reducedMotion"):
        return
    if hasattr(widget, "_reveal_timer"):
        widget._reveal_timer.stop()
    if hasattr(widget, "_reveal_animation"):
        widget._reveal_animation.stop()
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    animation = QVariantAnimation(widget)
    animation.setStartValue(0.4)
    animation.setEndValue(1.0)
    animation.setDuration(180)
    animation.valueChanged.connect(effect.setOpacity)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    origin = widget.pos()

    def tick(value):
        effect.setOpacity(value)
        widget.move(origin.x(), origin.y() + round((1 - value) * 10))

    animation.valueChanged.disconnect()
    animation.valueChanged.connect(tick)
    animation.finished.connect(lambda: widget.move(origin))
    widget._reveal_animation = animation
    timer = QTimer(widget)
    timer.setSingleShot(True)
    timer.timeout.connect(animation.start)
    widget._reveal_timer = timer
    timer.start(delay)
