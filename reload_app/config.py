import json
import os
import sys
from pathlib import Path

CONFIG_DIR = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.config') / 'RELOAD'
CONFIG_FILE = CONFIG_DIR / 'database.json'
DEFAULTS = {'host': '127.0.0.1', 'port': 5432, 'dbname': 'reload', 'user': 'reload_app'}


def connection_options():
    if dsn := os.getenv('RELOAD_DATABASE_URL'):
        return {'conninfo': dsn}
    try:
        options = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        options = {}
    if not isinstance(options, dict) or set(options) - set(DEFAULTS):
        raise ValueError(f'Проверьте настройки в {CONFIG_FILE}.')
    return {**DEFAULTS, **options}


def save_connection(options):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    pending = CONFIG_FILE.with_suffix('.tmp')
    pending.write_text(json.dumps(options, ensure_ascii=False, indent=2), encoding='utf-8')
    pending.replace(CONFIG_FILE)


def app_port():
    value = int(os.getenv('RELOAD_PORT', '8080'))
    if not 1 <= value <= 65535:
        raise ValueError('RELOAD_PORT должен быть от 1 до 65535.')
    return value


def portable_build():
    return sys.platform == 'win32' and Path(sys.argv[0]).suffix.lower() == '.exe'
