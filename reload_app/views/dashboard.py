from .theme import date_field, ui_button
from collections import Counter, defaultdict
from datetime import date
from html import escape
from urllib.parse import quote
import psycopg
from nicegui import ui
from reload_app.web.context import web_io
from reload_app.database.projects import fetch_all
from reload_app.services.catalog import STATUSES
from reload_app.services.projects import deadline_state, money
from .projects import project_details
from .theme import (
    STATE_COLORS,
    STATE_TONES,
    column,
    icon_svg,
    notify_error,
    section,
    shell,
    table,
    status_html,
)

MONTHS = [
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
SHORT_MONTHS = (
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


async def load_orders():
    try:
        return await web_io(fetch_all)
    except (ValueError, psycopg.Error) as error:
        notify_error(error)
        with ui.column().classes("empty w-full"):
            section(
                "Данные не загрузились",
                "Проверьте подключение или войдите в аккаунт снова.",
            )
            ui_button("Повторить", on_click=ui.navigate.reload).props("outline")
        return None


def metric(title, value, glyph, hint, tone="neutral", target="/projects"):
    ui.html(
        f'<a class="reload-kpi tone-{tone}" href="{escape(target, quote=True)}"><span class="kpi-top"><span class="kpi-icon"><span class="reload-icon">{icon_svg(glyph)}</span></span>{escape(title)}</span><strong>{escape(str(value))}</strong><small>{escape(hint)}</small></a>',
        sanitize=False,
    )


def order_table(orders, on_changed, limit=None):
    visible = orders[:limit] if limit else orders
    rows = []
    for row in visible:
        delta = (row["deadline"] - date.today()).days if row["deadline"] else None
        relative = (
            (
                f"Просрочено на {-delta} дн."
                if delta < 0
                else "Сегодня"
                if delta == 0
                else f"Через {delta} дн."
            )
            if delta is not None and row["status"] != STATUSES[-1]
            else ""
        )
        rows.append(
            {
                **row,
                "deadline_label": row["deadline"].strftime("%d.%m.%Y")
                if row["deadline"]
                else "Без срока",
                "relative": relative,
                "late": bool(relative.startswith("Просрочено")),
                "budget_label": money(row["budget"]),
                "initials": "".join(x[0] for x in row["client"].split()[:2]).upper(),
                "status_html": status_html(row["status"]),
            }
        )
    grid = table(
        [
            column("name", "Заказ"),
            column("client", "Клиент"),
            column("deadline_label", "Срок"),
            column("status", "Состояние"),
            column("budget", "Бюджет", numeric=True),
        ],
        rows,
        page_size=0 if limit else 10,
        clickable=True,
    )
    if limit:
        grid.props("hide-bottom").classes("border-0 rounded-none")
    grid.add_slot(
        "body-cell-name",
        '<q-td :props="props"><button class="table-order-link" @click.stop="$parent.$emit(\'open-order\',props.row.id)">{{props.row.name}}</button><div class="reload-muted" style="font-size:11px">{{props.row.service}}</div></q-td>',
    )
    grid.add_slot(
        "body-cell-client",
        '<q-td :props="props"><div class="row items-center no-wrap" style="gap:8px"><span class="avatar" style="width:28px;height:28px;font-size:10px">{{props.row.initials}}</span><span>{{props.row.client}}</span></div></q-td>',
    )
    grid.add_slot(
        "body-cell-deadline_label",
        "<q-td :props=\"props\"><div>{{props.row.deadline_label}}</div><div :style=\"{color:props.row.late?'var(--danger)':'var(--text-muted)',fontSize:'10px'}\">{{props.row.relative}}</div></q-td>",
    )
    grid.add_slot(
        "body-cell-status",
        '<q-td :props="props"><span v-html="props.row.status_html"></span></q-td>',
    )
    grid.add_slot(
        "body-cell-budget",
        '<q-td :props="props" class="text-right text-weight-bold">{{props.row.budget_label}}</q-td>',
    )
    grid.add_slot("body-cell", '<q-td :props="props">{{props.value}}</q-td>')

    async def open_row(event):
        await project_details(event.args[1]["id"], on_changed)

    grid.on("rowClick", open_row, [[], ["id"]])

    async def open_accessible(event):
        await project_details(event.args, on_changed)

    grid.on("open-order", open_accessible)
    return grid


def client_bars(orders, limit=5):
    clients = defaultdict(int)
    for row in orders:
        clients[row["client"]] += row["budget"]
    with ui.element("section").classes("panel"):
        ui.html(
            '<div class="panel-head"><h2>Бюджет по клиентам</h2><span class="helper">Сумма заказов</span></div>',
            sanitize=False,
        )
        with ui.element("div").classes("mini-bars"):
            peak = max(clients.values(), default=1) or 1
            for name, value in sorted(clients.items(), key=lambda x: -x[1])[:limit]:
                ui.html(
                    f'<div><div class="mini-bar-head"><span>{escape(name)}</span><strong>{money(value)}</strong></div><div class="mini-bar-track" role="img" aria-label="{escape(name, quote=True)}: {money(value)}"><div class="mini-bar-fill" style="width:{100 * value / peak:.2f}%"></div></div></div>',
                    sanitize=False,
                )
            if not clients:
                ui.label("График появится после добавления заказов.").classes("helper")


def overview_summary(orders, counts, overdue):
    total = f"{sum(row['budget'] for row in orders):,}".replace(",", "\u202f")
    active_url = "/projects?status=" + quote("В работе")
    ui.html(
        '<section class="overview-summary panel" aria-labelledby="overview-summary-title">'
        '<img class="overview-artwork" src="/assets/ui/layers-metal.webp" alt="" '
        'width="960" height="640" decoding="async">'
        '<h2 id="overview-summary-title">Заказы студии</h2>'
        f'<div class="overview-budget"><strong>{total} <small>₸</small></strong>'
        '<span>Сумма бюджетов заказов</span></div>'
        '<div class="overview-metrics">'
        f'<a href="/projects"><span>Всего заказов</span><strong>{len(orders)}</strong></a>'
        f'<a class="overview-active-count" href="{active_url}"><span>В работе</span><strong>{counts["В работе"]}</strong></a>'
        f'<a class="overview-late-count{" is-late" if overdue else ""}" href="/projects?risk=late">'
        f'<span>Просрочено</span><strong>{overdue}</strong></a></div>'
        "</section>",
        sanitize=False,
    ).classes("overview-summary-wrap")


def overview_status(counts):
    with ui.element("section").classes("panel overview-status"):
        ui.html('<div class="panel-head"><h2>Статусы заказов</h2></div>')
        segments = "".join(
            f'<span class="state-{STATE_TONES[status]}" style="flex-grow:{counts[status]}"></span>'
            for status in STATUSES
            if counts[status]
        )
        ui.html(f'<div class="overview-stacked" aria-hidden="true">{segments}</div>', sanitize=False)
        with ui.element("div").classes("overview-status-list"):
            for status in STATUSES:
                url = "/projects?status=" + quote(status)
                ui.html(
                    f'<a class="overview-status-row state-{STATE_TONES[status]}" href="{url}">'
                    f'<span class="state-label"><i aria-hidden="true"></i>{escape(status)}</span>'
                    f'<strong>{counts[status]}</strong></a>',
                    sanitize=False,
                )


def overview_deadlines(upcoming, today):
    with ui.element("section").classes("panel overview-deadlines"):
        ui.html(
            '<div class="panel-head"><h2>Ближайшие сроки</h2></div>',
            sanitize=False,
        )
        with ui.element("div").classes("overview-deadline-list"):
            for row in upcoming:
                deadline = row["deadline"]
                days = (deadline - today).days
                chip = (
                    '<span class="overview-due">Сегодня</span>' if days == 0
                    else f'<span class="overview-due">Через {days} дн.</span>' if days <= 7
                    else ""
                )
                ui.html(
                    f'<a href="/projects?open={int(row["id"])}" class="overview-deadline">'
                    f'<time datetime="{deadline.isoformat()}"><strong>{deadline.day:02d}</strong>'
                    f'<small>{SHORT_MONTHS[deadline.month - 1]}</small></time>'
                    f'<span class="overview-deadline-text"><strong>{escape(row["name"])}</strong>'
                    f"<span>{escape(row['client'])}</span></span>{chip}</a>",
                    sanitize=False,
                )
            if not upcoming:
                ui.label("Предстоящих сроков нет.").classes("helper py-4")


def overview_active_orders(orders):
    target = "/projects?status=" + quote("В работе")
    items = sorted(
        (order for order in orders if order["status"] == "В работе"),
        key=lambda order: (order["deadline"] or date.max, order["id"]),
    )
    with ui.element("section").classes("panel overview-orders"):
        ui.html(
            '<div class="panel-head"><h2>Заказы в работе</h2>'
            f'<a href="{target}">Смотреть все ({len(items)})</a></div>',
            sanitize=False,
        )
        if not items:
            ui.label("Заказов в работе пока нет.").classes("helper px-5 pb-5")
            return
        rows = []
        for row in items[:4]:
            deadline = row["deadline"]
            deadline_label = (
                f'<time datetime="{deadline.isoformat()}">{deadline.day} {SHORT_MONTHS[deadline.month - 1]}</time>'
                if deadline else "Без срока"
            )
            rows.append(
                '<tr><td>'
                f'<a href="/projects?open={int(row["id"])}">{escape(row["name"])}</a>'
                f'<small>{escape(row["client"])}</small></td><td>{deadline_label}</td>'
                f'<td>{status_html(row["status"])}</td><td>{money(row["budget"])}</td></tr>'
            )
        ui.html(
            '<div class="overview-table-wrap"><table class="overview-table" aria-label="Заказы в работе">'
            '<thead><tr><th scope="col">Заказ</th><th scope="col">Срок</th>'
            '<th scope="col">Статус</th><th scope="col">Бюджет</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div>',
            sanitize=False,
        ).classes("w-full")


@ui.page("/")
async def overview():
    today = date.today()
    shell("/", "Обзор студии", f"Заказы и сроки · на {today.day} {MONTHS[today.month - 1]} {today.year}")
    loading = ui.skeleton().classes("w-full h-32 rounded-xl")
    orders = await load_orders()
    loading.delete()
    if orders is None:
        return

    counts = Counter(order["status"] for order in orders)
    late = [order for order in orders if deadline_state(order, today) == "Просрочено"]
    upcoming = sorted(
        (
            order
            for order in orders
            if order["deadline"]
            and order["deadline"] >= today
            and order["status"] != STATUSES[-1]
        ),
        key=lambda order: (order["deadline"], order["id"]),
    )[:3]

    with ui.element("div").classes("overview-workspace"):
        overview_summary(orders, counts, len(late))
        overview_status(counts)
        overview_active_orders(orders)
        overview_deadlines(upcoming, today)
    if late:
        with ui.element("section").classes("panel"):
            ui.html(
                '<div class="panel-head"><h2>Просроченные заказы</h2>'
                '<a href="/projects?risk=late">Все просроченные →</a></div>',
                sanitize=False,
            )

            async def refresh_overview():
                ui.navigate.reload()

            order_table(late, refresh_overview, limit=6)


def bars(title, subtitle, entries, display):
    with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
        section(title, subtitle)
        peak = max((v for _, v, _ in entries), default=1) or 1
        for label, value, color in entries:
            with ui.column().classes("w-full gap-2"):
                with ui.row().classes("w-full justify-between"):
                    ui.label(label).classes("reload-muted text-sm")
                    ui.label(display(value)).classes("font-semibold text-sm")
                ui.linear_progress(value / peak, color=color, show_value=False).props(
                    "rounded size=5px"
                )


@ui.page("/analytics")
async def analytics():
    shell(
        "/analytics", "Аналитика", "Состав портфеля заказов и распределение бюджетов."
    )
    with ui.row().classes("items-center"):
        start = date_field("Создан с")
        end = date_field("Создан по")
        ui_button("Применить", on_click=lambda: refresh()).props("outline")
    output = ui.column().classes("w-full gap-6")

    async def refresh():
        orders = await load_orders()
        if orders is None:
            return
        try:
            if start.value and end.value and start.value > end.value:
                raise ValueError("Проверьте границы периода.")
            if start.value:
                orders = [
                    r for r in orders if r["created"] >= date.fromisoformat(start.value)
                ]
            if end.value:
                orders = [
                    r for r in orders if r["created"] <= date.fromisoformat(end.value)
                ]
        except ValueError as error:
            notify_error(error)
            return
        output.clear()
        total = sum(r["budget"] for r in orders)
        counts = Counter(r["status"] for r in orders)
        services = defaultdict(int)
        for r in orders:
            services[r["service"]] += r["budget"]
        with output:
            with ui.element("div").classes("reload-kpis"):
                metric(
                    "Сумма бюджетов",
                    money(total),
                    "wallet",
                    "В выбранном периоде",
                    "accent",
                )
                metric(
                    "Средний бюджет",
                    money(round(total / len(orders)) if orders else 0),
                    "chart-no-axes-combined",
                    "На один заказ",
                )
                metric(
                    "Завершено",
                    counts[STATUSES[-1]],
                    "circle-check",
                    "Состояние «Завершён»",
                    "info",
                )
                metric(
                    "Направлений", len(services), "git-branch", "В выбранной выборке"
                )
            with ui.grid(columns=2).classes(
                "w-full max-lg:grid-cols-1 gap-6 items-start"
            ):
                bars(
                    "Заказы по состояниям",
                    "Количество, а не доля выручки.",
                    [(s, counts[s], STATE_COLORS[s]) for s in STATUSES],
                    str,
                )
                bars(
                    "Бюджет по услугам",
                    "Сумма бюджетов заказов.",
                    [
                        (n, v, STATE_COLORS["В работе"])
                        for n, v in sorted(services.items(), key=lambda x: -x[1])
                    ],
                    money,
                )
            client_bars(orders)

    await refresh()
