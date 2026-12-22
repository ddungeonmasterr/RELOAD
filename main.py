"""Запуск RELOAD и настройка PostgreSQL."""

import argparse
import subprocess
import sys

import psycopg

from reload_app.config import app_port, portable_build
from reload_app.database.portable import start_portable
from reload_app.database.projects import seed_demo
from reload_app.database.schema import init_db
from reload_app.database.setup import configure, use_password_file


def main():
    parser = argparse.ArgumentParser(description="RELOAD — учёт заказов дизайн-студии")
    parser.add_argument("--setup", action="store_true", help="настроить PostgreSQL")
    parser.add_argument(
        "--demo", action="store_true", help="добавить демонстрационные заказы"
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="запустить сервер без открытия браузера",
    )
    parser.add_argument(
        "--desktop", action="store_true", help="открыть полное десктопное приложение"
    )
    parser.add_argument(
        "--web", action="store_true", help="открыть дополнительный веб-интерфейс"
    )
    parser.add_argument(
        "--experts",
        action="store_true",
        help="открыть модуль экспертной оценки PySide6",
    )
    args = parser.parse_args()
    from reload_app.services.settings import activate_database_profile

    try:
        activate_database_profile()
        use_password_file()
        if args.setup:
            configure()
        else:
            start_portable()
            try:
                init_db()
            except psycopg.OperationalError:
                if not (portable_build() and sys.stdin.isatty()):
                    raise
                print("Подключение к PostgreSQL не удалось.")
                if input("Настроить подключение сейчас? [Д/н] ").strip().lower() in (
                    "н",
                    "n",
                ):
                    return 1
                configure()
        from reload_app.services.owner_setup import apply_owner_bundle

        apply_owner_bundle()
        from reload_app.database.projects import fetch_all

        if not fetch_all():
            seed_demo()
        if args.demo:
            print(f"Добавлено демонстрационных заказов: {seed_demo()}", flush=True)
        port = app_port()
    except (ValueError, OSError, subprocess.SubprocessError, psycopg.Error) as error:
        print(
            f"RELOAD: {error}\nПроверьте, что PostgreSQL запущен. Для настройки используйте --setup.",
            file=sys.stderr,
        )
        if portable_build() and sys.stdin.isatty():
            input("Нажмите Enter, чтобы закрыть окно… ")
        return 1

    if args.desktop or not (args.web or args.experts or args.no_browser):
        from reload_app.desktop.main_window import open_desktop_window

        return open_desktop_window()

    if args.experts:
        from reload_app.desktop.main_window import open_desktop_window

        return open_desktop_window(initial_page=4)

    from nicegui import ui
    from reload_app.views import dashboard, projects, strategy, experts, board, ai  # noqa: F401 — register page routes

    from nicegui import app
    from reload_app.web.security import SecurityMiddleware
    from reload_app.web.auth_routes import setup as auth_setup
    from reload_app.views import account, system  # noqa: F401
    from reload_app.views.theme import ASSETS, WEB_ASSETS

    app.add_static_files("/assets/fonts", ASSETS)
    app.add_static_files("/assets/icons", WEB_ASSETS / "icons")
    app.add_static_files("/assets/ui", WEB_ASSETS)
    app.add_middleware(SecurityMiddleware)
    auth_setup()
    from reload_app.web.socket_guard import install as protect_sockets

    protect_sockets()

    @app.on_startup
    def show_address():
        print(f"Веб-интерфейс RELOAD: http://127.0.0.1:{port}/", flush=True)

    ui.run(
        title="RELOAD · Дизайн-студия",
        host="127.0.0.1",
        port=port,
        language="ru",
        dark=True,
        favicon=str(WEB_ASSETS / "icons/reload-layers.svg"),
        show=not args.no_browser,
        reload=False,
        uvicorn_logging_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
