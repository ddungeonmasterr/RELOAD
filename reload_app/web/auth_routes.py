"""Native HTML forms with server-side validation and CSRF protected POSTs."""

from html import escape
from urllib.parse import urlencode
import psycopg
from fastapi import Request
from starlette.responses import HTMLResponse, RedirectResponse
from nicegui import app, run
from reload_app.services import accounts
from reload_app.views.theme import APPEARANCE_SCRIPT, STYLE, brand_html
from .security import COOKIE

FIELDS = {
    "login": [
        ("email", "Электронная почта", "email"),
        ("password", "Пароль", "password"),
    ],
    "register": [
        ("name", "Ваше имя", "text"),
        ("email", "Электронная почта", "email"),
        ("password", "Пароль · от 8 символов", "password"),
        ("confirmation", "Повторите пароль", "password"),
    ],
    "forgot": [("email", "Электронная почта", "email")],
    "reset": [
        ("email", "Электронная почта", "email"),
        ("code", "Код из письма", "text"),
        ("password", "Новый пароль · от 8 символов", "password"),
        ("confirmation", "Повторите пароль", "password"),
    ],
}
TITLES = {
    "login": ("С возвращением", "Войти"),
    "register": ("Создайте аккаунт", "Создать аккаунт"),
    "forgot": ("Восстановление доступа", "Получить код"),
    "reset": ("Новый пароль", "Сохранить пароль"),
}
ERRORS = {
    "invalid": "Не удалось выполнить действие. Проверьте поля и повторите.",
    "credentials": "Не удалось войти. Проверьте почту и пароль.",
    "mail": "Почтовый сервис не настроен или не подтвердил отправку. Обратитесь к владельцу приложения.",
    "limit": "Слишком много попыток. Повторите через 15 минут.",
    "password": "Пароль должен содержать от 8 до 128 символов; подтверждение должно совпадать.",
    "code": "Код неверен, истёк или исчерпан лимит попыток.",
    "duplicate": "Не удалось зарегистрироваться. Проверьте данные или восстановите доступ.",
}


def form_html(kind, csrf, error="", note=""):
    title, button = TITLES[kind]
    fields = ""
    for name, label, typ in FIELDS[kind]:
        autocomplete = (
            "current-password"
            if kind == "login" and typ == "password"
            else "new-password"
            if typ == "password"
            else "one-time-code"
            if name == "code"
            else name
        )
        attrs = (
            ' minlength="8" maxlength="128"'
            if typ == "password" and kind != "login"
            else ' maxlength="254"'
        )
        fields += f'<label for="{name}">{label}</label><input id="{name}" name="{name}" type="{typ}" autocomplete="{autocomplete}" required{attrs}>'
    return f'''<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · RELOAD</title><link rel="icon" type="image/svg+xml" href="/assets/icons/reload-layers.svg">{APPEARANCE_SCRIPT}<style>{STYLE}</style></head><body>
    <main class="auth-wrap"><section class="auth-story">{brand_html("/login")}<h1>От первого брифа<br>до готового проекта.</h1><p>Заказы, сроки и решения — в одном рабочем пространстве вашей студии.</p><footer>Работайте последовательно.<br>Принимайте решения на основе данных.</footer></section>
    <section class="auth-main"><div class="auth-form"><div class="auth-mobile-brand">{brand_html("/login")}</div><h2>{title}</h2><p>{"После регистрации вам доступны общие заказы дизайн-студии." if kind == "register" else "Ваши проекты и команда — по одну сторону экрана."}</p>
    {'<div class="auth-error" role="alert">' + escape(ERRORS.get(error, ERRORS["invalid"])) + "</div>" if error else ""}
    {'<div class="auth-note" role="status">' + escape(note) + "</div>" if note else ""}
    <form action="/auth/{kind}" method="post"><input type="hidden" name="csrf" value="{escape(csrf, quote=True)}">{fields}<button type="submit">{button}</button></form><div class="auth-links"><a href="/login">Вход</a><a href="/register">Регистрация</a><a href="/forgot">Забыли пароль?</a></div></div></section></main></body></html>'''


def redirect(path, error=""):
    return RedirectResponse(
        path + ("?" + urlencode({"error": error}) if error else ""), 303
    )


def cookie_login(response, token, request):
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=43200,
    )
    return response


def error_code(error):
    text = str(error)
    if "Слишком" in text:
        return "limit"
    if "Парол" in text or "Парол" in text.capitalize():
        return "password"
    if "зарегистр" in text:
        return "duplicate"
    if "Код" in text:
        return "code"
    return "invalid"


def setup():
    for kind in FIELDS:

        async def page(request: Request, kind=kind):
            note = (
                "Если аккаунт существует и сервис доступен, код отправлен. Введите его на странице нового пароля."
                if request.query_params.get("sent")
                else "Пароль обновлён. Войдите с новым паролем."
                if request.query_params.get("changed")
                else ""
            )
            return HTMLResponse(
                form_html(
                    kind,
                    request.state.csrf,
                    request.query_params.get("error", ""),
                    note,
                )
            )

        app.add_api_route("/" + kind, page, methods=["GET"], include_in_schema=False)

    @app.post("/auth/register")
    async def register(request: Request):
        values = await request.form()
        try:
            await run.io_bound(
                accounts.register,
                values.get("name"),
                values.get("email"),
                values.get("password"),
                values.get("confirmation"),
                request.client.host,
            )
            token = await run.io_bound(
                accounts.login,
                values.get("email"),
                values.get("password"),
                request.client.host,
            )
            return cookie_login(redirect("/"), token, request)
        except ValueError as error:
            return redirect("/register", error_code(error))
        except psycopg.Error:
            return HTMLResponse("База недоступна. Повторите позже.", 503)

    @app.post("/auth/login")
    async def login(request: Request):
        values = await request.form()
        try:
            token = await run.io_bound(
                accounts.login,
                values.get("email"),
                values.get("password"),
                request.client.host,
            )
            return cookie_login(redirect("/"), token, request)
        except ValueError as error:
            return redirect(
                "/login", "limit" if "Слишком" in str(error) else "credentials"
            )

    @app.post("/auth/logout")
    async def logout(request: Request):
        await run.io_bound(accounts.logout, request.cookies.get(COOKIE, ""))
        response = redirect("/login")
        response.delete_cookie(COOKIE)
        return response

    @app.post("/auth/forgot")
    async def forgot(request: Request):
        values = await request.form()
        try:
            await run.io_bound(
                accounts.request_code,
                values.get("email"),
                "reset",
                None,
                request.client.host,
            )
            return RedirectResponse("/reset?sent=1", 303)
        except ValueError as error:
            return redirect(
                "/forgot",
                "mail"
                if "сервис" in str(error) or "SMTP" in str(error)
                else error_code(error),
            )

    @app.post("/auth/reset")
    async def reset(request: Request):
        values = await request.form()
        try:
            await run.io_bound(
                accounts.confirm_code,
                values.get("email"),
                values.get("code"),
                "reset",
                None,
                values.get("password"),
                values.get("confirmation"),
            )
            return RedirectResponse("/login?changed=1", 303)
        except ValueError as error:
            return redirect("/reset", error_code(error))
