"""Native account flows. Passwords and codes are never written to local UI state."""

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QLineEdit,
    QFormLayout,
    QScrollArea,
    QApplication,
)
from reload_app.services import accounts
from .common import Jobs, button, label, icon
from .tokens import install_font, saved_theme, set_theme, stylesheet
from .components import clear
from .password_field import PasswordEdit


class AuthWindow(QMainWindow):
    authenticated = Signal(str, object)

    def __init__(self):
        super().__init__()
        install_font()
        self.setWindowTitle("RELOAD · Вход в рабочее пространство")
        set_theme(saved_theme())
        self.setWindowIcon(icon("reload-layers", "accent", 24))
        available = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        self.resize(
            min(1280, available.width() - 32), min(840, available.height() - 48)
        )
        self.setMinimumSize(
            min(960, available.width() - 32), min(600, available.height() - 48)
        )
        self.setStyleSheet(stylesheet())
        self.jobs = Jobs(self)
        self.jobs.busy.connect(self.set_busy)
        self.mode = "login"
        self.fields = {}
        outer = QWidget()
        self.setCentralWidget(outer)
        row = QHBoxLayout(outer)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        aside = QFrame()
        self.aside = aside
        aside.setObjectName("authAside")
        aside.setMinimumWidth(400)
        av = QVBoxLayout(aside)
        av.setContentsMargins(48, 44, 48, 44)
        av.setSpacing(24)
        brand = QHBoxLayout()
        logo = label("", "brandMark")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(34, 34)
        logo.setPixmap(icon("reload-layers", "accent", 24).pixmap(24, 24))
        brand.addWidget(logo)
        brand.addWidget(label("RELOAD", "brand"))
        brand.addStretch()
        av.addLayout(brand)
        av.addWidget(label("Дизайн-студия", "muted"))
        av.addStretch()
        av.addWidget(label("Сроки под контролем.\nРешения — по делу.", "authTitle"))
        av.addWidget(
            label(
                "Заказы, команда и аналитика\nв одном рабочем пространстве.", "authBody"
            )
        )
        av.addStretch()
        av.addWidget(label("Python · PostgreSQL · защищённый сеанс", "muted"))
        row.addWidget(aside, 1)
        form_area = QWidget()
        fv = QVBoxLayout(form_area)
        fv.setContentsMargins(40, 40, 40, 40)
        fv.addStretch()
        self.form = QWidget()
        self.form.setMinimumWidth(390)
        self.form.setMaximumWidth(470)
        self.form_layout = QVBoxLayout(self.form)
        self.form_layout.setContentsMargins(0, 0, 0, 0)
        self.form_layout.setSpacing(16)
        fv.addWidget(self.form, 0, Qt.AlignHCenter)
        fv.addStretch()
        right_scroll = QScrollArea()
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right_scroll.setWidget(form_area)
        row.addWidget(right_scroll, 1)
        self.switch("login")

    def switch(self, mode):
        if self.jobs.threads:
            return
        self.mode = mode
        self.fields = {}
        clear(self.form_layout)
        title = {
            "login": "С возвращением",
            "register": "Создайте аккаунт",
            "forgot": "Восстановление доступа",
            "reset": "Новый пароль",
        }[mode]
        self.form_layout.addWidget(label(title, "title"))
        self.form_layout.addWidget(
            label(
                "Войдите, чтобы продолжить работу."
                if mode == "login"
                else "После регистрации вам доступны общие заказы дизайн-студии."
                if mode == "register"
                else "Для отправки кода нужен настроенный почтовый сервис.",
                "muted",
            )
        )
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setSpacing(10)
        self.form_layout.addLayout(form)
        definitions = {
            "login": [("email", "Электронная почта"), ("password", "Пароль")],
            "register": [
                ("name", "Ваше имя"),
                ("email", "Электронная почта"),
                ("password", "Пароль · от 8 символов"),
                ("confirmation", "Повторите пароль"),
            ],
            "forgot": [("email", "Электронная почта")],
            "reset": [
                ("email", "Электронная почта"),
                ("code", "Восемь цифр из письма"),
                ("password", "Новый пароль · от 8 символов"),
                ("confirmation", "Повторите пароль"),
            ],
        }
        for key, title in definitions[mode]:
            item = (
                PasswordEdit() if key in ("password", "confirmation") else QLineEdit()
            )
            item.setAccessibleName(title)
            item.setMinimumHeight(44)
            item.setMaxLength(128 if key in ("password", "confirmation") else 254)
            if key in ("password", "confirmation"):
                item.setEchoMode(QLineEdit.Password)
            if key == "email":
                item.setPlaceholderText("name@example.com")
            if key == "code":
                item.setMaxLength(8)
            self.fields[key] = item
            form.addRow(title, item)
            form.labelForField(item).setObjectName("caption")
        self.message = label("", "dangerText")
        self.message.setAccessibleName("Сообщение формы")
        self.form_layout.addWidget(self.message)
        self.submit_button = button(
            {
                "login": "Войти",
                "register": "Создать аккаунт",
                "forgot": "Отправить код",
                "reset": "Сохранить пароль",
            }[mode],
            self.submit,
        )
        self.submit_button.setMinimumHeight(46)
        self.form_layout.addWidget(self.submit_button)
        self.links = []
        for text, destination in (
            [("Создать аккаунт", "register"), ("Забыли пароль?", "forgot")]
            if mode == "login"
            else [("Вернуться ко входу", "login")]
        ):
            link = button(
                text,
                lambda checked=False, m=destination: self.switch(m),
                True,
                variant="ghost",
            )
            self.form_layout.addWidget(link)
            self.links.append(link)
        for item in self.fields.values():
            item.returnPressed.connect(self.submit)
        next(iter(self.fields.values())).setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "aside"):
            self.aside.setVisible(self.width() >= 1100)

    def set_busy(self, busy):
        for item in [self.submit_button, *self.links, *self.fields.values()]:
            item.setEnabled(not busy)
        if busy:
            self.message.setText("Выполняется операция…")

    def submit(self):
        if self.jobs.threads:
            return
        values = {key: item.text() for key, item in self.fields.items()}
        mode = self.mode

        def operation():
            if mode == "register":
                accounts.register(
                    values["name"],
                    values["email"],
                    values["password"],
                    values["confirmation"],
                )
            if mode in ("login", "register"):
                token = accounts.login(values["email"], values["password"])
                return token, accounts.session_user(token)
            if mode == "forgot":
                accounts.request_code(values["email"])
                return None
            accounts.confirm_code(
                values["email"],
                values["code"],
                new=values["password"],
                confirmation=values["confirmation"],
            )
            return None

        def done(result):
            if mode in ("login", "register"):
                for key in ("password", "confirmation"):
                    if key in self.fields:
                        self.fields[key].clear()
                self.authenticated.emit(*result)
            elif mode == "forgot":
                self.switch("reset")
                self.fields["email"].setText(values["email"])
                self.message.setText(
                    "Если аккаунт существует, почтовый сервер принял письмо с кодом."
                )
            else:
                self.switch("login")
                self.message.setText("Пароль изменён. Войдите с новым паролем.")

        self.jobs.run(operation, done, self.message.setText)

    def closeEvent(self, event):
        if self.jobs.threads:
            self.message.setText("Дождитесь завершения операции.")
            event.ignore()
        else:
            event.accept()
