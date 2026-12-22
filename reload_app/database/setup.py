import getpass
import os

from reload_app.config import CONFIG_DIR, connection_options, save_connection
from .connection import connect, provision_database
from .schema import init_db

PASSWORD_FILE = CONFIG_DIR / 'pgpass.conf'


def use_password_file():
    if 'PGPASSFILE' not in os.environ and PASSWORD_FILE.is_file():
        os.environ['PGPASSFILE'] = str(PASSWORD_FILE)


def configure():
    print('Настройка подключения RELOAD к PostgreSQL')
    current = connection_options()
    if 'conninfo' in current:
        raise ValueError('Для настройки через меню уберите переменную RELOAD_DATABASE_URL.')
    create = input('Создать выделенную базу reload и роль reload_app? [Д/н] ').strip().lower() not in ('н', 'n')
    host = input(f"Сервер [{current['host']}]: ").strip() or current['host']
    port = int(input(f"Порт [{current['port']}]: ").strip() or current['port'])
    if not 1 <= port <= 65535:
        raise ValueError('Порт должен быть от 1 до 65535.')
    if create:
        user, database = 'reload_app', 'reload'
        admin = input('Администратор PostgreSQL [postgres]: ').strip() or 'postgres'
        admin_password = getpass.getpass('Пароль администратора: ')
    else:
        database = input(f"База [{current['dbname']}]: ").strip() or current['dbname']
        user = input(f"Пользователь [{current['user']}]: ").strip() or current['user']
    password = getpass.getpass(f'Пароль для {user}: ')
    if not password:
        raise ValueError('Введите непустой пароль пользователя базы.')
    if create:
        provision_database(host, port, admin, admin_password, password)
    options = {'host': host, 'port': port, 'dbname': database, 'user': user}
    with connect(**options, password=password):
        pass
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fields = [str(value).replace('\\', '\\\\').replace(':', '\\:') for value in (*options.values(), password)]
    pending = PASSWORD_FILE.with_suffix('.tmp')
    descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        stream.write(':'.join(fields) + '\n')
    pending.replace(PASSWORD_FILE)
    save_connection(options)
    os.environ['PGPASSFILE'] = str(PASSWORD_FILE)
    init_db()
