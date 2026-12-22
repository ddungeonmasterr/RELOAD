import csv
import io
from datetime import date, timedelta
from hashlib import sha256

from reload_app.database.projects import FIELDS, import_projects
from .catalog import MAX_BUDGET, STATUSES

HEADERS = ('ID', 'Название', 'Клиент', 'Услуга', 'Статус', 'Срок', 'Бюджет', 'Задача', 'Создан')
CSV_KEYS = ('id', *FIELDS, 'created')


def integer(value, label):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'Введите целое число в поле «{label}».') from None


def project_data(values):
    result = {}
    for key, label in [('name', 'Название'), ('client', 'Клиент'), ('service', 'Услуга')]:
        value = str(values.get(key) or '').strip()
        if not 1 <= len(value) <= 160:
            raise ValueError(f'Поле «{label}» должно содержать от 1 до 160 символов.')
        result[key] = value
    result['status'] = values.get('status')
    if result['status'] not in STATUSES:
        raise ValueError('Выберите статус заказа.')
    try:
        result['deadline'] = date.fromisoformat(str(values['deadline'])) if values.get('deadline') else None
    except ValueError:
        raise ValueError('Укажите корректную дату в формате ГГГГ-ММ-ДД.') from None
    result['budget'] = integer(values.get('budget'), 'Бюджет')
    if not 0 <= result['budget'] <= MAX_BUDGET:
        raise ValueError('Бюджет должен быть от 0 до 50 000 000 ₸.')
    result['task'] = str(values.get('task') or '').strip()
    if len(result['task']) > 5000:
        raise ValueError('Описание должно содержать до 5000 символов.')
    return result


def money(value):
    return f'{value:,}'.replace(',', ' ') + ' ₸'


def deadline_state(project, today=None):
    deadline = project['deadline']
    today = today or date.today()
    if project['status'] == STATUSES[-1] or deadline is None:
        return ''
    if deadline < today:
        return 'Просрочено'
    if deadline <= today + timedelta(days=7):
        return 'До 7 дней'
    return ''


def export_csv(rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, delimiter=';')
    writer.writerow(HEADERS)
    for row in rows:
        values = [row[key] for key in CSV_KEYS]
        writer.writerow([f"'{v}" if isinstance(v, str) and v.lstrip(' \t\r\n').startswith(('=', '+', '-', '@', "'"))
                         else v for v in values])
    return stream.getvalue().encode('utf-8-sig')


def import_csv(content):
    try:
        stream = io.StringIO(content.decode('utf-8-sig'), newline='')
        reader = csv.DictReader(stream, delimiter=';', strict=True)
        if not set(HEADERS[1:8]).issubset(reader.fieldnames or []):
            raise ValueError('Выберите CSV, экспортированный из RELOAD.')
        rows = []
        for line, row in enumerate(reader, start=2):
            if line > 10001:
                raise ValueError('Допускается до 10 000 заказов в одном файле.')
            try:
                values = {key: row[title] for key, title in zip(CSV_KEYS[1:8], HEADERS[1:8])}
                for key in ('name', 'client', 'service', 'task'):
                    value = values.get(key) or ''
                    if value.startswith("'") and value[1:].lstrip(' \t\r\n').startswith(('=', '+', '-', '@', "'")):
                        values[key] = value[1:]
                data = project_data(values)
                created = date.fromisoformat(row['Создан']) if row.get('Создан') else date.today()
                rows.append((*[data[key] for key in FIELDS], created))
            except ValueError as error:
                raise ValueError(f'Строка {line}. {error}') from error
    except (UnicodeError, csv.Error) as error:
        raise ValueError('Файл должен быть корректным CSV в UTF-8.') from error
    if not rows:
        raise ValueError('В файле нет заказов.')
    # The row fingerprint also detects imports of the same file with different newline conventions.
    return import_projects(rows, 'csv:' + sha256(repr(rows).encode()).hexdigest(), once=True)
