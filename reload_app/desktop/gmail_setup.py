"""One-time owner setup for a private installation with a suggested Gmail address."""

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from reload_app.services import accounts, settings
from .common import button, label
from .password_field import PasswordEdit


def suggested_sender():
    path = Path(__file__).resolve().parents[2] / ".env.gmail-sender"
    try:
        sender = accounts.email_address(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return ""
    return sender if sender.endswith("@gmail.com") else ""


def gmail_profile(address, password):
    sender = accounts.email_address(address)
    return {
        "host": "smtp.gmail.com",
        "port": 587,
        "ssl": False,
        "from": sender,
        "user": sender,
        "password": password,
    }


class GmailSetup(QWidget):
    connected = Signal()

    def __init__(self, owner, sender):
        super().__init__()
        self.owner = owner
        self.sender = sender
        self.setObjectName("transparent")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(10)
        layout.addWidget(label("Отправитель  ·  " + sender, "section"))
        layout.addWidget(
            label(
                "Откройте Google под этим адресом и создайте пароль приложения для RELOAD. "
                "Вставьте 16 символов ниже. Подключение не отправляет письмо.",
                "muted",
            )
        )
        row = QHBoxLayout()
        self.google = button("Создать пароль в Google", self.open_google, True)
        self.password = PasswordEdit()
        self.password.setPlaceholderText("Пароль приложения Google")
        self.password.setAccessibleName("Пароль приложения Google")
        self.verify = button("Подключить Gmail", self.authorize)
        self.password.returnPressed.connect(self.authorize)
        row.addWidget(self.google)
        row.addWidget(self.password, 1)
        row.addWidget(self.verify)
        layout.addLayout(row)
        self.note = label("", "dangerText")
        self.note.hide()
        layout.addWidget(self.note)
        self.hide()

    def open_google(self):
        if not QDesktopServices.openUrl(
            QUrl("https://myaccount.google.com/apppasswords")
        ):
            self.failure("Откройте myaccount.google.com/apppasswords в браузере.")

    def hideEvent(self, event):
        self.password.clear()
        self.password.reveal_action.setChecked(False)
        super().hideEvent(event)

    def failure(self, message):
        self.setEnabled(True)
        self.verify.setText("Подключить Gmail")
        self.note.setText(message)
        self.note.show()
        self.password.setFocus()

    def authorize(self):
        if self.owner.jobs.threads or not self.isEnabled():
            return
        password = "".join(self.password.text().split())
        if len(password) != 16:
            self.failure(
                "Нужны 16 символов пароля приложения Google. Обычный пароль почты не подходит."
            )
            return
        profile = gmail_profile(self.sender, password)
        self.password.clear()
        self.password.reveal_action.setChecked(False)
        self.note.hide()
        self.setEnabled(False)
        self.verify.setText("Проверяем вход…")

        def done(_):
            self.setEnabled(True)
            self.verify.setText("Подключить Gmail")
            self.hide()
            self.connected.emit()

        self.owner.jobs.run(
            lambda: settings.verify_and_save_mail(profile, initial_only=True),
            done,
            self.failure,
        )
