"""Manage the PostgreSQL server shipped with the portable Windows distribution."""

import atexit
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from hashlib import file_digest
from pathlib import Path

from psycopg.conninfo import make_conninfo

from reload_app.config import CONFIG_DIR, CONFIG_FILE
from .connection import provision_database


def start_portable():
    # The executable launches the embedded Python interpreter in runtime/.
    binaries = Path(sys.executable).resolve().parent.parent / 'postgresql' / 'bin'
    if (sys.platform != 'win32' or 'RELOAD_DATABASE_URL' in os.environ
            or CONFIG_FILE.exists() or not (binaries / 'pg_ctl.exe').is_file()):
        return False

    import msvcrt

    root = CONFIG_DIR / 'portable'
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / 'app.lock').open('a+b')
    if lock.tell() == 0:
        lock.write(b'0')
        lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock.close()
        raise ValueError('RELOAD уже открыт. Перейдите в существующее окно браузера.') from None
    atexit.register(lock.close)

    cluster = root / 'data'
    if not str(binaries).isascii():
        if not str(root).isascii():
            raise ValueError('Переместите распакованную папку RELOAD в путь без кириллицы, например C:\\RELOAD.')
        # Windows initdb writes the path to sql_features.txt into UTF-8 SQL.
        # Its own executable and share directory must both have ASCII paths.
        with (binaries / 'postgres.exe').open('rb') as executable:
            version = file_digest(executable, 'sha256').hexdigest()[:16]
        staged = root / f'postgresql-{version}'
        if not staged.is_dir():
            pending_runtime = staged.with_suffix('.tmp')
            shutil.copytree(binaries.parent, pending_runtime, dirs_exist_ok=True)
            pending_runtime.replace(staged)
        binaries = staged / 'bin'
    credentials_file = root / 'credentials.json'
    try:
        credentials = json.loads(credentials_file.read_text(encoding='utf-8'))
    except FileNotFoundError:
        if (cluster / 'PG_VERSION').exists():
            raise ValueError(f'Восстановите файл учётных данных {credentials_file}.')
        credentials = {name: secrets.token_hex(32) for name in ('admin', 'application')}
        pending = credentials_file.with_suffix('.tmp')
        pending.write_text(json.dumps(credentials), encoding='utf-8')
        pending.replace(credentials_file)

    def execute(tool, *arguments, check=True, log_path=None):
        command = [str(binaries / (tool + '.exe')), *map(str, arguments)]
        options = dict(stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, cwd=root,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=75)
        if log_path is None:
            result = subprocess.run(command, stdout=subprocess.PIPE, text=True, errors='replace', **options)
        else:
            # On Windows, the PostgreSQL launcher inherits pg_ctl's handles.
            # A pipe can stay open after pg_ctl exits while the server is running.
            with log_path.open('wb') as output:
                result = subprocess.run(command, stdout=output, **options)
        if check and result.returncode:
            detail = result.stdout.strip() if log_path is None else f'Подробнее в журнале {log_path}.'
            if result.returncode & 0xFFFFFFFF == 0xC0000135:
                detail = 'Установите Microsoft Visual C++ Redistributable x64 и снова откройте RELOAD.'
            raise ValueError(f'PostgreSQL: {detail or f"код выхода {result.returncode}"}')
        return result

    if not (cluster / 'PG_VERSION').exists():
        print('Первый запуск. Создаётся локальная база PostgreSQL…', flush=True)
        password_file = root / 'init-password'
        password_file.write_text(credentials['admin'] + '\n', encoding='ascii')
        try:
            # Keep libc locale categories independent of the Windows ANSI code page.
            execute('initdb', '-D', cluster, '-U', 'postgres', '--encoding=UTF8', '--locale=C',
                    '--locale-provider=builtin', '--builtin-locale=C.UTF-8',
                    '--auth=scram-sha-256', '--pwfile', password_file)
        finally:
            password_file.unlink(missing_ok=True)

    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]

    # A previously interrupted application can leave its private database running.
    if execute('pg_ctl', 'status', '-D', cluster, check=False).returncode == 0:
        execute('pg_ctl', 'stop', '-D', cluster, '-m', 'fast', '-w')
    print('Запускается PostgreSQL…', flush=True)
    execute('pg_ctl', 'start', '-D', cluster, '-l', root / 'postgres.log',
            '-o', f'-h 127.0.0.1 -p {port}', '-w', '-t', '45', log_path=root / 'pg_ctl-start.log')
    atexit.register(execute, 'pg_ctl', 'stop', '-D', cluster, '-m', 'fast', '-w', check=False)
    print('PostgreSQL запущен. Проверяется база RELOAD…', flush=True)
    provision_database('127.0.0.1', port, 'postgres', credentials['admin'], credentials['application'])
    os.environ['RELOAD_DATABASE_URL'] = make_conninfo(
        host='127.0.0.1', port=port, dbname='reload', user='reload_app', password=credentials['application']
    )
    return True
