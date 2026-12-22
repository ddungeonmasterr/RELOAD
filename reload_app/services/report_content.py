"""Readable report presentation derived only from stored orders and analyses."""

from datetime import date, datetime
from collections import Counter
from math import isfinite
import re
from .projects import money
from reload_app.web.context import actor


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def date_text(value):
    parsed = day(value)
    return parsed.strftime("%d.%m.%Y") if parsed else "не указан"


def number(value, places=1):
    if not isinstance(value, (int, float)) or not isfinite(value):
        return "нет данных"
    return f"{value:.{places}f}".replace(".", ",")


def section(title, paragraphs=(), headers=(), rows=()):
    return dict(
        title=title, paragraphs=list(paragraphs), headers=list(headers), rows=list(rows)
    )


def deadline_note(order, today):
    deadline = day(order.get("deadline"))
    if not deadline:
        return "Срок не указан"
    if order["status"] == "Завершён":
        return "Заказ завершён"
    days = (deadline - today).days
    if days < 0:
        return f"Просрочено на {abs(days)} дн."
    return "Сдать сегодня" if days == 0 else f"Осталось {days} дн."


def analysis_sections(snapshot, orders):
    if not snapshot:
        return []
    saved = snapshot.get("input_data") or {}
    result = snapshot.get("result") or {}
    alternatives = saved.get("alternatives") or []
    names = {v["project_id"]: v["name"] for v in alternatives}
    current = {r["id"]: r for r in orders}
    paragraphs = [
        "Дата анализа: "
        + date_text(result.get("date") or snapshot.get("created_at"))
        + ".",
        "Ниже приведён сохранённый анализ. Он не пересчитывается при формировании отчёта.",
    ]
    if alternatives:
        paragraphs.append(
            f"В анализе сравниваются заказы: {len(alternatives)}. В основном списке отчёта: {len(orders)}. Рекомендация относится только к сравниваемым заказам."
        )
    if saved.get("basis"):
        paragraphs.append("Основа оценок: " + str(saved["basis"]) + ".")
    changed = [
        a["name"]
        for a in alternatives
        if a["project_id"] in current
        and any(
            str(a.get(k) or "") != str(current[a["project_id"]].get(k) or "")
            for k in ("status", "deadline", "budget")
        )
    ]
    if changed:
        paragraphs.append(
            "После анализа изменились сведения о заказах: "
            + ", ".join(changed)
            + ". Перед решением обновите анализ."
        )
    if alternatives and any(a["project_id"] not in current for a in alternatives):
        paragraphs.append(
            "Часть сравниваемых заказов не входит в текущую выборку отчёта. Проверьте фильтры и наличие заказов."
        )
    ranking = (
        result.get("ranking") or (result.get("input_facts") or {}).get("projects") or []
    )
    weights = (
        result.get("weights") or (result.get("input_facts") or {}).get("weights") or {}
    )
    criteria = {c["key"]: c["name"] for c in saved.get("criteria", [])}
    if weights:
        paragraphs.append(
            "Что учитывалось при выборе: "
            + "; ".join(
                f"{criteria.get(k, k)} — {number(v * 100, 0)}%"
                for k, v in weights.items()
            )
            + "."
        )
    winners = result.get("weighted_winners") or result.get("winners") or []
    if not winners and result.get("recommended_project_id"):
        winners = [result["recommended_project_id"]]
    if winners:
        paragraphs.append(
            "Начать рекомендуется с: "
            + ", ".join(names.get(v, f"заказ №{v}") for v in winners)
            + ". Выбор основан на экспертных баллах и важности критериев, а не только на показателе риска."
        )
    sections = [section("Что показал анализ", paragraphs)]
    if ranking:
        ranked = sorted(
            ranking, key=lambda r: (r.get("rank") is None, r.get("rank") or 0)
        )
        table = []
        for r in ranked:
            score = r.get("score", r.get("weighted_score"))
            table.append(
                [
                    str(r.get("rank") or "Завершён"),
                    names.get(
                        r["project_id"], r.get("name", f"Заказ №{r['project_id']}")
                    ),
                    number(score, 2) + " из 10",
                ]
            )
        sections.append(
            section(
                "Порядок выполнения по оценкам",
                [
                    "Чем выше итоговый балл, тем выше место среди сравниваемых незавершённых заказов. Одинаковые баллы могут дать одинаковое место."
                ],
                ["Место", "Заказ", "Итоговый балл"],
                table,
            )
        )
    facts = {r["project_id"]: r for r in ranking}
    factor_copy = {
        "Дефицит материалов": "не хватает материалов для работы",
        "Сложность выполнения": "может быть сложно закончить работу вовремя",
        "Близость срока": "до срока осталось мало времени",
        "Срочность": "эксперты считают заказ срочным",
        "Разногласие экспертов": "эксперты по-разному оценивают заказ",
    }
    for item in result.get("items", []):
        key = item["project_id"]
        lines = []
        risk = item.get("risk")
        if isinstance(risk, (int, float)):
            lines.append(
                f"Учебный показатель риска: {number(risk * 100)}%. Уровень: {str(item.get('level', 'не указан')).lower()}."
            )
        else:
            lines.append(
                "Показатель риска не рассчитывался. " + str(item.get("level", ""))
            )
        fact = facts.get(key, {})
        averages = fact.get("averages") or {}
        labels = {
            "readiness": "Готовность материалов",
            "feasibility": "Возможность закончить в срок",
            "urgency": "Срочность",
        }
        scores = [
            f"{label.lower()} — {number(averages[criterion])} из 10"
            for criterion, label in labels.items()
            if criterion in averages
        ]
        if scores:
            lines.append("Оценки экспертов: " + "; ".join(scores) + ".")
        if fact.get("days_left") is not None:
            days = fact["days_left"]
            lines.append(
                f"На дату анализа до срока оставалось {days} дн."
                if days >= 0
                else f"На дату анализа срок уже прошёл на {abs(days)} дн."
            )
        factors = sorted(
            [f for f in item.get("factors", []) if f.get("logit_contribution", 0) > 0],
            key=lambda f: -f.get("logit_contribution", 0),
        )[:2]
        if factors:
            lines.append(
                "Что требует внимания: "
                + "; ".join(
                    (
                        (
                            "готовность материалов оценена в "
                            + number(averages["readiness"])
                            + " из 10"
                        )
                        if f["name"] == "Дефицит материалов" and "readiness" in averages
                        else (
                            "выполнимость в срок оценена в "
                            + number(averages["feasibility"])
                            + " из 10"
                        )
                        if f["name"] == "Сложность выполнения"
                        and "feasibility" in averages
                        else factor_copy.get(f["name"], f["name"].lower())
                    )
                    for f in factors
                )
                + "."
            )
        elif item.get("reason"):
            lines.append(
                str(item["reason"]).replace(
                    "Наибольший вклад в логит риска:", "Что требует внимания:"
                )
            )
        if item.get("action"):
            lines.append("Что сделать: " + str(item["action"]))
        sections.append(
            section("Рекомендации по заказу «" + names.get(key, f"№{key}") + "»", lines)
        )
    if result.get("ranking"):
        for item in result["ranking"]:
            actions = [v["text"].split("ТО ", 1)[-1] for v in item.get("rules", [])]
            if actions:
                sections.append(
                    section("Рекомендации по заказу «" + item["name"] + "»", actions)
                )
    if snapshot.get("results"):
        from .strategy import PROJECT_STRATEGIES, BEHAVIORS

        sections.append(
            section(
                "Сравнение стратегий",
                [
                    "Заказ: "
                    + str(snapshot.get("project_name", "не указан"))
                    + ". Выигрыши рассчитываются по учебной модели и не являются фактической прибылью."
                ],
            )
        )
        for experiment in snapshot["results"]:
            info = experiment.get("analysis") or {}
            lines = []
            criterion = {
                "maximin": "наилучший результат в худшем случае",
                "regret": "наименьшая потеря от неудачного выбора",
                "expected": "ожидаемый результат при заданной вероятности",
            }.get(info.get("criterion"))
            if criterion:
                lines.append("Критерий: " + criterion + ".")
            chosen = info.get(
                "recommended", (experiment.get("comparison") or {}).get("safest", [])
            )
            if chosen:
                lines.append(
                    "Предпочтительный вариант: "
                    + ", ".join(PROJECT_STRATEGIES[0][v] for v in chosen)
                    + "."
                )
            if "scenario_probability" in info:
                lines.append(
                    "Заданная пользователем вероятность согласования объёма: "
                    + number(info["scenario_probability"] * 100, 0)
                    + "%. Это предположение, а не прогноз."
                )
            if info.get("sensitivity"):
                lines.append(
                    f"Выбор сохранился в {info['stable_scenarios']} из {len(info['sensitivity'])} заданных проверок. Это не вероятность успеха."
                )
            summaries = experiment.get("summary") or []
            cells = [
                [
                    BEHAVIORS[r["strategies"][0]],
                    BEHAVIORS[r["strategies"][1]],
                    str(r["totals"][0]),
                    str(r["totals"][1]),
                ]
                for r in summaries
            ]
            if not lines and not cells:
                lines.append(
                    "Сохранён расчёт. Устойчивых сочетаний решений: "
                    + str(len(experiment.get("equilibria", [])))
                    + ". Подробная матрица доступна в разделе «Стратегии»."
                )
            sections.append(
                section(
                    str(experiment.get("name", "Сохранённый эксперимент")),
                    lines,
                    [
                        "Поведение студии",
                        "Поведение клиента",
                        "Баллы студии",
                        "Баллы клиента",
                    ]
                    if cells
                    else [],
                    cells,
                )
            )
    limits = [
        "Экспертные баллы отражают введённые оценки. Если сведения о заказах изменились, анализ нужно выполнить заново."
    ]
    if result.get("items") is not None:
        if result.get("provider") == "local_ml" or (result.get("training") or {}).get(
            "source"
        ):
            limits.append(
                "Локальная ИИ-модель обучена на искусственно созданных учебных примерах. Её проценты не являются проверенной вероятностью срыва реального заказа. Для проверки нужна история работы студии."
            )
        else:
            limits.append(
                "Рекомендации внешнего ИИ требуют проверки человеком. Они не гарантируют соблюдения срока."
            )
        if any("30" in str(v) for v in result.get("limitations", [])):
            limits.append(
                "При расчёте риска модель одинаково учитывает все сроки, до которых больше 30 дней."
            )
    limits.append(
        "Риск и приоритет — разные показатели: высокий риск требует внимания, но не всегда означает первое место в очереди."
    )
    sections.append(section("Как правильно понимать результат", limits))
    return sections


def build_report(rows, filters="", analysis=None, today=None):
    today = today or date.today()
    user = actor.get() or {}
    counts = Counter(r["status"] for r in rows)
    overdue = [
        r
        for r in rows
        if r["status"] != "Завершён"
        and day(r.get("deadline"))
        and day(r["deadline"]) < today
    ]
    visible_filters = re.sub(
        r"\b\d{4}-\d{2}-\d{2}\b", lambda m: date_text(m[0]), filters or "Все заказы"
    )
    intro = section(
        "RELOAD — отчёт по заказам",
        [
            "Сформирован: " + date_text(today) + ".",
            "Автор: " + user.get("name", "Настольное приложение") + ".",
            "Какие заказы включены: " + visible_filters + ".",
        ],
    )
    summary = section(
        "Сводка",
        [
            f"Заказов: {len(rows)}. Завершено: {counts['Завершён']}. Осталось выполнить: {len(rows) - counts['Завершён']}.",
            f"В работе: {counts['В работе']}; на проверке: {counts['На проверке']}; планируется: {counts['Планируется']}.",
            "Общий бюджет заказов: "
            + money(sum(r["budget"] for r in rows)).replace(" ₸", " тенге")
            + ".",
            "Это сумма указанных в заказах бюджетов. Она не означает, что эти деньги уже получены.",
            f"Просроченных незавершённых заказов: {len(overdue)}."
            if overdue
            else "Просроченных незавершённых заказов нет.",
        ],
    )
    table = []
    for r in rows:
        name = str(r["name"]) + "\nКлиент: " + str(r["client"])
        if r.get("assigned_name"):
            name += "\nИсполнитель: " + r["assigned_name"]
        table.append(
            [
                str(r["id"]),
                name,
                r["status"],
                date_text(r.get("deadline")) + "\n" + deadline_note(r, today),
                money(r["budget"]).replace(" ₸", ""),
            ]
        )
    orders = section(
        "Список заказов",
        [
            "Указан срок сдачи. Для завершённых заказов это не дата фактического завершения."
        ]
        if rows
        else ["По выбранным условиям заказов нет."],
        ["№", "Заказ и клиент", "Состояние", "Срок сдачи", "Бюджет, тенге"],
        table,
    )
    return [intro, summary, orders, *analysis_sections(analysis, rows)]
