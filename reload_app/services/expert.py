"""Weighted expert scoring for selecting design-studio orders."""
from copy import deepcopy
from datetime import date
from math import isfinite, sqrt
from statistics import mean

CRITERIA = [
    {'key': 'urgency', 'name': 'Срочность', 'weight': 35},
    {'key': 'value', 'name': 'Ценность для студии', 'weight': 30},
    {'key': 'readiness', 'name': 'Готовность материалов', 'weight': 20},
    {'key': 'feasibility', 'name': 'Выполнимость в срок', 'weight': 15},
]
RULES = [
    ('R1', 'ЕСЛИ срок прошёл и заказ открыт, ТО согласовать новый срок с клиентом.'),
    ('R2', 'ЕСЛИ до срока не более 3 дней и срочность ≥ 8, ТО включить заказ в ближайший спринт.'),
    ('R3', 'ЕСЛИ готовность материалов < 5, ТО запросить бриф и исходные материалы.'),
    ('R4', 'ЕСЛИ выполнимость < 5, ТО разделить объём или пересмотреть срок.'),
    ('R5', 'ЕСЛИ ценность ≥ 8 и выполнимость ≥ 7, ТО выделить ответственного дизайнера.'),
    ('R6', 'ЕСЛИ разброс баллов хотя бы по критерию ≥ 4, ТО провести повторное обсуждение.'),
    ('R7', 'ЕСЛИ заказ завершён, ТО исключить его из очереди производства.'),
    ('R8', 'ЕСЛИ до срока более 14 дней и срочность < 5, ТО запланировать после срочных заказов.'),
]

def demo_assessment(projects):
    """A reproducible teaching example, not evidence of a real expert survey."""
    active = [p for p in projects if p['status'] != 'Завершён'][:3]
    if len(active) < 3:
        raise ValueError('Для примера нужны три незавершённых заказа в реестре.')
    profiles = [
        [[9, 8, 7, 8], [8, 9, 8, 8], [9, 8, 6, 7]],
        [[7, 7, 9, 9], [7, 8, 8, 9], [6, 7, 9, 8]],
        [[8, 9, 4, 4], [5, 9, 6, 5], [9, 8, 3, 4]],
    ]
    return {
        'title': 'Очередность заказов дизайн-студии',
        'basis': 'Учебный пример с модельными оценками',
        'criteria': deepcopy(CRITERIA),
        'experts': ['Эксперт 1', 'Эксперт 2', 'Эксперт 3'],
        'alternatives': [
            {'project_id': project['id'], 'name': project['name'], 'client': project['client'],
             'deadline': str(project['deadline']) if project['deadline'] else None,
             'status': project['status'], 'budget': project['budget'], 'scores': profiles[index]}
            for index, project in enumerate(active)
        ],
    }

def validate(data):
    criteria = data.get('criteria', [])
    experts = data.get('experts', [])
    alternatives = data.get('alternatives', [])
    if len(criteria) < 4 or len(criteria) > 10:
        raise ValueError('Укажите от 4 до 10 критериев.')
    if len(experts) < 3 or len(experts) > 10:
        raise ValueError('Укажите от 3 до 10 экспертов.')
    if len(alternatives) < 3 or len(alternatives) > 20:
        raise ValueError('Выберите от 3 до 20 альтернатив.')
    if not str(data.get('title', '')).strip() or len(data['title']) > 160:
        raise ValueError('Название оценки должно содержать от 1 до 160 символов.')
    if not str(data.get('basis', '')).strip() or len(data['basis']) > 300:
        raise ValueError('Укажите источник оценок, до 300 символов.')
    if any(not isinstance(e, str) or not e.strip() or len(e) > 100 for e in experts):
        raise ValueError('Имена экспертов должны содержать от 1 до 100 символов.')
    if len({e.strip().casefold() for e in experts}) != len(experts):
        raise ValueError('Имена экспертов должны различаться.')
    keys = [c.get('key') for c in criteria]
    if not {'urgency', 'value', 'readiness', 'feasibility'} <= set(keys) or len(set(keys)) != len(keys):
        raise ValueError('Сохраните четыре профильных критерия и уникальные ключи.')
    for c in criteria:
        if not isinstance(c.get('name'), str) or not 1 <= len(c['name'].strip()) <= 100:
            raise ValueError('Укажите название каждого критерия, до 100 символов.')
        weight = c.get('weight')
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not isfinite(weight) or weight < 0:
            raise ValueError('Веса должны быть конечными неотрицательными числами.')
    if sum(c['weight'] for c in criteria) <= 0:
        raise ValueError('Сумма весов должна быть положительной.')
    ids = [a.get('project_id') for a in alternatives]
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Выберите разные заказы из реестра.')
    for a in alternatives:
        if not isinstance(a.get('name'), str) or not a['name'].strip():
            raise ValueError('У альтернативы отсутствует название.')
        if a.get('status') not in ('Планируется', 'В работе', 'На проверке', 'Завершён'):
            raise ValueError('Некорректный статус альтернативы.')
        try:
            if a.get('deadline'):
                date.fromisoformat(a['deadline'])
        except (ValueError, TypeError):
            raise ValueError('Некорректная дата заказа.') from None
        scores = a.get('scores', [])
        if len(scores) != len(experts) or any(len(row) != len(criteria) for row in scores):
            raise ValueError('Заполните все оценки экспертов по каждому критерию.')
        if any(type(s) not in (float, int) or not isfinite(s) or not 1 <= s <= 10 for row in scores for s in row):
            raise ValueError('Все баллы должны быть от 1 до 10.')

def recommendations(alternative, averages, spread, today):
    days = (date.fromisoformat(alternative['deadline']) - today).days if alternative.get('deadline') else None
    triggered = []
    completed = alternative['status'] == 'Завершён'
    conditions = [
        not completed and days is not None and days < 0,
        not completed and days is not None and 0 <= days <= 3 and averages['urgency'] >= 8,
        not completed and averages['readiness'] < 5,
        not completed and averages['feasibility'] < 5,
        not completed and averages['value'] >= 8 and averages['feasibility'] >= 7,
        max(spread.values()) >= 4,
        completed,
        not completed and days is not None and days > 14 and averages['urgency'] < 5,
    ]
    for condition, (code, text) in zip(conditions, RULES):
        if condition:
            triggered.append({'code': code, 'text': text})
    return triggered

def calculate(data, today=None):
    validate(data)
    today = today or date.today()
    total_weight = sum(c['weight'] for c in data['criteria'])
    weights = {c['key']: c['weight'] / total_weight for c in data['criteria']}
    rows = []
    for a in data['alternatives']:
        columns = list(zip(*a['scores']))
        averages = {c['key']: mean(values) for c, values in zip(data['criteria'], columns)}
        spread = {c['key']: max(values) - min(values) for c, values in zip(data['criteria'], columns)}
        deviation = {c['key']: sqrt(mean((v - mean(values)) ** 2 for v in values))
                     for c, values in zip(data['criteria'], columns)}
        contributions = {key: averages[key] * w for key, w in weights.items()}
        expert_totals = [sum(s * weights[c['key']] for s, c in zip(scores, data['criteria'])) for scores in a['scores']]
        rows.append({
            'project_id': a['project_id'], 'name': a['name'], 'eligible': a['status'] != 'Завершён',
            'score': sum(contributions.values()), 'averages': averages, 'spread': spread,
            'deviation': deviation, 'contributions': contributions, 'expert_totals': expert_totals,
            'rules': recommendations(a, averages, spread, today),
        })
    # Ties receive the same rank. Project id supplies deterministic display order only.
    rows.sort(key=lambda r: (not r['eligible'], -r['score'], r['project_id']))
    active = [r for r in rows if r['eligible']]
    for row in rows:
        row['rank'] = 1 + sum(r['score'] > row['score'] + 1e-9 for r in active) if row['eligible'] else None
    winners = [r['project_id'] for r in active if r['rank'] == 1]
    return {'date': today.isoformat(), 'weights': weights, 'ranking': rows, 'winners': winners,
            'gap': active[0]['score'] - active[1]['score'] if len(active) > 1 else None,
            'rules_catalog': [{'code': code, 'text': text} for code, text in RULES]}

def sensitivity(data, percent=20, today=None):
    if not 0 <= percent <= 100:
        raise ValueError('Изменение веса должно быть от 0 до 100 процентов.')
    base = calculate(data, today)
    scenarios = []
    for index, c in enumerate(data['criteria']):
        for direction in (-1, 1):
            adjusted = deepcopy(data)
            adjusted['criteria'][index]['weight'] *= 1 + direction * percent / 100
            if sum(item['weight'] for item in adjusted['criteria']) == 0:
                continue
            result = calculate(adjusted, today)
            scenarios.append({'criterion': c['name'], 'change': direction * percent,
                              'winners': result['winners'], 'stable': result['winners'] == base['winners']})
    return scenarios
