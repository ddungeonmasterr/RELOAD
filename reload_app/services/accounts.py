"""PostgreSQL accounts, opaque sessions, scrypt passwords and one-use recovery."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timezone

import psycopg
from reload_app.config import CONFIG_DIR
from reload_app.database.connection import connect
from reload_app.database.activity import record
from reload_app.web.context import actor


def secret():
    if value := os.environ.get("RELOAD_AUTH_SECRET"):
        return value
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = CONFIG_DIR / "web_secret.txt"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    value = secrets.token_hex(32)
    with os.fdopen(fd, "w") as f:
        f.write(value)
    return value


def digest(value):
    return hmac.new(secret().encode(), str(value).encode(), hashlib.sha256).hexdigest()


def email_address(value):
    email = str(value or "").strip().lower()
    if len(email) > 254 or not re.fullmatch(
        r"[a-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}",
        email,
    ):
        raise ValueError("Укажите корректный адрес электронной почты.")
    return email


def password_hash(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("Пароль должен содержать от 8 до 128 символов.")
    salt = secrets.token_bytes(16)
    value = hashlib.scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=67108864
    )
    return f"scrypt$32768$8$1${salt.hex()}${value.hex()}"


def password_matches(password, stored):
    try:
        _, n, r, p, salt, expected = stored.split("$")
        if len(str(password)) > 128:
            return False
        actual = hashlib.scrypt(
            str(password).encode(),
            salt=bytes.fromhex(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=67108864,
        )
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def throttle(key, maximum=8):
    with connect() as c:
        row = c.execute(
            """INSERT INTO auth_limits(key,attempts,until_at) VALUES(%s,1,now()+interval '15 minutes')
            ON CONFLICT(key) DO UPDATE SET attempts=CASE WHEN auth_limits.until_at<now() THEN 1 ELSE auth_limits.attempts+1 END,
            until_at=CASE WHEN auth_limits.until_at<now() THEN now()+interval '15 minutes' ELSE auth_limits.until_at END
            RETURNING attempts""",
            (digest(key),),
        ).fetchone()
    if row["attempts"] > maximum:
        raise ValueError("Слишком много попыток. Повторите через 15 минут.")


def register(name, email, password, confirmation, remote="local"):
    throttle("register:" + remote, 10)
    name = str(name).strip()
    if not 1 <= len(name) <= 160:
        raise ValueError("Имя должно содержать от 1 до 160 символов.")
    email = email_address(email)
    if password != confirmation:
        raise ValueError("Пароли не совпадают.")
    hashed = password_hash(password)
    try:
        with connect() as c:
            c.execute("SELECT pg_advisory_xact_lock(7211286)")
            workspace = 1
            user = c.execute(
                """INSERT INTO accounts(workspace_id,name,email,password_hash,role) VALUES(%s,%s,%s,%s,'Пользователь')
                RETURNING id,workspace_id,name,email,role""",
                (workspace, name, email, hashed),
            ).fetchone()
            marker = actor.set(user)
            try:
                record(c, "Регистрация", "Профиль", user["id"])
            finally:
                actor.reset(marker)
    except psycopg.errors.UniqueViolation:
        raise ValueError(
            "Не удалось зарегистрироваться. Проверьте данные или восстановите доступ."
        ) from None
    return user


def login(email, password, remote="local"):
    throttle("login-ip:" + remote, 40)
    email = email_address(email)
    throttle("login-email:" + email)
    with connect() as c:
        user = c.execute("SELECT * FROM accounts WHERE email=%s", (email,)).fetchone()
    dummy = "scrypt$32768$8$1$" + "11" * 16 + "$" + "00" * 64
    if (
        not password_matches(password, user["password_hash"] if user else dummy)
        or not user
        or user["disabled"]
    ):
        raise ValueError("Не удалось войти. Проверьте почту и пароль.")
    token = secrets.token_urlsafe(40)
    with connect() as c:
        c.execute(
            "INSERT INTO web_sessions(token_hash,user_id) VALUES(%s,%s)",
            (digest(token), user["id"]),
        )
        c.execute(
            "DELETE FROM auth_limits WHERE key=%s", (digest("login-email:" + email),)
        )
    return token


def session_user(token):
    if not token or len(token) > 150:
        return None
    with connect() as c:
        return c.execute(
            """SELECT a.id,a.workspace_id,a.name,a.email,a.role,a.preferences,(SELECT count(*) FROM projects p WHERE p.workspace_id=a.workspace_id) AS project_count FROM accounts a JOIN web_sessions s ON s.user_id=a.id
            WHERE s.token_hash=%s AND s.expires_at>now() AND NOT a.disabled""",
            (digest(token),),
        ).fetchone()


def logout(token):
    with connect() as c:
        c.execute("DELETE FROM web_sessions WHERE token_hash=%s", (digest(token),))


def rename(user, name):
    name = str(name).strip()
    if not 1 <= len(name) <= 160:
        raise ValueError("Имя должно содержать от 1 до 160 символов.")
    with connect() as c:
        c.execute("UPDATE accounts SET name=%s WHERE id=%s", (name, user["id"]))
        record(c, "Изменение", "Профиль", user["id"])


def change_password(user, old, new, confirmation):
    throttle("password:" + str(user["id"]))
    if new != confirmation:
        raise ValueError("Пароли не совпадают.")
    hashed = password_hash(new)
    with connect() as c:
        current = c.execute(
            "SELECT password_hash FROM accounts WHERE id=%s FOR UPDATE", (user["id"],)
        ).fetchone()
        if not password_matches(old, current["password_hash"]):
            raise ValueError("Не удалось изменить пароль. Проверьте текущий пароль.")
        c.execute(
            "UPDATE accounts SET password_hash=%s WHERE id=%s", (hashed, user["id"])
        )
        c.execute("DELETE FROM web_sessions WHERE user_id=%s", (user["id"],))
        record(c, "Смена пароля", "Профиль", user["id"])


def request_code(email, purpose="reset", user=None, remote="local"):
    from .mail import send_message, mail_settings

    mail_settings()  # same configuration error regardless of account existence
    throttle("code-ip:" + remote, 10)
    email = email_address(email)
    throttle("code-email:" + email, 4)
    with connect() as c:
        target = (
            user
            or c.execute("SELECT id FROM accounts WHERE email=%s", (email,)).fetchone()
        )
        if not target:
            return
        code = str(secrets.randbelow(100_000_000)).zfill(8)
        challenge = secrets.token_urlsafe(32)
        c.execute(
            "DELETE FROM auth_challenges WHERE user_id=%s AND purpose=%s",
            (target["id"], purpose),
        )
        c.execute(
            """INSERT INTO auth_challenges(id,user_id,purpose,destination,code_hash) VALUES(%s,%s,%s,%s,%s)""",
            (challenge, target["id"], purpose, email, digest(challenge + code)),
        )
    try:
        send_message(
            email,
            "RELOAD · подтверждение",
            f"Код подтверждения: {code}\nОн действует десять минут. Никому не сообщайте код.",
        )
    except Exception:
        with connect() as c:
            c.execute("DELETE FROM auth_challenges WHERE id=%s", (challenge,))
        raise


def confirm_code(email, code, purpose="reset", user=None, new="", confirmation=""):
    email = email_address(email)
    if purpose == "reset":
        if new != confirmation:
            raise ValueError("Пароли не совпадают.")
        hashed = password_hash(new)
    valid = False
    try:
        with connect() as c:
            row = c.execute(
                """SELECT * FROM auth_challenges WHERE destination=%s AND purpose=%s AND (%s::bigint IS NULL OR user_id=%s)
                ORDER BY expires_at DESC LIMIT 1 FOR UPDATE""",
                (
                    email,
                    purpose,
                    user["id"] if user else None,
                    user["id"] if user else None,
                ),
            ).fetchone()
            if row:
                c.execute(
                    "UPDATE auth_challenges SET attempts=attempts+1 WHERE id=%s",
                    (row["id"],),
                )
                valid = (
                    row["attempts"] < 5
                    and row["expires_at"] > datetime.now(timezone.utc)
                    and hmac.compare_digest(
                        row["code_hash"], digest(row["id"] + str(code))
                    )
                )
                valid = valid and (
                    purpose == "reset" or (user and row["user_id"] == user["id"])
                )
                if valid:
                    if purpose == "reset":
                        c.execute(
                            "UPDATE accounts SET password_hash=%s WHERE id=%s",
                            (hashed, row["user_id"]),
                        )
                        c.execute(
                            "DELETE FROM web_sessions WHERE user_id=%s",
                            (row["user_id"],),
                        )
                    else:
                        c.execute(
                            "UPDATE accounts SET email=%s WHERE id=%s",
                            (email, row["user_id"]),
                        )
                    c.execute(
                        "DELETE FROM auth_challenges WHERE user_id=%s",
                        (row["user_id"],),
                    )
    except psycopg.errors.UniqueViolation:
        raise ValueError("Этот адрес недоступен. Укажите другой.") from None
    if not valid:
        raise ValueError("Код неверен, истёк или исчерпан лимит попыток.")


def require_owner():
    user = actor.get()
    if not user:
        raise ValueError("Войдите в аккаунт владельца.")
    with connect() as c:
        allowed = c.execute(
            "SELECT 1 FROM accounts WHERE id=%s AND role='Владелец' AND NOT disabled",
            (user["id"],),
        ).fetchone()
    if not allowed:
        raise ValueError("Эта настройка доступна только владельцу приложения.")
    return user


def list_accounts():
    require_owner()
    with connect() as c:
        return c.execute(
            "SELECT id,name,email,role,workspace_id,disabled,created_at FROM accounts ORDER BY id"
        ).fetchall()


def set_account_access(key, disabled):
    require_owner()
    with connect() as c:
        row = c.execute(
            "UPDATE accounts SET disabled=%s WHERE id=%s AND role<>'Владелец' RETURNING id",
            (bool(disabled), int(key)),
        ).fetchone()
        if not row:
            raise ValueError(
                "Владельца нельзя заблокировать; выберите обычного пользователя."
            )
        if disabled:
            c.execute("DELETE FROM web_sessions WHERE user_id=%s", (int(key),))
        record(c, "Блокировка" if disabled else "Разблокировка", "Пользователь", key)


def save_preferences(preferences):
    user = actor.get()
    if not user:
        raise ValueError("Войдите в аккаунт.")
    if set(preferences) - {"text_scale", "reduce_motion", "density"}:
        raise ValueError("Неизвестная настройка профиля.")
    if preferences.get("text_scale", 100) not in (90, 100, 110, 125):
        raise ValueError("Выберите размер текста из списка.")
    if preferences.get("density", "comfortable") not in ("comfortable", "compact"):
        raise ValueError("Выберите плотность интерфейса.")
    if type(preferences.get("reduce_motion", False)) is not bool:
        raise ValueError("Проверьте настройку анимации.")
    from psycopg.types.json import Jsonb

    with connect() as c:
        c.execute(
            "UPDATE accounts SET preferences=%s WHERE id=%s",
            (Jsonb(preferences), user["id"]),
        )
        record(c, "Настройки", "Профиль", user["id"])
    return preferences
