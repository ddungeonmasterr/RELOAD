"""Complete native RELOAD application; no embedded browser or web view."""

from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QUrl, QLocale, QTimer
from PySide6.QtGui import (
    QDesktopServices,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QFrame,
    QStackedWidget,
    QScrollArea,
    QCalendarWidget,
    QLineEdit,
    QMessageBox,
    QFileDialog,
    QSizePolicy,
    QTableWidgetItem,
    QMenu,
)

from reload_app.config import CONFIG_DIR, connection_options
from reload_app.database.projects import (
    fetch_all,
    save_project,
    delete_project,
    claim_project,
)
from reload_app.services.projects import (
    project_data,
    money,
    deadline_state,
    export_csv,
    import_csv,
)
from reload_app.services.catalog import STATUSES
from .common import Jobs, SortItem, BarChart, button, card, grid, icon, label
from .tokens import (
    THEMES,
    install_font,
    saved_theme,
    set_theme,
    stylesheet,
    theme_settings,
)
from .date_field import apply_calendar_theme
from .overview_panel import ActiveOrders, SummaryBand
from .appearance_menu import AppearanceMenu
from .components import (
    NavButton,
    Avatar,
    ElidedLabel,
    KpiCard,
    StatusChart,
    Timeline,
    EmptyState,
    Skeleton,
    BoardCard,
    BoardColumn,
    StatusPill,
    StatusBox,
    ChoiceBox,
    order_table,
    clear,
)
from .project_dialog import ProjectDialog
from .strategy_panel import StrategyPanel
from .expert_window import ExpertWindow

PAGES = [
    ("Обзор студии", "overview"),
    ("Заказы", "orders"),
    ("Доска заказов", "board"),
    ("Аналитика", "chart"),
    ("Экспертная оценка", "expert"),
    ("ИИ-аналитик", "ai"),
    ("Стратегии", "strategy"),
    ("О приложении", "about"),
    ("Профиль", "expert"),
    ("История", "active"),
    ("Отчёты", "download"),
    ("Настройки", "list-filter"),
]
DESCRIPTIONS = [
    "Заказы, сроки и бюджет дизайн-студии в одном окне.",
    "Все заказы студии: клиенты, сроки и состояния.",
    "Рабочая очередь с быстрым изменением статуса.",
    "Статусы, услуги и бюджеты по данным реестра.",
    "Взвешенная оценка, рекомендации и история расчётов.",
    "Риск сроков и объяснения на основе данных заказа.",
    "Матрицы выигрышей, равновесие Нэша и эксперименты.",
    "Технологии, подключение к базе и порядок работы.",
    "Личные данные, почта и безопасность аккаунта.",
    "Изменения заказов, расчёты и сформированные отчёты.",
    "PDF, Word, таблицы и отправка результатов по почте.",
    "Подключения и параметры рабочего пространства.",
]


class DesktopWindow(QMainWindow):
    def __init__(self, user=None, session_token=None, on_logout=None):
        super().__init__()
        self.user = user
        self.session_token = session_token
        self.on_logout = on_logout
        self._board_render_pending = False
        install_font()
        self.theme = saved_theme()
        set_theme(self.theme)
        self.setWindowTitle("RELOAD · Дизайн-студия · Слои")
        self.setWindowIcon(icon("reload-layers", "accent", 24))
        available = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        self.resize(
            min(1536, available.width() - 32), min(1000, available.height() - 48)
        )
        self.setMinimumSize(
            min(820, available.width() - 32), min(600, available.height() - 48)
        )
        self.setStyleSheet(stylesheet())
        self.rows = []
        self.by_id = {}
        self.visible_rows = []
        self.editor = None
        self.expert = None
        self.loaded = False
        self.page_index = 0
        self.jobs = Jobs(self, session_token=session_token)
        self.jobs.error.connect(self.show_error)
        self.jobs.busy.connect(self.busy_changed)
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(214)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(14, 24, 14, 18)
        side.setSpacing(4)
        brand = QHBoxLayout()
        self.logo = label("", "brandMark")
        self.logo.setAlignment(Qt.AlignCenter)
        self.logo.setFixedSize(34, 34)
        self.logo.setAccessibleName("RELOAD · Слои")
        self.logo.setPixmap(icon("reload-layers", "accent", 24).pixmap(24, 24))
        brand.addWidget(self.logo)
        brand_names = QVBoxLayout()
        brand_names.setSpacing(1)
        self.brand_word = label("RELOAD", "brand")
        self.brand_note = label("Дизайн-студия", "muted")
        brand_names.addWidget(self.brand_word)
        brand_names.addWidget(self.brand_note)
        brand.addLayout(brand_names, 1)
        side.addLayout(brand)
        side.addSpacing(17)
        self.nav = [None] * len(PAGES)
        self.group_labels = []
        navigation = QWidget()
        navigation.setObjectName("transparent")
        navigation_layout = QVBoxLayout(navigation)
        navigation_layout.setContentsMargins(0, 0, 0, 0)
        navigation_layout.setSpacing(4)
        for i in [0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 7]:
            title, kind = PAGES[i]
            if i in (0, 3, 8):
                heading = label({0: "РАБОТА", 3: "АНАЛИЗ", 8: "СИСТЕМА"}[i], "caption")
                navigation_layout.addSpacing(12 if i else 0)
                navigation_layout.addWidget(heading)
                self.group_labels.append(heading)
            item = NavButton(title if i else "Обзор", kind)
            item.clicked.connect(lambda checked=False, index=i: self.navigate(index))
            navigation_layout.addWidget(item)
            self.nav[i] = item
        navigation_layout.addStretch()
        nav_scroll = QScrollArea()
        nav_scroll.setObjectName("navigationScroll")
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_scroll.viewport().setObjectName("transparent")
        nav_scroll.setWidget(navigation)
        side.addWidget(nav_scroll, 1)
        side.addSpacing(16)
        self.profile = QWidget()
        self.profile.setObjectName("sidebarFooter")
        profile = QHBoxLayout(self.profile)
        profile.setContentsMargins(0, 12, 0, 0)
        profile.setSpacing(12)
        profile.addWidget(Avatar((user or {}).get("name", "Локальный режим"), 36))
        names = QVBoxLayout()
        names.setSpacing(3)
        self.profile_name = ElidedLabel((user or {}).get("name", "Локальный режим"))
        self.profile_name.setStyleSheet("font-size:12px;font-weight:600;")
        names.addWidget(self.profile_name)
        names.addWidget(label((user or {}).get("role", "Тестирование"), "muted"))
        profile.addLayout(names, 1)
        side.addWidget(self.profile)
        self.account_button = button(
            "Профиль и выход", lambda: self.navigate(8), True, variant="ghost"
        )
        side.addWidget(self.account_button)
        root.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("canvas")
        area = QVBoxLayout(self.content)
        area.setContentsMargins(27, 24, 27, 14)
        area.setSpacing(18)
        self.content.setMaximumWidth(1504)
        canvas = QWidget()
        canvas.setObjectName("canvas")
        centering = QHBoxLayout(canvas)
        centering.setContentsMargins(0, 0, 0, 0)
        centering.addStretch()
        centering.addWidget(self.content, 1)
        centering.addStretch()
        root.addWidget(canvas, 1)
        top = QHBoxLayout()
        top.setSpacing(12)
        head = QVBoxLayout()
        head.setSpacing(6)
        self.title = label(PAGES[0][0], "overviewTitle")
        self.subtitle = label(self.date_line(), "secondaryText")
        head.addWidget(self.title)
        head.addWidget(self.subtitle)
        top.addLayout(head, 1)
        self.command_button = button("Поиск", self.focus_search, True)
        self.command_button.setIcon(icon("search"))
        self.command_button.setToolTip("Найти заказ · Ctrl+K")
        top.addWidget(self.command_button)
        self.refresh_button = button("Обновить", self.refresh, True)
        self.refresh_button.setObjectName("ghost")
        self.refresh_button.setIcon(icon("refresh"))
        top.addWidget(self.refresh_button)
        self.theme_button = button(
            "Оформление", secondary=True, variant="appearanceTrigger"
        )
        self.theme_button.setAccessibleName("Оформление")
        self.theme_menu = AppearanceMenu(self.theme, self.theme_button)
        self.theme_button.setMenu(self.theme_menu)
        self.theme_button.setIcon(self.theme_menu.theme_icon(self.theme))
        self.theme_menu.triggered.connect(
            lambda action: self.change_theme(action.data())
        )
        top.addWidget(self.theme_button)
        self.new_button = button("Новый заказ", self.new_order)
        self.new_button.setIcon(icon("plus", "on_accent"))
        top.addWidget(self.new_button)
        area.addLayout(top)
        self.stack = QStackedWidget()
        area.addWidget(self.stack, 1)
        self.dashboard, self.dashboard_layout = self.scroll_page()
        self.stack.addWidget(self.dashboard)
        self.build_dashboard()
        self.orders = QWidget()
        self.stack.addWidget(self.orders)
        self.build_orders()
        self.board, self.board_layout = self.scroll_page()
        self.stack.addWidget(self.board)
        self.analytics, self.analytics_layout = self.scroll_page()
        self.stack.addWidget(self.analytics)
        self.build_analytics()
        self.expert_holder = QWidget()
        self.expert_layout = QVBoxLayout(self.expert_holder)
        self.expert_layout.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.expert_holder)
        self.ai_placeholder = QWidget()
        self.stack.addWidget(self.ai_placeholder)
        self.strategy = StrategyPanel(self)
        self.stack.addWidget(self.strategy)
        self.about, self.about_layout = self.scroll_page()
        self.stack.addWidget(self.about)
        self.build_about()
        from .system_panels import (
            ProfilePanel,
            HistoryPanel,
            ReportsPanel,
            SettingsPanel,
        )

        self.profile_panel = ProfilePanel(self)
        self.history_panel = HistoryPanel(self)
        self.reports_panel = ReportsPanel(self)
        self.settings_panel = SettingsPanel(self)
        for panel in (
            self.profile_panel,
            self.history_panel,
            self.reports_panel,
            self.settings_panel,
        ):
            if panel in (self.history_panel, self.settings_panel):
                self.stack.addWidget(panel)
            else:
                page, layout = self.scroll_page()
                layout.addWidget(panel)
                layout.addStretch()
                self.stack.addWidget(page)
        self.global_buttons = [
            self.refresh_button,
            self.new_button,
            self.claim_button,
            self.edit_button,
            self.delete_button,
            self.import_button,
            self.export_button,
            *self.strategy.buttons,
            *self.profile_panel.buttons,
            *self.history_panel.buttons,
            *self.reports_panel.buttons,
            *self.settings_panel.buttons,
        ]
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_order)
        QShortcut(QKeySequence("F5"), self, activated=self.refresh)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Meta+K"), self, activated=self.focus_search)
        self.statusBar().showMessage("Подключение к базе данных…")
        self.navigate(0)
        self.refresh()
        self.apply_preferences((user or {}).get("preferences", {}))
        self.sync_timer = QTimer(self)
        self.sync_timer.setInterval(5000)
        self.sync_timer.timeout.connect(self.sync_orders)
        self.sync_timer.start()

    def change_theme(self, name):
        if name not in THEMES or name == self.theme:
            return
        self.theme = name
        preferences = theme_settings()
        preferences.setValue("appearance/theme", name)
        preferences.sync()
        set_theme(name)
        self.apply_preferences((self.user or {}).get("preferences", {}))
        glyph = icon("reload-layers", "accent", 24)
        self.logo.setPixmap(glyph.pixmap(24, 24))
        self.setWindowIcon(glyph)
        self.theme_menu.select_theme(name)
        self.theme_button.setIcon(self.theme_menu.theme_icon(name))
        self.summary.apply_theme()
        self.overview_status.apply_theme()
        for combo in self.findChildren(StatusBox):
            combo.apply_theme()
        self.table.viewport().update()
        self.due_table.viewport().update()
        for calendar in self.findChildren(QCalendarWidget):
            apply_calendar_theme(calendar)
        self.delete_button.setIcon(icon("trash-2", "danger"))
        self.alert_mark.setPixmap(icon("triangle-alert", "danger", 20).pixmap(20, 20))
        self.alert_action.setIcon(icon("arrow-right", "danger"))
        self.kpi_cards["budget"].recolor()
        for nav in self.nav:
            nav.sync_icon()
        if preferences.status() != preferences.Status.NoError:
            self.statusBar().showMessage(
                "Оформление применено. Не удалось сохранить выбор.", 7000
            )

    def apply_preferences(self, preferences):
        import re

        sheet = stylesheet()
        scale = preferences.get("text_scale", 100) / 100
        sheet = re.sub(
            r"font-size:(\d+)px",
            lambda m: f"font-size:{round(int(m[1]) * scale)}px",
            sheet,
        )
        if preferences.get("density") == "compact":
            sheet += "\nQLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QDateEdit{padding:5px;min-height:20px;}"
        self.setStyleSheet(sheet)
        if self.expert is not None:
            self.expert.setStyleSheet(sheet)
        QApplication.instance().setProperty(
            "reloadReduceMotion", preferences.get("reduce_motion", False)
        )

    @staticmethod
    def scroll_page():
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        outer = QWidget()
        outer.setObjectName("canvas")
        h = QHBoxLayout(outer)
        h.setContentsMargins(0, 0, 0, 0)
        h.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        content = QWidget()
        content.setObjectName("pageContent")
        content.setMaximumWidth(1440)
        content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        h.addWidget(content, 1)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        scroll.setWidget(outer)
        return scroll, layout

    def build_dashboard(self):
        self.alert = QFrame()
        self.alert.setObjectName("alert")
        row = QHBoxLayout(self.alert)
        row.setContentsMargins(20, 12, 16, 12)
        row.setSpacing(12)
        mark = label("")
        self.alert_mark = mark
        mark.setPixmap(icon("triangle-alert", "danger", 20).pixmap(20, 20))
        row.addWidget(mark)
        self.alert_text = label("")
        row.addWidget(self.alert_text, 1)
        action = button("Разобрать", lambda: self.orders_view(due="Просрочено"), True)
        action.setObjectName("ghost")
        self.alert_action = action
        action.setIcon(icon("arrow-right", "danger"))
        row.addWidget(action)
        self.alert.setMinimumHeight(64)
        self.alert.hide()
        self.dashboard_layout.addWidget(self.alert)
        self.summary = SummaryBand()
        summary_layout = QVBoxLayout(self.summary)
        summary_layout.setContentsMargins(21, 18, 21, 12)
        summary_layout.setSpacing(9)
        summary_layout.addWidget(label("Заказы студии", "section"))
        self.kpi_cards = {}
        self.metrics = {}
        self.kpi_grid = QGridLayout()
        self.kpi_grid.setColumnStretch(0, 1)
        self.kpi_grid.setColumnStretch(1, 1)
        self.kpi_grid.setColumnStretch(2, 1)
        self.kpi_grid.setSpacing(6)
        for index, (key, title) in enumerate(
            [
                ("total", "Всего заказов"),
                ("active", "В работе"),
                ("late", "Просрочено"),
                ("budget", "Сумма бюджетов заказов"),
            ]
        ):
            frame = KpiCard(title, key)
            self.kpi_cards[key] = frame
            self.metrics[key] = frame.value
            if key == "budget":
                summary_layout.addWidget(frame)
            else:
                self.kpi_grid.addWidget(frame, 0, index)
            frame.clicked.connect(
                lambda key=key: self.orders_view(
                    state="В работе" if key == "active" else "",
                    due="Просрочено" if key == "late" else "Любой срок",
                )
            )
        summary_layout.addStretch()
        summary_layout.addLayout(self.kpi_grid)
        self.overview_grid = QGridLayout()
        self.overview_grid.setSpacing(16)
        self.overview_grid.setColumnStretch(0, 2)
        self.overview_grid.setColumnStretch(1, 1)
        self.overview_status = StatusChart()
        self.timeline = Timeline(self.open_order, self.orders_view)
        self.active_orders = ActiveOrders(
            self.open_order, lambda: self.orders_view(state="В работе")
        )
        self.overview_grid.addWidget(self.summary, 0, 0)
        self.overview_grid.addWidget(self.overview_status, 0, 1)
        self.overview_grid.addWidget(self.active_orders, 1, 0)
        self.overview_grid.addWidget(self.timeline, 1, 1)
        self.dashboard_layout.addLayout(self.overview_grid)

        self.attention_frame, layout = card("Просроченные заказы")
        self.due_table = order_table(lambda: self.by_id, True)
        self.due_table.cellDoubleClicked.connect(self.open_due)
        layout.addWidget(self.due_table)
        self.attention_frame.hide()
        self.dashboard_layout.addWidget(self.attention_frame)
        self.loading_skeleton = Skeleton()
        self.dashboard_layout.addWidget(self.loading_skeleton)
        self.dashboard_layout.addStretch()

    def build_orders(self):
        layout = QVBoxLayout(self.orders)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        filters = QHBoxLayout()
        filters.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти заказ, клиента или услугу")
        self.search.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Поиск заказов")
        self.status_filter = StatusBox()
        self.status_filter.addItem("Все состояния", "")
        for state in STATUSES:
            self.status_filter.addItem(state, state)
        self.status_filter.apply_theme()
        self.service_filter = ChoiceBox()
        self.service_filter.addItem("Все услуги", "")
        self.due_filter = ChoiceBox()
        self.due_filter.addItems(["Любой срок", "Просрочено", "До 7 дней", "Без срока"])
        filters.addWidget(self.search, 3)
        for control, caption in [
            (self.status_filter, "Состояние"),
            (self.service_filter, "Услуга"),
            (self.due_filter, "Срок"),
        ]:
            control.setAccessibleName(caption)
            filters.addWidget(control, 1)
        layout.addLayout(filters)
        toolbar = QHBoxLayout()
        self.count_label = label("Загрузка…", "muted")
        toolbar.addWidget(self.count_label, 1)
        self.claim_button = button("Взять в работу", self.claim_selected, True)
        self.edit_button = button("Изменить", self.edit_selected, True)
        self.edit_button.setIcon(icon("pencil"))
        self.delete_button = button("Удалить", self.delete_selected, True)
        self.delete_button.setObjectName("danger")
        self.delete_button.setIcon(icon("trash-2", "danger"))
        self.import_button = button("Импорт CSV", self.import_file, True)
        self.import_button.setObjectName("ghost")
        self.import_button.setIcon(icon("upload"))
        self.export_button = button("Экспорт CSV", self.export_file, True)
        self.export_button.setObjectName("ghost")
        self.export_button.setIcon(icon("download"))
        for item in (
            self.import_button,
            self.export_button,
            self.claim_button,
            self.edit_button,
            self.delete_button,
        ):
            toolbar.addWidget(item)
        layout.addLayout(toolbar)
        self.table = order_table(lambda: self.by_id)
        self.table.setSortingEnabled(True)
        self.table.currentCellChanged.connect(self.update_order_actions)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit_selected())
        self.table.cellClicked.connect(self.table_action)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.table_menu)
        QShortcut(QKeySequence("Return"), self.table, activated=self.edit_selected)
        layout.addWidget(self.table, 1)
        self.orders_empty = EmptyState(
            "Ничего не найдено", "Попробуйте другой запрос или сбросьте фильтры."
        )
        layout.addWidget(self.orders_empty)
        self.orders_empty.hide()
        layout.addWidget(
            label(
                "Двойной щелчок — карточка заказа. Ctrl+N — новый заказ · F5 — обновить.",
                "muted",
            )
        )
        self.search.textChanged.connect(self.filter_orders)
        for combo in (self.status_filter, self.service_filter, self.due_filter):
            combo.currentIndexChanged.connect(self.filter_orders)

    def build_analytics(self):
        intro = label("Состояние студии в цифрах", "section")
        self.analytics_layout.addWidget(intro)
        self.status_chart = BarChart("Заказы по состояниям")
        self.service_chart = BarChart("Бюджеты по услугам")
        row = QHBoxLayout()
        row.setSpacing(24)
        row.addWidget(self.status_chart, 1)
        row.addWidget(self.service_chart, 1)
        self.analytics_layout.addLayout(row)
        self.client_table = grid(["Клиент", "Заказов", "Сумма бюджетов"])
        self.client_table.setMinimumHeight(320)
        for col in (1, 2):
            self.client_table.horizontalHeaderItem(col).setTextAlignment(
                Qt.AlignRight | Qt.AlignVCenter
            )
        frame, layout = card("Клиенты студии")
        layout.addWidget(self.client_table)
        self.analytics_layout.addWidget(frame)
        self.analytics_layout.addWidget(
            label(
                "Показатели рассчитаны по реестру. Бюджеты заказов не равны фактическим оплатам.",
                "muted",
            )
        )
        self.analytics_layout.addStretch()

    def build_about(self):
        frame, v = card("RELOAD · Дизайн-студия · версия 2.3")
        v.addWidget(
            label(
                "Рабочее пространство для заказов, аналитики и объяснимого выбора решений.",
                "secondaryText",
            )
        )
        v.addWidget(
            label(
                "Учебная CRM на Python: от первого брифа до завершённого заказа. Система помогает видеть сроки и бюджеты, сравнивать варианты и сохранять основания решения.",
                "muted",
            )
        )
        self.about_layout.addWidget(frame)
        features, v = card("Что умеет приложение")
        for title, description in [
            (
                "Заказы и доска",
                "Создание, поиск, состояния, контроль сроков, бюджеты и защита от устаревшего редактирования.",
            ),
            (
                "Аналитика",
                "Распределение заказов по состояниям, услугам и клиентам; бюджеты не выдаются за выручку.",
            ),
            (
                "Экспертная оценка",
                "Четыре критерия, веса, три эксперта, объяснение рейтинга и чувствительность к изменениям.",
            ),
            (
                "ИИ-аналитик",
                "Локальная модель риска, рекомендации и вопросы по сохранённому анализу; внешний API — по согласию.",
            ),
            (
                "Стратегии",
                "Максимин, минимальное сожаление, ожидаемый эффект, равновесия Нэша, чувствительность и повторяющиеся игры.",
            ),
            (
                "Профиль и отчёты",
                "Личные профили, общие заказы и журнал действий, PDF, Word, CSV, JSON и отправка через настроенный SMTP.",
            ),
        ]:
            v.addWidget(label(title, "secondaryText"))
            v.addWidget(label(description, "muted"))
        self.about_layout.addWidget(features)
        security, v = card("Аккаунты и безопасность")
        v.addWidget(
            label(
                "В приложении один владелец. Только он управляет аккаунтами и подключениями. Обычные пользователи редактируют собственный профиль и работают с общими заказами студии. Исполнитель заказа виден всем.",
                "secondaryText",
            )
        )
        v.addWidget(
            label(
                "Пароли не хранятся открытым текстом. Минимум — восемь символов. Коды восстановления одноразовые, сеансы можно завершить. Секреты подключений шифруются и не включаются в исходный код.",
                "muted",
            )
        )
        self.about_layout.addWidget(security)
        architecture, v = card("Технологии и подключение")
        v.addWidget(
            label(
                "Python · PySide6 · PostgreSQL. Дополнительный веб-интерфейс — NiceGUI. Представление, сервисы и работа с базой разделены на модули.",
                "secondaryText",
            )
        )
        self.connection_label = label("", "muted")
        v.addWidget(self.connection_label)
        v.addWidget(
            button("Открыть настройки приложения", lambda: self.navigate(11), True)
        )
        self.about_layout.addWidget(architecture)
        team, v = card("Участники и назначение проекта")
        v.addWidget(
            label(
                "Нигматьянов Вильнур — интерфейс и пользовательские сценарии.\nНариман Айдын — структура программы, PostgreSQL, расчёты и интеграции.",
                "secondaryText",
            )
        )
        v.addWidget(
            label(
                "Распределение отражает ответственность участников. Проект подготовлен для учебной демонстрации и объяснения методов принятия решений.",
                "muted",
            )
        )
        self.about_layout.addWidget(team)
        limitations, v = card("Ограничения, которые важно понимать")
        v.addWidget(
            label(
                "Локальная ИИ-модель обучена на синтетических наблюдениях; качество на реальной студии не установлено. Выигрыши стратегий — учебные допущения. Рекомендации проверяет человек. Почта и внешний API требуют действующих реквизитов; принятие письма SMTP-сервером не гарантирует доставку.",
                "muted",
            )
        )
        self.about_layout.addWidget(limitations)
        self.about_layout.addStretch()
        self.update_connection_label()

    def update_connection_label(self):
        try:
            options = connection_options()
            if "conninfo" in options:
                from psycopg.conninfo import conninfo_to_dict

                options = conninfo_to_dict(options["conninfo"])
            self.connection_label.setText(
                f"Подключение: {options.get('host', '127.0.0.1')}:{options.get('port', 5432)} · "
                f"база {options.get('dbname', 'reload')} · пользователь {options.get('user', 'reload_app')}"
            )
        except Exception:
            self.connection_label.setText("Параметры подключения заданы при запуске.")

    def open_data(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(CONFIG_DIR)))

    def navigate(self, index):
        self.page_index = index
        for i, item in enumerate(self.nav):
            item.setChecked(i == index)
        title_style = "overviewTitle" if index == 0 else "title"
        if self.title.objectName() != title_style:
            self.title.setObjectName(title_style)
            self.title.style().unpolish(self.title)
            self.title.style().polish(self.title)
        self.title.setText(PAGES[index][0])
        self.subtitle.setText(self.date_line() if index == 0 else DESCRIPTIONS[index])
        if index in (4, 5):
            if self.expert is None:
                self.expert = ExpertWindow(session_token=self.session_token)
                self.expert.desktop_owner = self
                self.expert.setStyleSheet(self.styleSheet())
                self.expert.setWindowFlags(Qt.Widget)
                self.expert_layout.addWidget(self.expert)
                self.expert.header.hide()
                self.expert.statusBar().hide()
            elif not self.expert.threads:
                self.expert.load_projects()
            self.expert.tabs.tabBar().setVisible(index == 4)
            if index == 5:
                self.expert.tabs.setCurrentWidget(self.expert.ai_panel)
            else:
                self.expert.tabs.setCurrentWidget(self.expert.form_scroll)
            self.stack.setCurrentIndex(4)
        else:
            self.stack.setCurrentIndex(index)
        if index == 11 and not self.settings_panel.loaded:
            self.settings_panel.load()
        if index == 9:
            self.history_panel.refresh()
        if index == 10:
            self.reports_panel.load_sources()

    def update_order_actions(self, *_):
        order = self.by_id.get(self.selected_id())
        ready = bool(order) and not self.jobs.threads
        self.edit_button.setEnabled(ready)
        self.delete_button.setEnabled(ready)
        self.claim_button.setEnabled(
            ready and not order.get("assigned_to") and order["status"] != "Завершён"
        )

    def busy_changed(self, busy):
        for item in getattr(self, "global_buttons", []):
            item.setEnabled(not busy)
        self.update_order_actions()
        for frame in getattr(self, "board_cards", {}).values():
            frame.selector.setEnabled(not busy)
            if frame.claim_button:
                frame.claim_button.setEnabled(
                    not busy
                    and not frame.record.get("assigned_to")
                    and frame.record["status"] != "Завершён"
                )
        self.refresh_button.setText("Обновление…" if busy else "Обновить")
        if not self.loaded:
            self.loading_skeleton.setVisible(busy)
            self.due_table.setVisible(False)
        self.statusBar().showMessage(
            "Выполняется операция…"
            if busy
            else f"Рабочее пространство · {len(self.rows)} заказов"
        )

    def show_error(self, message):
        if not self.loaded:
            self.loading_skeleton.hide()
        self.statusBar().showMessage("Операция не выполнена")
        QMessageBox.warning(self, "RELOAD", message)

    def refresh(self):
        if self.jobs.threads:
            return
        self.jobs.run(fetch_all, self.set_rows)

    def set_rows(self, rows):
        self.rows = rows
        self.by_id = {p["id"]: p for p in rows}
        previous = self.service_filter.currentData()
        self.service_filter.blockSignals(True)
        self.service_filter.clear()
        self.service_filter.addItem("Все услуги", "")
        for service in sorted({p["service"] for p in rows}):
            self.service_filter.addItem(service, service)
        index = self.service_filter.findData(previous)
        self.service_filter.setCurrentIndex(index if index >= 0 else 0)
        self.service_filter.blockSignals(False)
        self.filter_orders()
        self.render_dashboard()
        self.render_board()
        self.render_analytics()
        self.strategy.set_projects(rows)
        self.update_connection_label()

    def filter_orders(self, *args):
        search = self.search.text().strip().casefold()
        state = self.status_filter.currentData()
        service = self.service_filter.currentData()
        due = self.due_filter.currentText()
        self.visible_rows = [
            p
            for p in self.rows
            if (
                not search
                or search
                in " ".join(
                    str(p[k]) for k in ("id", "name", "client", "service")
                ).casefold()
            )
            and (not state or p["status"] == state)
            and (not service or p["service"] == service)
            and (
                due == "Любой срок"
                or due == "Без срока"
                and p["deadline"] is None
                or due == "Просрочено"
                and deadline_state(p) == "Просрочено"
                or due == "До 7 дней"
                and deadline_state(p) == "До 7 дней"
            )
        ]
        selected = self.selected_id()
        column = self.table.currentColumn()
        self.table.setSortingEnabled(False)
        self.table.setCurrentCell(-1, -1)
        self.table.setRowCount(len(self.visible_rows))
        for row, p in enumerate(self.visible_rows):
            values = [
                p["id"],
                p["name"],
                p["client"],
                p["service"],
                p["status"],
                p["deadline"].strftime("%d.%m.%Y") if p["deadline"] else "—",
                money(p["budget"]),
            ]
            for col, value in enumerate(values):
                item = SortItem(str(value))
                item.setData(Qt.UserRole, p["id"])
                item.setToolTip(
                    str(value)
                    + (
                        (" · Исполнитель: " + p["assigned_name"])
                        if col == 4 and p.get("assigned_name")
                        else ""
                    )
                )
                if col == 0:
                    item.setData(Qt.UserRole + 1, p["id"])
                if col == 5:
                    item.setData(Qt.UserRole + 1, str(p["deadline"] or "9999-12-31"))
                if col == 6:
                    item.setData(Qt.UserRole + 1, p["budget"])
                self.table.setItem(row, col, item)
        self.table.setSortingEnabled(True)
        self.count_label.setText(
            f"Показано {len(self.visible_rows)} из {len(self.rows)}"
        )
        for row in range(self.table.rowCount()):
            key = self.table.item(row, 0).data(Qt.UserRole)
            item = SortItem("Действия")
            item.setData(Qt.UserRole, key)
            self.table.setItem(row, 7, item)
            if key == selected:
                self.table.setCurrentCell(row, column)
        self.orders_empty.setVisible(not self.visible_rows)
        self.table.setVisible(bool(self.visible_rows))
        self.update_order_actions()

    def render_dashboard(self):
        total = len(self.rows)
        budget = sum(p["budget"] for p in self.rows)
        active = sorted(
            (p for p in self.rows if p["status"] == "В работе"),
            key=lambda p: (p["deadline"] or date.max, p["id"]),
        )
        late = [p for p in self.rows if deadline_state(p) == "Просрочено"]
        risk = sum(p["budget"] for p in late)
        self.loaded = True
        self.loading_skeleton.hide()
        self.alert.setVisible(bool(late))
        self.alert_text.setText(
            f"Просрочено: {len(late)} · бюджет под риском {money(risk)}"
        )
        self.kpi_cards["total"].set_value(total)
        self.kpi_cards["active"].set_value(len(active))
        self.kpi_cards["late"].set_value(len(late))
        late_value = self.metrics["late"]
        if late_value.property("risk") != bool(late):
            late_value.setProperty("risk", bool(late))
            late_value.style().unpolish(late_value)
            late_value.style().polish(late_value)
        self.kpi_cards["budget"].set_value(budget, currency=True)
        self.due_rows = sorted(late, key=lambda p: (p["deadline"], p["id"]))[:6]
        self.due_table.setRowCount(len(self.due_rows))
        for row, record in enumerate(self.due_rows):
            for col, key in enumerate(
                [
                    "id",
                    "name",
                    "client",
                    "service",
                    "status",
                    "deadline",
                    "budget",
                    "id",
                ]
            ):
                item = QTableWidgetItem(str(record.get(key, "")))
                item.setData(Qt.UserRole, record["id"])
                self.due_table.setItem(row, col, item)
        self.due_table.setVisible(bool(late))
        self.attention_frame.setVisible(bool(late))
        self.due_table.setFixedHeight(48 + 56 * len(self.due_rows))
        counts = Counter(p["status"] for p in self.rows)
        self.overview_status.set_values(
            [(state, counts[state]) for state in STATUSES],
            status_note="Просроченных заказов нет" if total and not late else None,
        )
        future = sorted(
            [
                p
                for p in self.rows
                if p["deadline"]
                and p["deadline"] >= date.today()
                and p["status"] != "Завершён"
            ],
            key=lambda p: (p["deadline"], p["id"]),
        )[:3]
        self.timeline.set_rows(future)
        self.active_orders.set_rows(active)
        self.nav[1].count = total
        self.nav[1].update()

    def render_board(self):
        # A Windows combo popup must finish its activation before its parent is deleted.
        if QApplication.activePopupWidget() is not None:
            if not self._board_render_pending:
                self._board_render_pending = True
                QTimer.singleShot(40, self.retry_board_render)
            return
        clear(self.board_layout)
        columns = QWidget()
        columns.setObjectName("transparent")
        horizontal = QHBoxLayout(columns)
        horizontal.setContentsMargins(0, 0, 0, 0)
        horizontal.setSpacing(16)
        self.board_cards = {}
        for state in STATUSES:
            records = [p for p in self.rows if p["status"] == state]
            group = BoardColumn(state, self.move_order)
            vertical = QVBoxLayout(group)
            vertical.setContentsMargins(12, 16, 12, 16)
            vertical.setSpacing(12)
            heading = QHBoxLayout()
            heading.addWidget(StatusPill(state))
            heading.addStretch()
            heading.addWidget(label(str(len(records)), "muted"))
            vertical.addLayout(heading)
            vertical.addSpacing(4)
            for record in records:
                frame = BoardCard(
                    record,
                    self.open_order,
                    self.move_order,
                    claim_order=self.claim_order,
                )
                self.board_cards[record["id"]] = frame
                vertical.addWidget(frame)
            if not records:
                vertical.addWidget(label("Перетащите сюда заказ", "muted"))
            vertical.addStretch()
            horizontal.addWidget(group, 1)
        self.board_layout.addWidget(columns)
        self.board_layout.addStretch()

    def retry_board_render(self):
        self._board_render_pending = False
        self.render_board()

    def request_logout(self):
        if self.jobs.threads or (self.expert is not None and self.expert.threads):
            self.statusBar().showMessage("Дождитесь завершения операции перед выходом.")
            return
        if self.on_logout:
            self.on_logout()

    def render_analytics(self):
        counts = Counter(p["status"] for p in self.rows)
        self.status_chart.set_values([(s, counts[s]) for s in STATUSES])
        services = defaultdict(int)
        clients = defaultdict(lambda: [0, 0])
        for p in self.rows:
            services[p["service"]] += p["budget"]
            clients[p["client"]][0] += 1
            clients[p["client"]][1] += p["budget"]
        self.service_chart.set_values(
            sorted(services.items(), key=lambda item: item[1], reverse=True), True
        )
        self.client_table.setRowCount(len(clients))
        for row, (name, (count, budget)) in enumerate(
            sorted(clients.items(), key=lambda item: item[1][1], reverse=True)
        ):
            for col, v in enumerate([name, str(count), money(budget)]):
                item = QTableWidgetItem(v)
                if col:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.client_table.setItem(row, col, item)

    @staticmethod
    def date_line():
        days = [
            "Понедельник",
            "Вторник",
            "Среда",
            "Четверг",
            "Пятница",
            "Суббота",
            "Воскресенье",
        ]
        months = [
            "января",
            "февраля",
            "марта",
            "апреля",
            "мая",
            "июня",
            "июля",
            "августа",
            "сентября",
            "октября",
            "ноября",
            "декабря",
        ]
        today = date.today()
        return f"{days[today.weekday()]}, {today.day} {months[today.month - 1]}"

    def orders_view(self, state="", due="Любой срок"):
        self.search.clear()
        self.status_filter.setCurrentIndex(max(0, self.status_filter.findData(state)))
        self.service_filter.setCurrentIndex(0)
        self.due_filter.setCurrentText(due)
        self.navigate(1)

    def focus_search(self):
        self.navigate(1)
        self.search.setFocus()
        self.search.selectAll()

    def table_action(self, row, col):
        if col == 7:
            self.table_menu(
                self.table.visualItemRect(self.table.item(row, col)).center()
            )

    def table_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        menu = QMenu(self)
        order = self.by_id.get(self.selected_id(), {})
        claim = menu.addAction("Взять в работу", self.claim_selected)
        claim.setEnabled(
            bool(order)
            and not order.get("assigned_to")
            and order["status"] != "Завершён"
        )
        menu.addAction(icon("pencil"), "Изменить заказ", self.edit_selected)
        menu.addAction(icon("trash-2", "danger"), "Удалить заказ", self.delete_selected)
        menu.exec(self.table.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "kpi_grid"):
            return
        compact = self.width() < 1100
        self.sidebar.setFixedWidth(76 if compact else 214)
        self.brand_word.setVisible(not compact)
        self.brand_note.setVisible(not compact)
        self.profile.setVisible(not compact)
        self.account_button.setVisible(not compact)
        for heading in self.group_labels:
            heading.setVisible(not compact)
        for item in self.nav:
            item.set_compact(compact)
        narrow = self.width() < 930
        if narrow != getattr(self, "_narrow_dashboard", None):
            self._narrow_dashboard = narrow
            for panel in (
                self.summary,
                self.overview_status,
                self.active_orders,
                self.timeline,
            ):
                self.overview_grid.removeWidget(panel)
            self.overview_grid.setColumnStretch(1, 0 if narrow else 1)
            if narrow:
                self.overview_grid.addWidget(self.summary, 0, 0)
                self.overview_grid.addWidget(self.overview_status, 1, 0)
                self.overview_grid.addWidget(self.timeline, 2, 0)
                self.overview_grid.addWidget(self.active_orders, 3, 0)
            else:
                self.overview_grid.addWidget(self.summary, 0, 0)
                self.overview_grid.addWidget(self.overview_status, 0, 1)
                self.overview_grid.addWidget(self.active_orders, 1, 0)
                self.overview_grid.addWidget(self.timeline, 1, 1)
        self.command_button.setVisible(not compact)

    def selected_id(self):
        row = self.table.currentRow()
        return (
            self.table.item(row, 0).data(Qt.UserRole)
            if row >= 0 and self.table.item(row, 0)
            else None
        )

    def new_order(self):
        if self.jobs.threads:
            return
        self.editor = ProjectDialog(self)
        self.editor.open()

    def open_order(self, key):
        if self.jobs.threads:
            return
        record = self.by_id.get(key)
        if record:
            self.editor = ProjectDialog(self, record)
            self.editor.open()

    def open_due(self, row, col):
        if row < len(self.due_rows):
            self.open_order(self.due_rows[row]["id"])

    def edit_selected(self):
        key = self.selected_id()
        if key is None:
            self.show_error("Выберите строку заказа.")
            return
        self.open_order(key)

    def save_order(self, data, existing, dialog=None):
        def operation():
            return save_project(project_data(data), existing)

        def saved(key):
            self.last_saved_id = key
            if dialog:
                dialog.saving = False
                dialog.accept()
            self.jobs.run(
                fetch_all,
                self.set_rows,
                lambda message: self.show_error(
                    "Заказ сохранён, но список не обновился. Нажмите F5. " + message
                ),
            )

        def failed(message):
            if dialog:
                dialog.failed(message)
            else:
                self.render_board()
                self.show_error(message)

        self.jobs.run(operation, saved, failed)

    def claim_selected(self):
        key = self.selected_id()
        if key is None:
            self.show_error("Выберите строку заказа.")
            return
        self.claim_order(key)

    def claim_order(self, key):
        if self.jobs.threads:
            return

        def saved(_):
            self.jobs.run(fetch_all, self.set_rows)

        def failed(message):
            self.show_error(message)
            self.refresh()

        self.jobs.run(lambda: claim_project(key), saved, failed)

    def sync_orders(self):
        if (
            not self.isVisible()
            or self.jobs.threads
            or self.page_index not in (0, 1, 2, 3)
            or self.editor
            and self.editor.isVisible()
            or self.expert is not None
            and self.expert.threads
            or QApplication.activePopupWidget() is not None
            or QApplication.activeModalWidget() is not None
        ):
            return

        def received(rows):
            if (
                rows == self.rows
                or self.editor
                and self.editor.isVisible()
                or QApplication.activePopupWidget() is not None
            ):
                return
            selected = self.selected_id()
            position = self.table.verticalScrollBar().value()
            board_position = self.board.verticalScrollBar().value()
            self.set_rows(rows)
            if selected is not None:
                for row in range(self.table.rowCount()):
                    if self.table.item(row, 0).data(Qt.UserRole) == selected:
                        self.table.selectRow(row)
                        break
            self.table.verticalScrollBar().setValue(position)
            self.board.verticalScrollBar().setValue(board_position)

        self.jobs.run(
            fetch_all,
            received,
            lambda _: self.statusBar().showMessage(
                "Не удалось обновить общие заказы. Повторите с помощью F5."
            ),
        )

    def move_order(self, key, state):
        if self.jobs.threads:
            self.statusBar().showMessage("Предыдущее изменение ещё сохраняется.")
            return
        existing = self.by_id.get(key)
        if not existing:
            return
        if state == existing["status"] or state not in STATUSES:
            return
        # Leave QComboBox's native activation/popup event before disabling or rebuilding it.
        QTimer.singleShot(0, lambda: self.commit_move(key, state))

    def commit_move(self, key, state):
        if self.jobs.threads:
            return
        existing = self.by_id.get(key)
        if existing and existing["status"] != state:
            self.save_order({**existing, "status": state}, existing)

    def delete_selected(self):
        existing = self.by_id.get(self.selected_id())
        if not existing:
            self.show_error("Выберите строку заказа.")
            return
        if (
            QMessageBox.question(
                self,
                "Удалить заказ",
                f"Удалить «{existing['name']}»? Сохранённые снимки экспертных оценок останутся в истории.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return

        def done(_):
            self.jobs.run(
                fetch_all,
                self.set_rows,
                lambda message: self.show_error(
                    "Заказ удалён. Нажмите F5 для обновления списка. " + message
                ),
            )

        self.jobs.run(lambda: delete_project(existing), done)

    def export_file(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Экспорт отфильтрованных заказов",
            "reload_projects.csv",
            "CSV (*.csv)",
        )
        if path:
            try:
                Path(path).write_bytes(export_csv(self.visible_rows))
                self.statusBar().showMessage(
                    f"Экспортировано заказов: {len(self.visible_rows)}"
                )
            except OSError as error:
                self.show_error(str(error))

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Импорт CSV RELOAD", "", "CSV (*.csv)"
        )
        if not path:
            return

        def operation():
            if Path(path).stat().st_size > 10_000_000:
                raise ValueError("Выберите CSV размером до 10 МБ.")
            return import_csv(Path(path).read_bytes())

        def done(count):
            self.jobs.run(fetch_all, self.set_rows)
            QMessageBox.information(
                self,
                "Импорт",
                f"Добавлено заказов: {count}."
                if count
                else "Этот набор уже был импортирован; дубликаты не созданы.",
            )

        self.jobs.run(operation, done)

    def closeEvent(self, event):
        if self.jobs.threads or (self.expert is not None and self.expert.threads):
            self.statusBar().showMessage("Дождитесь завершения текущей операции.")
            event.ignore()
        elif self.editor and self.editor.saving:
            event.ignore()
        else:
            self.sync_timer.stop()
            event.accept()


def open_desktop_window(initial_page=0):
    QLocale.setDefault(QLocale(QLocale.Russian, QLocale.Kazakhstan))
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("RELOAD")
    app.setOrganizationName("RELOAD")
    from .session import SessionController

    app.reload_controller = SessionController(app, initial_page)
    app.reload_controller.show_login()
    if sys.platform == "win32" and Path(sys.argv[0]).suffix.lower() == ".exe":
        import ctypes

        handle = ctypes.windll.kernel32.GetConsoleWindow()
        if handle:
            ctypes.windll.user32.ShowWindow(handle, 0)
    return app.exec()
