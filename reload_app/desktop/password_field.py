from PySide6.QtWidgets import QLineEdit
from .components import icon


class PasswordEdit(QLineEdit):
    def __init__(self, value="", parent=None):
        super().__init__(value, parent)
        self.setEchoMode(QLineEdit.Password)
        self.setMaxLength(128)
        self.reveal_action = self.addAction(icon("eye"), QLineEdit.TrailingPosition)
        self.reveal_action.setCheckable(True)
        self.reveal_action.setText("Показать пароль")
        self.reveal_action.setToolTip("Показать пароль")
        self.reveal_action.toggled.connect(self.toggle_password)

    def toggle_password(self, visible):
        self.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        self.reveal_action.setIcon(icon("eye-off" if visible else "eye"))
        self.reveal_action.setText("Скрыть пароль" if visible else "Показать пароль")
        self.reveal_action.setToolTip(self.reveal_action.text())
