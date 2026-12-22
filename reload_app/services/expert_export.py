import csv
import io
import json


def json_report(data, result):
    return json.dumps({'input': data, 'result': result}, ensure_ascii=False, indent=2).encode('utf-8')


def csv_report(result):
    output = io.StringIO(newline='')
    writer = csv.writer(output, delimiter=';')
    writer.writerow(['Место', 'Заказ', 'Баллы', 'Правила', 'Рекомендации'])
    for row in result['ranking']:
        name = row['name']
        if name.lstrip().startswith(('=', '+', '-', '@', "'")):
            name = "'" + name
        writer.writerow([row['rank'] or 'Завершён', name, f"{row['score']:.4f}",
                         ', '.join(rule['code'] for rule in row['rules']),
                         ' '.join(rule['text'] for rule in row['rules'])])
    return output.getvalue().encode('utf-8-sig')
