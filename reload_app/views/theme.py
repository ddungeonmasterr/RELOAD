"""Shared web presentation: local fonts/icons, tokens and authenticated shell."""

from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote
from nicegui import ui

ASSETS = Path(__file__).resolve().parents[1] / "desktop/assets"
WEB_ASSETS = Path(__file__).resolve().parents[1] / "web/assets"
STYLE = (Path(__file__).with_name("web.css")).read_text(encoding="utf-8")
APPEARANCE_SCRIPT = '<script src="/assets/ui/appearance.js"></script>'
NAVIGATION = {
    "/": ("Обзор", "panels-top-left"),
    "/projects": ("Заказы", "folder-open"),
    "/board": ("Доска заказов", "columns-3"),
    "/analytics": ("Аналитика", "chart-no-axes-combined"),
    "/experts": ("Экспертная оценка", "users-round"),
    "/ai": ("ИИ-аналитик", "sparkles"),
    "/strategy": ("Стратегии", "git-branch"),
    "/history": ("История", "clock-3"),
    "/reports": ("Отчёты", "download"),
    "/settings": ("Настройки", "list-filter"),
    "/about": ("О приложении", "info"),
    "/profile": ("Профиль", "users-round"),
}
STATE_TONES = {
    "Планируется": "planned",
    "В работе": "info",
    "На проверке": "warning",
    "Завершён": "success",
}
STATE_COLORS = {
    "Планируется": "#C4CAC6",
    "В работе": "#91C8FC",
    "На проверке": "#C4ABE9",
    "Завершён": "#7CDBB5",
}


def icon_svg(name):
    path = ASSETS / "icons" / f"{name}.svg"
    if not path.exists():
        path = ASSETS / "icons/circle-help.svg"
    return path.read_text()


def icon(name):
    return ui.html(
        '<span class="reload-icon">' + icon_svg(name) + "</span>", sanitize=False
    )


def brand_html(target):
    return (
        f'<a href="{escape(target, quote=True)}" class="reload-brand">'
        '<span class="brand-mark" aria-hidden="true"></span>'
        '<span><strong>RELOAD</strong><small>Дизайн-студия</small></span></a>'
    )


def appearance():
    options = "".join(
        f'<label class="reload-swatch swatch-{value}">'
        f'<input type="radio" name="reload-theme" value="{value}"'
        f'{" checked" if value == "lime" else ""}>'
        '<span class="swatch-preview" aria-hidden="true"><i></i><i></i></span>'
        f'<span class="swatch-name">{label}'
        f'<span class="reload-icon" aria-hidden="true">{icon_svg("check")}</span>'
        '</span></label>'
        for value, label in (("lime", "Лайм"), ("ice", "Лёд"), ("lilac", "Сирень"))
    )
    ui.html(
        '<button type="button" class="reload-theme-button" popovertarget="reload-appearance">'
        '<span class="theme-dot" aria-hidden="true"></span>Оформление</button>'
        '<section id="reload-appearance" class="reload-appearance" popover '
        'aria-labelledby="reload-appearance-title"><div class="appearance-head">'
        '<h2 id="reload-appearance-title">Цветовая схема</h2>'
        '<button type="button" class="appearance-close" aria-label="Закрыть" '
        'popovertarget="reload-appearance" popovertargetaction="hide">'
        f'<span class="reload-icon" aria-hidden="true">{icon_svg("x")}</span></button></div>'
        '<p>Выбор сохраняется в этом браузере.</p>'
        f'<fieldset class="reload-swatches" aria-label="Цветовая схема">{options}</fieldset>'
        '</section>',
        sanitize=False,
    )


def status_html(text):
    tone, glyph = {
        "Планируется": ("planned", "circle-dashed"),
        "В работе": ("info", "clock-3"),
        "На проверке": ("warning", "circle-dashed"),
        "Завершён": ("success", "circle-check"),
        "Просрочено": ("danger", "triangle-alert"),
        "До 7 дней": ("warning", "clock-3"),
    }.get(text, ("neutral", "circle-dashed"))
    return f'<span class="status-pill status-{tone}"><span class="reload-icon">{icon_svg(glyph)}</span>{escape(text)}</span>'


def shell(path, title, description):
    request = ui.context.client.request
    user = request.state.user
    ui.context.client.reload_token = request.cookies.get("reload_session", "")
    ui.context.client.reload_user = user
    ui.add_head_html(APPEARANCE_SCRIPT)
    ui.add_css(STYLE)
    drawer = (
        ui.left_drawer(value=False, bordered=True, top_corner=True)
        .props("show-if-above breakpoint=930 width=214")
        .classes("reload-navigation")
    )
    with drawer:
        with ui.element("nav").classes("reload-nav w-full"):
            ui.html(brand_html("/"), sanitize=False)
            for group, urls in [
                ("РАБОТА", ["/", "/projects", "/board"]),
                ("АНАЛИЗ", ["/analytics", "/experts", "/ai", "/strategy"]),
                (
                    "СИСТЕМА",
                    ["/profile", "/history", "/reports", "/settings", "/about"],
                ),
            ]:
                ui.label(group).classes("nav-group")
                for url in urls:
                    name, glyph = NAVIGATION[url]
                    with (
                        ui.link(target=url)
                        .classes(
                            "reload-link " + ("reload-active" if url == path else "")
                        )
                        .props("aria-current=page" if url == path else "")
                    ):
                        icon(glyph)
                        ui.label(name)
                        if url == "/projects":
                            ui.label(str(user.get("project_count", 0))).classes(
                                "nav-count"
                            )
            ui.space()
            initials = "".join(x[0] for x in user["name"].split()[:2]).upper()
            ui.html(
                f'<a href="/profile" class="reload-profile"><span class="avatar">{escape(initials)}</span><span class="profile-copy"><strong title="{escape(user["name"], quote=True)}">{escape(user["name"])}</strong><small>{escape(user["role"])}</small></span></a>',
                sanitize=False,
            )
    overview = path == "/"
    with ui.header().classes("reload-topbar"):
        ui_button(icon="menu", on_click=lambda: drawer.run_method("toggle")).props(
            'flat round aria-label="Открыть меню"'
        ).classes("reload-menu")
        ui.html(
            '<div class="top-location"><span>Рабочее пространство</span>'
            f'<span class="reload-icon" aria-hidden="true">{icon_svg("chevron-right")}</span>'
            f'<strong>{escape(NAVIGATION[path][0])}</strong></div>',
            sanitize=False,
        )
        ui.space()
        search = (
            ui.input(placeholder="Поиск заказов")
            .props('dense outlined aria-label="Поиск заказов"')
            .classes("reload-search")
        )
        with search.add_slot("prepend"):
            icon("search")
        search.on(
            "keydown.enter",
            lambda: ui.navigate.to("/projects?q=" + quote(search.value or "")),
        )
        ui_button(icon="refresh", on_click=ui.navigate.reload).props(
            'flat round aria-label="Обновить страницу"'
        ).classes("reload-refresh").tooltip("Обновить")
        appearance()
        if not overview:
            new_order_button()
    ui.context.client.content.classes("reload-app")
    with ui.element("header").classes("reload-page-heading"):
        with ui.element("div"):
            ui.label(title).classes("reload-heading").props("role=heading aria-level=1")
            ui.label(description).classes("reload-muted text-sm")
        if overview:
            new_order_button()


def new_order_button():
    return (
        ui_button(
            "Новый заказ",
            icon="add",
            on_click=lambda: ui.navigate.to("/projects?new=1"),
        ).props("unelevated no-caps text-color=black").classes("reload-new-order")
    )


def date_field(label, value=None):
    """Display a localized date while preserving ISO values for the services."""
    with ui.element("div").classes("reload-date-field"):
        ui.label(label).classes("reload-date-label")
        trigger = (
            ui.button(icon="img:/assets/icons/calendar.svg")
            .props('outline no-caps aria-haspopup="dialog"')
            .classes("reload-date-trigger")
        )
        with trigger:
            with (
                ui.menu()
                .props(
                    'anchor="bottom left" self="top left" :offset="[0,8]" '
                    'role="dialog" aria-label="Календарь"'
                )
                .classes("reload-calendar") as menu
            ):
                picker = ui.date(value).props("minimal flat first-day-of-week=1 text-color=black")

                def choose(value):
                    picker.set_value(value)
                    update_label(value)
                    menu.close()

                with ui.row().classes("reload-calendar-actions"):
                    ui_button("Очистить", on_click=lambda: choose(None)).props(
                        "flat no-caps"
                    )
                    ui_button(
                        "Сегодня", on_click=lambda: choose(date.today().isoformat())
                    ).props("flat no-caps color=primary")

    def update_label(value):
        formatted = (
            date.fromisoformat(value).strftime("%d.%m.%Y") if value else "Выбрать дату"
        )
        trigger.set_text(formatted)
        trigger.props(f'aria-label="{label}: {formatted}"')

    def picked(event):
        update_label(event.value)
        menu.close()

    picker.on_value_change(picked)
    update_label(value)
    return picker


def badge(text, color=None):
    return ui.html(status_html(text), sanitize=False)


def column(key, label, *, numeric=False, sortable=True):
    return dict(
        name=key,
        label=label,
        field=key,
        align="right" if numeric else "left",
        sortable=sortable,
    )


def table(columns, rows, *, page_size=10, clickable=False):
    grid = (
        ui.table(columns=columns, rows=rows, pagination=page_size, row_key="id")
        .props(
            'flat bordered no-data-label="Нет данных по выбранным условиям" rows-per-page-label="Строк на странице"'
        )
        .classes("w-full " + ("reload-table" if clickable else "reload-compact"))
    )
    return grid


def section(title, description=""):
    ui.label(title).classes("reload-section")
    if description:
        ui.label(description).classes("reload-muted text-sm")


def notify_error(error):
    import logging
    import psycopg

    if isinstance(error, psycopg.Error):
        logging.warning("Database operation failed: %s", type(error).__name__)
        message = "Не удалось сохранить или загрузить данные. Проверьте подключение и повторите."
    else:
        message = (
            str(error)
            if isinstance(error, ValueError)
            else "Операция не выполнена. Повторите позже."
        )
    ui.notify(message, type="negative", timeout=5500)


ICON_NAMES = {
    "add": "plus",
    "menu": "panel-left-close",
    "refresh": "refresh-cw",
    "close": "x",
    "check": "check",
    "search": "search",
    "edit": "pencil",
    "delete_outline": "trash-2",
    "open_in_new": "external-link",
    "download": "download",
    "upload_file": "upload",
    "mail_outline": "arrow-up-right",
    "visibility": "search",
    "science": "git-branch",
    "fact_check": "circle-check",
    "auto_awesome": "sparkles",
    "psychology": "users-round",
    "insights": "chart-no-axes-combined",
    "play_arrow": "arrow-right",
    "calculate": "chart-no-axes-combined",
    "history": "clock-3",
    "save": "check",
    "content_copy": "folder-open",
    "settings": "list-filter",
    "help_outline": "circle-help",
    "info": "info",
    "task_alt": "circle-check",
    "arrow_forward": "arrow-right",
    "storage": "database",
    "layers": "panels-top-left",
    "payments": "wallet",
    "schedule": "clock-3",
}


def glyph(name):
    key = ICON_NAMES.get(name, name)
    if not (ASSETS / "icons" / f"{key}.svg").exists():
        key = "circle-help"
    return "img:/assets/icons/" + key + ".svg"


def ui_button(*args, **kwargs):
    if kwargs.get("icon"):
        kwargs["icon"] = glyph(kwargs["icon"])
    return ui.button(*args, **kwargs)


def expansion(*args, **kwargs):
    if kwargs.get("icon"):
        kwargs["icon"] = glyph(kwargs["icon"])
    return ui.expansion(*args, **kwargs)
