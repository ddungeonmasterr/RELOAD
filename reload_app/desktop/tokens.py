"""RELOAD presentation tokens. Qt/QSS equivalent of a single CSS variable sheet."""

from pathlib import Path
import os

ASSETS = Path(__file__).with_name("assets")
BASE_COLORS = {
    "bg_base": "#101212",
    "bg_sidebar": "#131515",
    "surface_1": "#161919",
    "surface_2": "#1E2221",
    "surface_3": "#292F2C",
    "border_subtle": "#2C322E",
    "border_strong": "#505952",
    "text_primary": "#F4F6F4",
    "text_secondary": "#C8D0CB",
    "text_muted": "#ADB8B2",
    "accent": "#C9F46B",
    "accent_hover": "#D1F781",
    "on_accent": "#141916",
    "accent_soft": "#252F1B",
    "danger": "#FFA5AD",
    "warning": "#C4ABE9",
    "info": "#91C8FC",
    "success": "#7CDBB5",
    "neutral": "#B0BBB5",
    "planned": "#C4CAC6",
    "danger_soft": "#3B2A2D",
    "warning_soft": "#342B3E",
    "info_soft": "#22303B",
    "success_soft": "#253830",
    "neutral_soft": "#2A302C",
    "planned_soft": "#2A302C",
    "budget_bg": "#161919",
    "budget_ink": "#F4F6F4",
    "budget_bar": "#91C8FC",
    "workload_bg": "#1A2119",
    "date_bg": "#252F1B",
    "date_soon_bg": "#252F1B",
    "shadow": "rgba(0,0,0,32)",
    "highlight": "rgba(255,255,255,8)",
    "transparent": "transparent",
}
THEME_NAMES = {"lime": "Лайм", "ice": "Лёд", "lilac": "Сирень"}
THEMES = {
    "lime": {},
    "ice": {
        "bg_base": "#10161C",
        "bg_sidebar": "#131B23",
        "surface_1": "#17202A",
        "surface_2": "#1E2A35",
        "surface_3": "#283641",
        "border_subtle": "#2D3B49",
        "border_strong": "#495D70",
        "accent": "#9EDCFC",
        "accent_hover": "#B4E4FD",
        "accent_soft": "#213641",
        "workload_bg": "#1E2F3C",
        "planned": "#C7D8E8",
        "planned_soft": "#263746",
        "neutral": "#B8CFE2",
        "neutral_soft": "#233441",
        "info": "#9EDCFC",
        "info_soft": "#1C4159",
        "warning": "#C9BCFF",
        "warning_soft": "#343452",
        "success": "#73E1D3",
        "success_soft": "#183E42",
        "danger": "#FFABBE",
        "danger_soft": "#462B39",
        "budget_bar": "#9EDCFC",
    },
    "lilac": {
        "bg_base": "#17131C",
        "bg_sidebar": "#1B1721",
        "surface_1": "#211A28",
        "surface_2": "#2A2232",
        "surface_3": "#362B40",
        "border_subtle": "#3C3045",
        "border_strong": "#5C4B69",
        "accent": "#DFBDFF",
        "accent_hover": "#E8D1FF",
        "accent_soft": "#362644",
        "workload_bg": "#30233C",
        "planned": "#DECEE9",
        "planned_soft": "#392D45",
        "neutral": "#CDBFD8",
        "neutral_soft": "#352B40",
        "info": "#C0C4FF",
        "info_soft": "#333257",
        "warning": "#EDB9FF",
        "warning_soft": "#492957",
        "success": "#95E1D2",
        "success_soft": "#203C40",
        "danger": "#FFA8C5",
        "danger_soft": "#492639",
        "budget_bar": "#DFBDFF",
    },
}
COLORS = BASE_COLORS.copy()


def set_theme(name):
    COLORS.update(BASE_COLORS)
    COLORS.update(THEMES.get(name, THEMES["lime"]))


def theme_settings():
    from PySide6.QtCore import QSettings

    return QSettings("RELOAD", "RELOAD")


def saved_theme():
    name = theme_settings().value("appearance/theme", "lime", type=str)
    return name if name in THEMES else "lime"


SPACING = (4, 8, 12, 16, 24, 32, 48)
RADIUS = {"control": 8, "small": 12, "card": 16}
TYPE = {"page": 28, "section": 18, "body": 14, "caption": 12, "metric": 32}
FAMILY = "Manrope"


def reduced_motion():
    if os.getenv("RELOAD_REDUCED_MOTION", "").lower() in ("1", "true", "yes"):
        return True
    import sys

    if sys.platform == "win32":
        import ctypes

        enabled = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(
            0x1042, 0, ctypes.byref(enabled), 0
        ):
            return not bool(enabled.value)
    return False


REDUCED_MOTION = reduced_motion()


def install_font():
    from PySide6.QtGui import QFontDatabase, QFont
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if not app:
        return
    if not app.property("reloadFontLoaded"):
        for file in sorted(ASSETS.glob("Manrope-*.ttf")):
            QFontDatabase.addApplicationFont(str(file))
        app.setProperty("reloadFontLoaded", True)
    app_font = QFont(FAMILY, 10)
    app_font.setFeature(QFont.Tag.fromString("tnum"), 1)
    app.setFont(app_font)


def stylesheet():
    c = COLORS
    sheet = """
QWidget {background:@bg_base;color:@text_primary;font-family:Manrope,"Segoe UI";font-size:14px;selection-background-color:@accent_soft;selection-color:@text_primary}
QWidget#pageContent,QWidget#canvas,QWidget#transparent,QWidget#sidebarFooter {background:transparent}
QLabel {background:transparent;border:0}
QLabel#muted,QLabel#caption {color:@text_muted;font-size:12px;font-weight:500}
QLabel#secondaryText {color:@text_secondary}
QLabel#section {font-size:18px;font-weight:600}
QLabel#title {font-size:28px;font-weight:600}
QLabel#metric {font-size:32px;font-weight:700;color:@text_primary}
QLabel#brand {font-size:20px;font-weight:800}
QLabel#brandMark {background:@accent_soft;border-radius:9px}
QLabel#avatar {background:@accent_soft;color:@accent;font-size:12px;font-weight:600}
QLabel#dangerText {color:@danger;font-size:12px}
QFrame#authAside {background:@bg_sidebar;border-right:1px solid @border_subtle}
QLabel#authTitle {font-size:38px;font-weight:600;line-height:1.15}
QLabel#authBody {font-size:16px;color:@text_secondary}
QScrollArea#navigationScroll {background:transparent;border:0}
QFrame#sidebar {background:@bg_sidebar;border-right:1px solid @border_subtle}
QFrame#card {background:@surface_1;border:1px solid @border_subtle;border-radius:16px}
QFrame#flatCard {background:@surface_1;border:1px solid @border_subtle;border-radius:16px}
QFrame#boardColumn {background:@surface_1;border:1px solid @border_subtle;border-radius:16px}
QFrame#orderCard {background:@surface_2;border:1px solid @border_subtle;border-radius:12px}
QFrame#orderCard:focus {border-color:@accent}
QFrame#orderCard:hover {background:@surface_3;border-color:@border_strong}
QFrame#alert {background:@danger_soft;border:1px solid @border_subtle;border-radius:12px}
QFrame#skeleton {background:@surface_2;border-radius:8px}
QPushButton {background:@surface_2;color:@text_primary;border:1px solid @border_strong;border-radius:8px;padding:8px 14px;min-height:22px;font-weight:600}
QPushButton:hover {background:@surface_3;border-color:@text_muted}
QPushButton:pressed {background:@bg_sidebar;color:@text_primary}
QPushButton#appearanceTrigger {background:@surface_1;border-color:@border_strong;padding-left:10px;padding-right:25px}
QPushButton#appearanceTrigger:hover,QPushButton#appearanceTrigger:open {background:@surface_2;border-color:@accent}
QPushButton#appearanceTrigger::menu-indicator {subcontrol-origin:padding;subcontrol-position:right center;right:9px;width:12px;height:12px}
QPushButton#primary {background:@accent;color:@on_accent;border:1px solid @accent}
QPushButton#primary:hover {background:@accent_hover;border-color:@accent_hover}
QPushButton#primary:pressed {background:@accent;color:@on_accent;border-color:@on_accent}
QPushButton#ghost {background:transparent;border:1px solid transparent;color:@text_secondary}
QPushButton#ghost:hover {background:@surface_2;color:@text_primary}
QPushButton#danger {background:@danger_soft;color:@danger;border:1px solid @border_subtle}
QPushButton#danger:hover {border-color:@danger}
QPushButton:focus {border-color:@accent}
QPushButton#primary:focus {border:1px solid @on_accent}
QPushButton#ghost:focus,QPushButton#secondary:focus,QPushButton#appearanceTrigger:focus,QPushButton#danger:focus {border-color:@accent}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QDateEdit:focus,QPlainTextEdit:focus,QCheckBox:focus {border:2px solid @accent}
QPushButton:disabled,QPushButton#primary:disabled,QPushButton#ghost:disabled,QPushButton#danger:disabled {background:@surface_1;color:@text_muted;border-color:@border_subtle}
QPushButton#nav {min-height:20px;background:transparent;color:@text_secondary;border:0;border-left:3px solid transparent;border-radius:8px;text-align:left;padding:8px 10px;font-size:13px;font-weight:500}
QPushButton#nav:hover {background:@surface_2;color:@text_primary}
QPushButton#nav:checked {background:@accent_soft;color:@accent;border:1px solid @border_strong}
QPushButton#nav:focus {border-top:1px solid @accent;border-bottom:1px solid @accent;border-right:1px solid @accent}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QDateEdit,QPlainTextEdit {background:@surface_1;border:1px solid @border_strong;border-radius:8px;padding:8px;min-height:22px;selection-background-color:@accent_soft}
QLineEdit:disabled,QComboBox:disabled,QCheckBox:disabled {color:@text_muted;background:@bg_base}
QLineEdit[invalid="true"],QComboBox[invalid="true"] {border-color:@danger}
QComboBox::drop-down {border:0;width:24px}
ChoiceBox::down-arrow,StatusBox::down-arrow {image:none;width:0px;height:0px}
ChoiceBox:hover,StatusBox:hover {border-color:@text_muted}
ChoiceBox:focus,StatusBox:focus {border:1px solid @accent}
QComboBox QAbstractItemView {background:@surface_2;color:@text_primary;selection-background-color:@surface_3;padding:8px;border:1px solid @border_strong}
QPlainTextEdit {padding:16px;line-height:20px}
QTableWidget {background:@surface_1;alternate-background-color:@surface_1;border:0;border-radius:12px;selection-background-color:@surface_3;selection-color:@text_primary;outline:none}
QTableWidget::item {padding:8px 12px;border:0;border-bottom:1px solid @border_subtle}
QTableWidget::item:hover {background:@surface_2}
QTableWidget::item:focus {border:1px solid @accent}
QHeaderView::section {background:@surface_2;color:@text_muted;border:0;border-bottom:1px solid @border_subtle;padding:12px 16px;font-size:12px;font-weight:500;text-align:left}
QTableCornerButton::section {background:@surface_2;border:0}
QTabWidget::pane {background:transparent;border:0;padding:0}
QTabBar::tab {background:transparent;color:@text_secondary;padding:12px 16px;border:0;border-bottom:2px solid transparent;font-weight:500}
QTabBar::tab:selected {color:@text_primary;border-bottom:2px solid @accent}
QTabBar::tab:hover {background:@surface_2}
QTabBar::tab:focus {border:1px solid @accent}
QScrollArea {border:0;background:transparent}
QScrollBar:vertical {background:transparent;width:6px;margin:0}
QScrollBar:horizontal {background:transparent;height:6px;margin:0}
QScrollBar::handle {background:@surface_3;min-height:24px;min-width:24px;border-radius:3px}
QScrollBar::handle:hover {background:@text_muted}
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
QGroupBox {border:1px solid @border_subtle;border-radius:16px;margin-top:24px;padding:16px;background:@surface_1;font-weight:600}
QGroupBox::title {subcontrol-origin:margin;left:16px;padding:0 8px;color:@text_secondary}
QStatusBar {background:@bg_base;color:@text_muted;border-top:1px solid @border_subtle;font-size:12px}
QToolTip {background:@surface_3;color:@text_primary;border:1px solid @border_strong;padding:8px;border-radius:8px}
QMenu {background:@surface_2;border:1px solid @border_strong;border-radius:8px;padding:6px}
QMenu::item {padding:8px 20px;border-radius:4px}
QMenu::item:selected {background:@surface_3}
QMenu#appearanceMenu {background:@surface_1;border:1px solid @border_strong;border-radius:11px;padding:6px}
QMenu#appearanceMenu::item {min-height:40px;padding:0 35px 0 54px;border-radius:7px;color:@text_primary}
QMenu#appearanceMenu::item:checked {background:@accent_soft}
QMenu#appearanceMenu::item:selected {background:@surface_3}
QMenu#appearanceMenu::indicator {width:0px;height:0px}
QProgressBar {background:@surface_2;border:1px solid @border_subtle;border-radius:8px;text-align:center;min-height:28px;color:@text_primary}
QProgressBar::chunk {background:@info_soft;border-radius:8px}
QCheckBox {background:transparent;spacing:8px;padding:6px;border:2px solid transparent;border-radius:8px}
QCheckBox::indicator {width:16px;height:16px;border:1px solid @text_muted;border-radius:4px;background:@surface_2}
QCheckBox::indicator:checked {background:@accent;border-color:@accent}
QSplitter::handle {background:@border_subtle;width:1px}
QLabel#overviewTitle {font-size:44px;font-weight:700}
QFrame#summaryBand {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 @surface_1,stop:0.7 @workload_bg,stop:1 @surface_1);border:1px solid @border_subtle;border-radius:14px}
QFrame#overviewStatus {background:@surface_1;border:1px solid @border_subtle;border-radius:14px}
QFrame#overviewRule {background:@border_subtle;min-height:1px;max-height:1px;border:0}
QFrame#overviewTableHead {background:@bg_sidebar;border-bottom:1px solid @border_subtle}
QFrame#overviewTableRow {background:transparent;border-bottom:1px solid @border_subtle}
QPushButton#overviewOrder {background:transparent;padding:0;text-align:left;border:0;min-height:20px}
QPushButton#overviewOrder:hover {color:@accent}
QPushButton#overviewOrder:focus {border:1px solid @accent}
QLabel#overviewStatusDot {background:transparent}
QFrame#overviewMetric {background:transparent;border:1px solid transparent;border-radius:12px}
QFrame#overviewMetric:hover {background:@surface_3}
QFrame#overviewBudget {background:transparent;border:1px solid transparent;border-radius:12px}
QFrame#overviewBudget:hover {border-color:@border_strong}
QFrame#overviewMetric:focus,QFrame#overviewBudget:focus {border-color:@accent}
QLabel#overviewMetricValue,QLabel#overviewActiveValue,QLabel#overviewLateValue {font-size:25px;font-weight:700}
QLabel#overviewActiveValue {color:@accent}
QLabel#overviewLateValue[risk="true"] {color:@danger}
QLabel#overviewBudgetValue {font-size:46px;font-weight:700}
QLabel#overviewBudgetValue {color:@budget_ink}
QPushButton#overviewDeadline {background:transparent;border:1px solid transparent;border-top-color:@border_subtle;border-radius:0;padding:0;min-height:56px}
QPushButton#overviewDeadline:hover {background:@surface_2}
QPushButton#overviewDeadline:focus {border-color:@accent;border-radius:7px}
QLabel#overviewDate,QLabel#overviewSoon {font-size:12px;font-weight:700;color:@accent;background:@accent_soft;border-radius:6px}

QLabel#deadlineName {font-size:14px;font-weight:700}
QLabel#overviewHealth {color:@success;font-size:13px;font-weight:600}
QLabel#statusPill {border-radius:8px;padding:0 10px 0 27px;font-size:12px;font-weight:600}
QLabel#boardDeadline {font-size:12px;color:@text_muted}
QLabel#statusPill[tone="planned"] {color:@planned;background:@planned_soft}
QLabel#statusPill[tone="info"] {color:@info;background:@info_soft}
QLabel#statusPill[tone="neutral"] {color:@neutral;background:@neutral_soft}
QLabel#statusPill[tone="warning"] {color:@warning;background:@warning_soft}
QLabel#statusPill[tone="success"] {color:@success;background:@success_soft}
QLabel#statusPill[tone="danger"] {color:@danger;background:@danger_soft}
QLabel#boardDeadline[tone="warning"] {color:@warning}
QLabel#boardDeadline[tone="success"] {color:@success}
QLabel#boardDeadline[tone="danger"] {color:@danger}
QCalendarWidget QWidget {background:@surface_2;color:@text_primary}
QCalendarWidget QAbstractItemView {background:@surface_2;alternate-background-color:@workload_bg;color:@text_primary;selection-background-color:@accent;selection-color:@on_accent;outline:0}
QCalendarWidget QToolButton {background:@surface_2;color:@text_primary;border:0;border-radius:7px;padding:4px 6px}
QCalendarWidget QToolButton:hover {background:@surface_3}
QCalendarWidget QToolButton:focus {border:1px solid @accent}
QCalendarWidget QSpinBox {background:@surface_1;color:@text_primary;border:1px solid @border_strong;padding:3px}

"""
    for key in sorted(c, key=len, reverse=True):
        sheet = sheet.replace("@" + key, c[key])
    return sheet
