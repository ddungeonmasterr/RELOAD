"""Owner-only connection editing; secrets encrypted outside the project directory."""

import json
import os
import threading
from reload_app.config import CONFIG_DIR
from reload_app.database.connection import connect
from reload_app.database.activity import record

_LOCK = threading.RLock()


def _load():
    path = CONFIG_DIR / "secure_settings.bin"
    key = CONFIG_DIR / "settings.key"
    if not path.exists():
        return {}
    if not key.exists():
        raise ValueError(
            "Ключ настроек отсутствует. Восстановите его из своей резервной копии."
        )
    from cryptography.fernet import Fernet, InvalidToken

    try:
        return json.loads(Fernet(key.read_bytes()).decrypt(path.read_bytes()))
    except (InvalidToken, ValueError):
        raise ValueError("Не удалось прочитать защищённые настройки.") from None


def _save(data):
    from cryptography.fernet import Fernet

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    key = CONFIG_DIR / "settings.key"
    if not key.exists():
        try:
            fd = os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass
    target = CONFIG_DIR / "secure_settings.bin"
    pending = target.with_suffix(".tmp")
    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(
            Fernet(key.read_bytes()).encrypt(
                json.dumps(data, ensure_ascii=False).encode()
            )
        )
    pending.replace(target)


def connection_credentials():
    """Trusted service access; the UI gets redacted values through owner_settings."""
    with _LOCK:
        return _load()


def owner_settings():
    from .accounts import require_owner
    from reload_app.config import connection_options

    require_owner()
    data = connection_credentials()
    mail = data.get("mail", {})
    api = data.get("api", {})
    database = connection_options()
    if "conninfo" in database:
        from psycopg.conninfo import conninfo_to_dict

        database = conninfo_to_dict(database["conninfo"])
    return {
        "mail": {k: v for k, v in mail.items() if k != "password"},
        "smtp_password_saved": bool(mail.get("password")),
        "api_model": api.get("model", "gpt-4.1-mini"),
        "api_key_saved": bool(api.get("key")),
        "database": {
            k: database.get(k, "") for k in ("host", "port", "dbname", "user")
        },
        "database_pending": bool(data.get("database_pending")),
    }


def mail_profile(mail, previous):
    """Only reuse a stored password for the same server and account."""
    from .accounts import email_address

    host = str(mail.get("host", "")).strip().lower()
    user = str(mail.get("user", "")).strip()
    port = int(mail.get("port", 587))
    if host and (any(c.isspace() for c in host) or len(host) > 253):
        raise ValueError("Проверьте адрес SMTP-сервера.")
    if not 1 <= port <= 65535:
        raise ValueError("Порт должен быть от 1 до 65535.")
    sender = email_address(mail["from"]) if mail.get("from") else ""
    password = mail.get("password", "")
    if mail.get("clear_password"):
        password = ""
    elif not password and previous.get("password"):
        if (host, user) != (previous.get("host", "").lower(), previous.get("user")):
            raise ValueError(
                "Вы сменили сервер или логин. Введите новый пароль приложения или удалите сохранённый."
            )
        password = previous["password"]
    if host == "smtp.gmail.com" and password:
        password = "".join(password.split())
        if len(password) != 16:
            raise ValueError("Вставьте пароль приложения Google из 16 символов.")
    return {
        "host": host,
        "port": port,
        "user": user,
        "from": sender,
        "ssl": bool(mail.get("ssl", False)),
        "password": password,
    }


def can_initialize_mail(sender):
    """Do not replace another sender or any stored secret from the quick setup."""
    if any(k.startswith("RELOAD_SMTP_") and v for k, v in os.environ.items()):
        return False
    saved = connection_credentials().get("mail", {})
    return (
        not saved.get("password")
        and saved.get("host", "") in ("", "smtp.gmail.com")
        and saved.get("user", "") in ("", sender)
        and saved.get("from", "") in ("", sender)
    )


def verify_and_save_mail(mail, *, initial_only=False):
    """Save only the tested mail profile. Leave unrelated API settings intact."""
    from .accounts import require_owner
    from .mail import test_connection

    require_owner()
    previous = connection_credentials().get("mail", {})
    if initial_only and not can_initialize_mail(mail["from"]):
        raise ValueError(
            "Уже есть настройки почты. Проверьте их в разделе «Настройки → Почта и ИИ»."
        )
    profile = mail_profile(mail, previous)
    test_connection(profile)
    with _LOCK:
        data = _load()
        if data.get("mail", {}) != previous:
            raise ValueError("Настройки уже изменились. Загрузите их ещё раз.")
        data["mail"] = profile
        _save(data)
    with connect() as c:
        record(c, "Настройки", "Подключения", detail="Отправитель проверен и сохранён")
    return "Почта подключена. Откройте «Отчёты», укажите получателя и нажмите «Отправить отчёт»."


def save_connections(mail, api):
    from .accounts import require_owner

    require_owner()
    model = str(api.get("model", "")).strip()
    if model and (len(model) > 100 or any(c.isspace() for c in model)):
        raise ValueError("Проверьте имя модели API.")
    key = str(api.get("key", "")).strip()
    if len(key) > 512 or any(c.isspace() for c in key):
        raise ValueError("Проверьте API-ключ.")
    with _LOCK:
        data = _load()
        data["mail"] = mail_profile(mail, data.get("mail", {}))
        old_api = data.get("api", {})
        data["api"] = {
            "model": model or "gpt-4.1-mini",
            "key": key or old_api.get("key", ""),
        }
        if api.get("clear_key"):
            data["api"]["key"] = ""
        _save(data)
    with connect() as c:
        record(
            c,
            "Настройки",
            "Подключения",
            detail="Параметры SMTP и внешнего ИИ обновлены; секреты не записываются в журнал",
        )


def saved_api():
    return connection_credentials().get("api", {})


def test_database(options, password):
    from .accounts import require_owner

    require_owner()
    port = int(options.get("port", 5432))
    if not 1 <= port <= 65535:
        raise ValueError("Проверьте порт PostgreSQL.")
    import psycopg

    with psycopg.connect(
        host=str(options["host"]).strip(),
        port=port,
        dbname=str(options["dbname"]).strip(),
        user=str(options["user"]).strip(),
        password=password,
        connect_timeout=4,
    ) as c:
        c.execute("SELECT 1")
    return True


def save_database_profile(options, password):
    test_database(options, password)
    with _LOCK:
        data = _load()
        data["database_pending"] = {
            **options,
            "port": int(options["port"]),
            "password": password,
        }
        _save(data)
    with connect() as c:
        record(
            c,
            "Настройки",
            "PostgreSQL",
            detail="Подготовлено другое подключение; применяется при следующем запуске",
        )


def activate_database_profile():
    """Startup-only switch; environment DSN always takes precedence."""
    if os.getenv("RELOAD_DATABASE_URL"):
        return
    with _LOCK:
        data = _load()
        if pending := data.pop("database_pending", None):
            from reload_app.config import save_connection

            save_connection(
                {key: pending[key] for key in ("host", "port", "dbname", "user")}
            )
            data["database_active"] = pending
            _save(data)
        if active := data.get("database_active"):
            os.environ["PGPASSWORD"] = active["password"]
