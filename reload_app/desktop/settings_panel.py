"""In-app preferences and owner-controlled connections and account access."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QCheckBox,
    QScrollArea,
    QFrame,
    QTabWidget,
    QLineEdit,
    QMessageBox,
    QTableWidgetItem,
)
from .numeric_fields import QSpinBox
from .components import ChoiceBox
from reload_app.services import accounts, settings
from .common import card, label, button, grid
from .password_field import PasswordEdit
from .gmail_setup import suggested_sender


def tab_page(tabs, title):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("transparent")
    scroll.setWidget(content)
    layout = QVBoxLayout(content)
    layout.setContentsMargins(16, 20, 16, 20)
    layout.setSpacing(20)
    layout.setAlignment(Qt.AlignTop)
    tabs.addTab(scroll, title)
    return layout


def form_field(form, title, widget=None):
    widget = widget if widget is not None else QLineEdit()
    widget.setAccessibleName(title)
    form.addRow(title, widget)
    form.labelForField(widget).setObjectName("caption")
    return widget


def form_layout():
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.WrapAllRows)
    form.setVerticalSpacing(10)
    form.setHorizontalSpacing(16)
    return form


class SettingsPanel(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.buttons = []
        self.loaded = False
        self.is_owner = (owner.user or {}).get("role") == "Владелец"
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        prefs = tab_page(self.tabs, "Вид и поведение")
        pane, v = card("Ваш интерфейс")
        prefs.addWidget(pane)
        form = form_layout()
        v.addLayout(form)
        self.scale = ChoiceBox()
        for n in [90, 100, 110, 125]:
            self.scale.addItem(f"{n}%", n)
        self.density = ChoiceBox()
        self.density.addItem("Комфортная", "comfortable")
        self.density.addItem("Плотная", "compact")
        form_field(form, "Размер текста", self.scale)
        form_field(form, "Плотность", self.density)
        self.motion = QCheckBox("Уменьшить анимацию")
        v.addWidget(self.motion)
        b = button("Применить и сохранить", self.save_preferences)
        v.addWidget(b)
        self.buttons.append(b)
        prefs.addWidget(
            label(
                "Настройки сохраняются в вашем профиле и применяются при следующем входе.",
                "muted",
            )
        )
        self.apply_fields((owner.user or {}).get("preferences", {}))
        if self.is_owner:
            self.build_admin()
        else:
            prefs.addWidget(
                label(
                    "Подключения и управление аккаунтами доступны единственному владельцу приложения. Вы можете менять собственный профиль и оформление.",
                    "muted",
                )
            )
        self.message = label("", "muted")
        root.addWidget(self.message)

    def apply_fields(self, prefs):
        self.scale.setCurrentIndex(
            max(0, self.scale.findData(prefs.get("text_scale", 100)))
        )
        self.density.setCurrentIndex(
            max(0, self.density.findData(prefs.get("density", "comfortable")))
        )
        self.motion.setChecked(prefs.get("reduce_motion", False))

    def save_preferences(self):
        prefs = {
            "text_scale": self.scale.currentData(),
            "density": self.density.currentData(),
            "reduce_motion": self.motion.isChecked(),
        }

        def done(value):
            self.owner.user["preferences"] = value
            self.owner.apply_preferences(value)
            self.message.setText("Ваше оформление сохранено.")

        self.owner.jobs.run(
            lambda: accounts.save_preferences(prefs), done, self.message.setText
        )

    def build_admin(self):
        layout = tab_page(self.tabs, "Почта и ИИ")
        mail, v = card("Отправка отчётов")
        layout.addWidget(mail)
        f = form_layout()
        v.addLayout(f)
        self.mail_card = mail
        self.provider = ChoiceBox()
        self.provider.addItems(["Gmail", "Другой сервер SMTP"])
        form_field(f, "Почтовый сервис", self.provider)
        self.smtp_from = form_field(f, "Адрес отправителя")
        self.smtp_from.setPlaceholderText("name@gmail.com")
        self.manual = QWidget()
        self.manual.setObjectName("transparent")
        f = form_layout()
        self.manual.setLayout(f)
        f.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.manual)
        self.smtp_host = form_field(f, "Сервер SMTP")
        self.smtp_port = QSpinBox()
        self.smtp_port.setRange(1, 65535)
        self.smtp_port.setValue(587)
        form_field(f, "Порт", self.smtp_port)
        self.smtp_mode = ChoiceBox()
        self.smtp_mode.addItem("STARTTLS · обычно порт 587", False)
        self.smtp_mode.addItem("SSL/TLS · обычно порт 465", True)
        form_field(f, "Защита соединения", self.smtp_mode)
        self.smtp_user = form_field(f, "Логин SMTP")
        self.smtp_mode.activated.connect(
            lambda index: self.smtp_port.setValue(465 if index else 587)
        )
        f = form_layout()
        v.addLayout(f)
        self.smtp_password = form_field(f, "Пароль приложения", PasswordEdit())
        self.smtp_clear = QCheckBox("Удалить сохранённый пароль")
        v.addWidget(self.smtp_clear)
        self.gmail_hint = label(
            "Включите двухэтапную аутентификацию в Google и создайте пароль приложения для RELOAD. Вставьте 16 символов в поле выше. Обычный пароль Google сюда вводить не нужно.",
            "muted",
        )
        v.addWidget(self.gmail_hint)
        row = QHBoxLayout()
        self.gmail_link = button("Создать пароль в Google", self.open_google, True)
        row.addWidget(self.gmail_link)
        verify = button("Проверить и сохранить", self.connect_mail)
        row.addWidget(verify)
        self.buttons.append(verify)
        v.addLayout(row)
        self.provider.currentIndexChanged.connect(self.set_provider)
        self.set_provider()
        api, va = card("Внешний ИИ")
        layout.addWidget(api)
        fa = form_layout()
        va.addLayout(fa)
        self.api_model = form_field(fa, "Модель")
        self.api_key = form_field(fa, "API-ключ", PasswordEdit())
        self.api_key.setMaxLength(512)
        self.api_clear = QCheckBox("Удалить сохранённый ключ")
        va.addWidget(self.api_clear)
        va.addWidget(
            label(
                "Ключ и пароль хранятся зашифрованно вне папки проекта. Пустое поле сохраняет прежний секрет. Отправка данных в ИИ по-прежнему требует согласия в разделе анализа.",
                "muted",
            )
        )
        row = QHBoxLayout()
        for title, callback, secondary in [
            ("Загрузить настройки", self.load, True),
            ("Сохранить подключения", self.save_connections, False),
        ]:
            b = button(title, callback, secondary)
            row.addWidget(b)
            self.buttons.append(b)
        layout.addLayout(row)
        database = tab_page(self.tabs, "PostgreSQL")
        frame, vd = card("Подключение к базе")
        database.addWidget(frame)
        fd = form_layout()
        vd.addLayout(fd)
        self.db_host = form_field(fd, "Сервер")
        self.db_port = QSpinBox()
        self.db_port.setRange(1, 65535)
        self.db_port.setValue(5432)
        form_field(fd, "Порт", self.db_port)
        self.db_name = form_field(fd, "База данных")
        self.db_user = form_field(fd, "Пользователь PostgreSQL")
        self.db_password = form_field(fd, "Пароль базы", PasswordEdit())
        vd.addWidget(
            label(
                "Смена базы применяется только после перезапуска. Заказы и аккаунты между базами автоматически не переносятся.",
                "muted",
            )
        )
        row = QHBoxLayout()
        for title, callback in [
            ("Проверить подключение", self.test_database),
            ("Сохранить для перезапуска", self.save_database),
        ]:
            b = button(title, callback, True)
            row.addWidget(b)
            self.buttons.append(b)
        vd.addLayout(row)
        users = tab_page(self.tabs, "Пользователи")
        users.addWidget(label("Один владелец, отдельные обычные аккаунты", "section"))
        users.addWidget(
            label(
                "Блокировка завершает сеансы пользователя. Владельца нельзя заблокировать или создать повторно.",
                "muted",
            )
        )
        self.users = grid(["Имя", "Почта", "Роль", "Пространство", "Доступ"])
        self.users.setMinimumHeight(260)
        users.addWidget(self.users)
        row = QHBoxLayout()
        for title, callback in [
            ("Обновить список", self.load_users),
            ("Заблокировать", lambda: self.access(True)),
            ("Разблокировать", lambda: self.access(False)),
        ]:
            b = button(title, callback, True)
            row.addWidget(b)
            self.buttons.append(b)
        users.addLayout(row)

    def open_google(self):
        if not QDesktopServices.openUrl(
            QUrl("https://myaccount.google.com/apppasswords")
        ):
            self.message.setText(
                "Откройте в браузере myaccount.google.com/apppasswords"
            )

    def set_provider(self, *_):
        gmail = self.provider.currentIndex() == 0
        self.manual.setVisible(not gmail)
        self.gmail_hint.setVisible(gmail)
        self.gmail_link.setVisible(gmail)
        self.smtp_from.setPlaceholderText(
            "name@gmail.com" if gmail else "name@example.org"
        )
        self.smtp_password.clear()
        self.smtp_password.reveal_action.setChecked(False)

    def load(self):
        if not self.is_owner or getattr(self, "loading", False):
            return

        self.loading = True
        self.mail_card.setEnabled(False)

        def finished():
            self.loading = False
            self.mail_card.setEnabled(True)

        def failed(message):
            finished()
            self.message.setText(message)

        def done(data):
            finished()
            m = data["mail"]
            db = data["database"]
            for field, key in [
                (self.smtp_host, "host"),
                (self.smtp_user, "user"),
                (self.smtp_from, "from"),
            ]:
                field.setText(str(m.get(key, "")))
            self.smtp_port.setValue(int(m.get("port", 587)))
            self.smtp_mode.setCurrentIndex(1 if m.get("ssl") else 0)
            gmail = not any(m.get(k) for k in ("host", "user", "from")) or (
                m.get("host") == "smtp.gmail.com"
                and m.get("user") == m.get("from")
                and m.get("port") == 587
                and not m.get("ssl")
            )
            self.provider.setCurrentIndex(0 if gmail else 1)
            if gmail and not self.smtp_from.text():
                address = suggested_sender() or self.owner.user.get("email", "")
                if address.lower().endswith("@gmail.com"):
                    self.smtp_from.setText(address)
            self.smtp_clear.setChecked(False)
            self.api_clear.setChecked(False)
            self.smtp_clear.setVisible(data["smtp_password_saved"])
            self.smtp_password.reveal_action.setChecked(False)
            self.smtp_password.clear()
            self.smtp_password.setPlaceholderText(
                "Сохранён · оставьте пустым, чтобы не менять"
                if data["smtp_password_saved"]
                else "Введите пароль приложения"
            )
            self.api_model.setText(data["api_model"])
            self.api_key.clear()
            self.api_key.setPlaceholderText(
                "Сохранён · оставьте пустым, чтобы не менять"
                if data["api_key_saved"]
                else "Введите ключ API"
            )
            self.db_host.setText(str(db.get("host", "127.0.0.1")))
            self.db_port.setValue(int(db.get("port") or 5432))
            self.db_name.setText(str(db.get("dbname", "reload")))
            self.db_user.setText(str(db.get("user", "reload_app")))
            self.message.setText(
                "Настройки загружены. Сохранённые секреты не отображаются."
            )
            self.loaded = True

        self.owner.jobs.run(settings.owner_settings, done, failed)

    def mail_fields(self):
        gmail = self.provider.currentIndex() == 0
        sender = self.smtp_from.text().strip().lower()
        blank = gmail and not sender and not self.smtp_password.text()
        return {
            "host": ("" if blank else "smtp.gmail.com")
            if gmail
            else self.smtp_host.text(),
            "port": 587 if gmail else self.smtp_port.value(),
            "user": sender if gmail else self.smtp_user.text(),
            "from": sender,
            "ssl": False if gmail else self.smtp_mode.currentData(),
            "password": self.smtp_password.text(),
            "clear_password": self.smtp_clear.isChecked(),
        }

    def test_mail(self):
        from reload_app.services.mail import test_connection

        mail = self.mail_fields()

        def operation():
            accounts.require_owner()
            return test_connection(
                settings.mail_profile(
                    mail, settings.connection_credentials().get("mail", {})
                )
            )

        self.message.setText("Проверяем параметры SMTP…")
        self.owner.jobs.run(operation, self.message.setText, self.message.setText)

    def connect_mail(self):
        if self.owner.jobs.threads:
            return
        mail = self.mail_fields()
        if mail["clear_password"]:
            self.message.setText(
                "Чтобы удалить пароль, нажмите «Сохранить подключения» внизу."
            )
            return
        if not mail["from"]:
            self.message.setText("Укажите почту отправителя.")
            self.smtp_from.setFocus()
            return
        self.message.setText("Проверяем вход на почтовый сервер…")
        self.mail_card.setEnabled(False)

        def done(message):
            self.mail_card.setEnabled(True)
            self.smtp_password.clear()
            self.smtp_password.reveal_action.setChecked(False)
            self.smtp_password.setPlaceholderText(
                "Сохранён · оставьте пустым, чтобы не менять"
            )
            self.smtp_clear.show()
            self.message.setText(message)

        def failed(message):
            self.mail_card.setEnabled(True)
            self.message.setText(message)

        self.owner.jobs.run(lambda: settings.verify_and_save_mail(mail), done, failed)

    def save_connections(self):
        mail = self.mail_fields()
        api = {
            "model": self.api_model.text(),
            "key": self.api_key.text(),
            "clear_key": self.api_clear.isChecked(),
        }

        def done(_):
            self.smtp_password.clear()
            self.smtp_password.reveal_action.setChecked(False)
            self.api_key.clear()
            self.api_key.reveal_action.setChecked(False)
            if mail["clear_password"] or mail["password"]:
                saved = bool(mail["password"]) and not mail["clear_password"]
                self.smtp_clear.setVisible(saved)
                self.smtp_password.setPlaceholderText(
                    "Сохранён" if saved else "Введите пароль приложения"
                )
            self.smtp_clear.setChecked(False)
            self.api_clear.setChecked(False)
            self.message.setText(
                "Подключения сохранены. Реальную доставку проверяйте через отправку отчёта."
            )

        self.owner.jobs.run(
            lambda: settings.save_connections(mail, api), done, self.message.setText
        )

    def db_options(self):
        return {
            "host": self.db_host.text(),
            "port": self.db_port.value(),
            "dbname": self.db_name.text(),
            "user": self.db_user.text(),
        }

    def test_database(self):
        options, password = self.db_options(), self.db_password.text()
        self.owner.jobs.run(
            lambda: settings.test_database(options, password),
            lambda _: self.message.setText(
                "Подключение к указанной PostgreSQL подтверждено."
            ),
            self.message.setText,
        )

    def save_database(self):
        if (
            QMessageBox.question(
                self,
                "Другое подключение",
                "После перезапуска откроется указанная база. Данные в неё не копируются. Сохранить профиль?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        options, password = self.db_options(), self.db_password.text()
        self.owner.jobs.run(
            lambda: settings.save_database_profile(options, password),
            lambda _: self.message.setText(
                "Профиль сохранён. Перезапустите приложение, чтобы сменить базу."
            ),
            self.message.setText,
        )

    def load_users(self):
        def done(rows):
            self.users.setRowCount(len(rows))
            for i, r in enumerate(rows):
                for j, value in enumerate(
                    [
                        r["name"],
                        r["email"],
                        r["role"],
                        r["workspace_id"],
                        "Заблокирован" if r["disabled"] else "Активен",
                    ]
                ):
                    item = QTableWidgetItem(str(value))
                    item.setData(Qt.UserRole, r["id"])
                    self.users.setItem(i, j, item)

        self.owner.jobs.run(accounts.list_accounts, done, self.message.setText)

    def access(self, disabled):
        row = self.users.currentRow()
        if row < 0:
            self.message.setText("Выберите пользователя.")
            return
        key = self.users.item(row, 0).data(Qt.UserRole)

        def done(_):
            self.load_users()
            self.message.setText("Доступ пользователя обновлён.")

        self.owner.jobs.run(
            lambda: accounts.set_account_access(key, disabled),
            done,
            self.message.setText,
        )
