from .theme import ui_button
from html import escape
from nicegui import ui
from reload_app.web.context import web_io
from reload_app.services import accounts
from .theme import shell, section, notify_error


@ui.page("/profile")
async def profile():
    shell(
        "/profile",
        "Личный профиль",
        "Ваши данные и безопасность рабочего пространства.",
    )
    user = ui.context.client.reload_user
    with ui.grid(columns=2).classes("w-full max-lg:grid-cols-1 gap-6 items-start"):
        with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
            section("Данные профиля")
            name = (
                ui.input("Имя", value=user["name"])
                .props("outlined maxlength=160")
                .classes("w-full")
            )
            ui.label(user["email"]).classes("reload-muted")
            ui.label("Роль · " + user["role"]).classes("helper")

            async def save():
                try:
                    await web_io(accounts.rename, user, name.value)
                    ui.navigate.reload()
                except ValueError as error:
                    notify_error(error)

            ui_button("Сохранить изменения", on_click=save).props(
                "unelevated text-color=black"
            )
        with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
            section("Смена пароля", "После изменения все сеансы будут завершены.")
            old = (
                ui.input("Текущий пароль", password=True, password_toggle_button=True)
                .props("outlined autocomplete=current-password")
                .classes("w-full")
            )
            new = (
                ui.input(
                    "Новый пароль · от 8 символов",
                    password=True,
                    password_toggle_button=True,
                )
                .props("outlined autocomplete=new-password")
                .classes("w-full")
            )
            confirm = (
                ui.input("Повторите новый пароль", password=True)
                .props("outlined autocomplete=new-password")
                .classes("w-full")
            )

            async def change():
                try:
                    await web_io(
                        accounts.change_password,
                        user,
                        old.value,
                        new.value,
                        confirm.value,
                    )
                    ui.navigate.to("/login?changed=1")
                except ValueError as error:
                    notify_error(error)

            ui_button("Изменить пароль", on_click=change).props("outline")
        with ui.card().props("flat bordered").classes("w-full p-6 gap-4"):
            section(
                "Новая электронная почта",
                "Изменение вступит в силу после подтверждения нового адреса.",
            )
            email = (
                ui.input("Новый адрес", value="")
                .props("outlined type=email")
                .classes("w-full")
            )
            code = (
                ui.input("Код из письма")
                .props("outlined inputmode=numeric maxlength=8")
                .classes("w-full")
            )

            async def send_code():
                button.disable()
                try:
                    await web_io(accounts.request_code, email.value, "email", user)
                    ui.notify("Почтовый сервер принял письмо с кодом.", type="positive")
                except ValueError as error:
                    notify_error(error)
                finally:
                    button.enable()

            async def confirm_email():
                try:
                    await web_io(
                        accounts.confirm_code, email.value, code.value, "email", user
                    )
                    ui.navigate.reload()
                except ValueError as error:
                    notify_error(error)

            with ui.row():
                button = ui_button("Получить код", on_click=send_code).props("outline")
                ui_button("Подтвердить адрес", on_click=confirm_email).props("flat")
    csrf = ui.context.client.request.cookies.get("reload_csrf", "")
    ui.html(
        f'<form action="/auth/logout" method="post"><input type="hidden" name="csrf" value="{escape(csrf, quote=True)}"><button class="q-btn q-btn--outline q-btn--rectangle q-btn--actionable px-5" style="color:var(--danger);background:transparent;border:1px solid var(--border-strong)">Выйти из аккаунта</button></form>',
        sanitize=False,
    )
