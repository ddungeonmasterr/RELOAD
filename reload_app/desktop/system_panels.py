"""Native profile, journal, reports and connection screens using shared services."""

from pathlib import Path
from uuid import uuid4
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QFileDialog,
    QDateEdit,
    QCheckBox,
)
from PySide6.QtCore import QDate, QSignalBlocker
from reload_app.services import accounts, reports, mail
from reload_app.database import activity, projects, expert, ai, experiments
from .date_field import configure_calendar
from .components import ChoiceBox
from .common import card, label, button, grid, SortItem
from .password_field import PasswordEdit
from .gmail_setup import GmailSetup, suggested_sender
from reload_app.services import settings


def field(form, title, secret=False, value=""):
    item = PasswordEdit(value) if secret else QLineEdit(value)
    item.setAccessibleName(title)
    if secret:
        item.setEchoMode(QLineEdit.Password)
        item.setMaxLength(128)
    form.addRow(title, item)
    form.labelForField(item).setObjectName("caption")
    return item


class ProfilePanel(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.buttons = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        layout = QGridLayout()
        layout.setSpacing(24)
        root.addLayout(layout)
        account, v = card("Данные профиля")
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setSpacing(10)
        v.addLayout(form)
        user = owner.user or {
            "name": "Локальный режим",
            "email": "",
            "role": "Тестирование",
        }
        self.name = field(form, "Имя", value=user["name"])
        self.name.setMaxLength(160)
        v.addWidget(label(user["email"], "muted"))
        v.addWidget(label("Роль · " + user["role"], "muted"))
        self.save_name = button("Сохранить изменения", self.rename)
        v.addWidget(self.save_name)
        self.buttons.append(self.save_name)
        password, vp = card("Безопасность")
        f = QFormLayout()
        f.setRowWrapPolicy(QFormLayout.WrapAllRows)
        f.setSpacing(10)
        vp.addLayout(f)
        self.old = field(f, "Текущий пароль", True)
        self.new = field(f, "Новый пароль · от 8 символов", True)
        self.confirm = field(f, "Повторите пароль", True)
        vp.addWidget(
            label(
                "После изменения потребуется войти снова на всех устройствах.", "muted"
            )
        )
        b = button("Изменить пароль", self.change_password, True)
        vp.addWidget(b)
        self.buttons.append(b)
        email, ve = card("Электронная почта")
        fe = QFormLayout()
        fe.setRowWrapPolicy(QFormLayout.WrapAllRows)
        fe.setSpacing(10)
        ve.addLayout(fe)
        self.email = field(fe, "Новый адрес")
        self.code = field(fe, "Код из письма")
        self.code.setMaxLength(8)
        ve.addWidget(label("Новый адрес подтверждается одноразовым кодом.", "muted"))
        row = QHBoxLayout()
        for title, callback in [
            ("Получить код", self.request_email),
            ("Подтвердить адрес", self.confirm_email),
        ]:
            b = button(title, callback, True)
            row.addWidget(b)
            self.buttons.append(b)
        ve.addLayout(row)
        left = QVBoxLayout()
        left.setSpacing(24)
        left.addWidget(account)
        left.addWidget(email)
        left.addStretch()
        right = QVBoxLayout()
        right.setSpacing(24)
        right.addWidget(password)
        right.addStretch()
        layout.addLayout(left, 0, 0)
        layout.addLayout(right, 0, 1)
        self.message = label("", "muted")
        root.addWidget(self.message)
        self.logout = button(
            "Выйти из аккаунта", owner.request_logout, True, variant="danger"
        )
        self.logout.setMaximumWidth(230)
        root.addWidget(self.logout)
        self.buttons.append(self.logout)
        root.addStretch()

    def rename(self):
        name = self.name.text()

        def done(_):
            self.owner.user["name"] = name.strip()
            self.owner.profile_name.full_text = name.strip()
            self.owner.profile_name.setText(name.strip())
            self.message.setText("Имя сохранено.")

        self.owner.jobs.run(
            lambda: accounts.rename(self.owner.user, name), done, self.message.setText
        )

    def change_password(self):
        user = self.owner.user
        values = (self.old.text(), self.new.text(), self.confirm.text())

        def done(_):
            self.old.clear()
            self.new.clear()
            self.confirm.clear()
            self.owner.request_logout()

        self.owner.jobs.run(
            lambda: accounts.change_password(user, *values), done, self.message.setText
        )

    def request_email(self):
        address = self.email.text()
        self.owner.jobs.run(
            lambda: accounts.request_code(address, "email", self.owner.user),
            lambda _: self.message.setText("Почтовый сервер принял письмо с кодом."),
            self.message.setText,
        )

    def confirm_email(self):
        address, code = self.email.text(), self.code.text()

        def done(_):
            self.owner.user["email"] = address.strip().lower()
            self.code.clear()
            self.message.setText("Новый адрес подтверждён.")

        self.owner.jobs.run(
            lambda: accounts.confirm_code(address, code, "email", self.owner.user),
            done,
            self.message.setText,
        )


class HistoryPanel(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Пользователь, объект или описание")
        self.search.setAccessibleName("Поиск по истории")
        row.addWidget(self.search, 1)
        self.action = ChoiceBox()
        self.action.addItem("Все действия", "")
        for value in [
            "Создание",
            "Изменение",
            "Удаление",
            "Расчёт",
            "Экспорт",
            "Отправка",
            "Ошибка отправки",
            "Импорт",
            "Регистрация",
            "Смена пароля",
        ]:
            self.action.addItem(value, value)
        row.addWidget(self.action)
        self.refresh_button = button("Найти", self.refresh, True)
        row.addWidget(self.refresh_button)
        root.addLayout(row)
        self.table = grid(["Время", "Пользователь", "Действие", "Объект", "Описание"])
        root.addWidget(self.table, 1)
        self.message = label(
            "Последние триста операций текущего рабочего пространства.", "muted"
        )
        root.addWidget(self.message)
        self.buttons = [self.refresh_button]
        self.search.returnPressed.connect(self.refresh)

    def refresh(self):
        if self.owner.jobs.threads:
            return
        search, action = self.search.text(), self.action.currentData()

        def done(rows):
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                for j, value in enumerate(
                    [
                        r["created_at"].astimezone().strftime("%d.%m.%Y %H:%M"),
                        r["actor_name"],
                        r["action"],
                        r["object_type"],
                        r["detail"],
                    ]
                ):
                    self.table.setItem(i, j, SortItem(str(value)))
            self.message.setText(
                f"Найдено операций: {len(rows)}. Пароли, коды и ключи в журнал не записываются."
            )

        self.owner.jobs.run(
            lambda: activity.recent(search, action), done, self.message.setText
        )


class ReportsPanel(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.attachment = None
        self.delivery_id = str(uuid4())
        self.delivery_key = None
        self.deliveries = {}
        self.buttons = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(20)
        frame, v = card("Отчёт по заказам и результатам анализа")
        root.addWidget(frame)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Заказ или клиент")
        self.search.setAccessibleName("Поиск в отчёте")
        row.addWidget(self.search, 1)
        self.format = ChoiceBox()
        for fmt in ("PDF", "DOCX", "CSV", "JSON"):
            self.format.addItem(fmt, fmt.lower())
        row.addWidget(self.format)
        v.addLayout(row)
        dates = QHBoxLayout()
        self.use_dates = QCheckBox("Период создания")
        dates.addWidget(self.use_dates)
        self.start = QDateEdit(QDate.currentDate().addMonths(-1))
        self.end = QDateEdit(QDate.currentDate())
        for w in (self.start, self.end):
            configure_calendar(w)
            dates.addWidget(w)
        v.addLayout(dates)
        self.analysis = ChoiceBox()
        self.analysis.addItem("Без дополнительного анализа", None)
        v.addWidget(self.analysis)
        bar = QHBoxLayout()
        for title, callback, secondary in [
            ("Обновить анализы", self.load_sources, True),
            ("Показать состав", self.preview, True),
            ("Сохранить отчёт", self.export, False),
        ]:
            b = button(title, callback, secondary)
            bar.addWidget(b)
            self.buttons.append(b)
        v.addLayout(bar)
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMinimumHeight(170)
        self.preview_text.setPlaceholderText("Здесь появится состав выбранного отчёта.")
        v.addWidget(self.preview_text)
        mail, vm = card("Отправить отчёт по электронной почте")
        root.addWidget(mail)
        self.mail_status = label("Проверяем настройки отправителя…", "secondaryText")
        vm.addWidget(self.mail_status)
        self.gmail = None
        if (owner.user or {}).get("role") == "Владелец" and (
            sender := suggested_sender()
        ):
            self.gmail = GmailSetup(owner, sender)
            self.gmail.connected.connect(self.gmail_ready)
            vm.addWidget(self.gmail)
        self.attachment_info = label(
            "При отправке создадим актуальный отчёт по выбранным фильтрам.",
            "muted",
        )
        vm.addWidget(self.attachment_info)
        f = QFormLayout()
        f.setRowWrapPolicy(QFormLayout.WrapAllRows)
        vm.addLayout(f)
        self.recipient = field(f, "Адрес получателя")
        self.subject = field(f, "Тема", value="RELOAD · Отчёт дизайн-студии")
        self.message = label("", "secondaryText")
        self.message.setWordWrap(True)
        self.message.setAccessibleName("Результат отправки отчёта")
        vm.addWidget(self.message)
        actions = QHBoxLayout()
        self.send_button = button("Отправить отчёт", self.send)
        draft = button("Сохранить письмо (.eml)", self.save_draft, True)
        for b in (self.send_button, draft):
            actions.addWidget(b)
            self.buttons.append(b)
        vm.addLayout(actions)
        if (owner.user or {}).get("role") == "Владелец":

            def configure_mail():
                owner.navigate(11)
                owner.settings_panel.tabs.setCurrentIndex(1)

            setup = button(
                "Настроить почту отправителя", configure_mail, True, variant="ghost"
            )
            vm.addWidget(setup)
            self.buttons.append(setup)
        vm.addWidget(
            label(
                "Без подключения почты можно сохранить письмо с вложением и открыть его в почтовой программе для отправки.",
                "muted",
            )
        )
        root.addStretch()
        self.start.setEnabled(False)
        self.end.setEnabled(False)
        self.use_dates.toggled.connect(self.start.setEnabled)
        self.use_dates.toggled.connect(self.end.setEnabled)
        for signal in (
            self.search.textChanged,
            self.format.currentIndexChanged,
            self.use_dates.toggled,
            self.start.dateChanged,
            self.end.dateChanged,
            self.analysis.currentIndexChanged,
        ):
            signal.connect(self.invalidate_report)
        self.recipient.textEdited.connect(self.message.clear)
        self.subject.textEdited.connect(self.message.clear)

    def invalidate_report(self, *_):
        self.attachment = None
        self.preview_text.clear()
        self.message.clear()
        self.attachment_info.setText(
            "При отправке создадим актуальный отчёт по выбранным фильтрам."
        )

    def show_message(self, text):
        self.message.setText(text)
        if self.owner.page_index == 10:
            page = self.owner.stack.currentWidget()
            if hasattr(page, "ensureWidgetVisible"):
                page.ensureWidgetVisible(self.message, 24, 24)

    def options(self):
        return (
            self.search.text(),
            self.use_dates.isChecked(),
            self.start.date().toPython(),
            self.end.date().toPython(),
            self.analysis.currentData(),
        )

    @staticmethod
    def collect(options):
        search, use_dates, start, end, analysis = options
        if use_dates and start > end:
            raise ValueError("Проверьте начало и конец периода.")
        rows = projects.fetch_all(search)
        if use_dates:
            rows = [r for r in rows if start <= r["created"] <= end]
        filters = f"Поиск: {search or 'любой'}; " + (
            f"создан с {start} по {end}" if use_dates else "весь период"
        )
        snapshot = None
        if analysis:
            kind, key = analysis
            fetch = {
                "expert": expert.fetch_assessment,
                "ai": ai.fetch_ai,
                "strategy": experiments.fetch_run,
            }[kind]
            snapshot = fetch(key)
            if not snapshot:
                raise ValueError("Выбранный анализ недоступен. Обновите список.")
        return rows, filters, snapshot

    def gmail_ready(self):
        self.owner.settings_panel.loaded = False
        self.send_button.show()
        self.mail_status.setText("Gmail подключён. Теперь можно отправить отчёт.")
        self.message.clear()
        if self.owner.page_index == 10:
            self.recipient.setFocus()

    def load_sources(self):
        sender = self.gmail.sender if self.gmail else ""
        is_owner = (self.owner.user or {}).get("role") == "Владелец"

        def operation():
            quick = False
            try:
                mail.mail_settings()
                status = "Отправитель указан. Соединение проверим при отправке."
            except (ValueError, OSError):
                status = (
                    "Почта не настроена. Подключите отправителя в настройках."
                    if is_owner
                    else "Попросите владельца подключить почту или сохраните письмо с вложением."
                )
                if sender:
                    try:
                        quick = settings.can_initialize_mail(sender)
                    except (ValueError, OSError):
                        quick = False
            return (
                status,
                quick,
                [
                    ("expert", expert.recent_assessments()),
                    ("ai", ai.recent_ai()),
                    ("strategy", experiments.recent_runs()),
                ],
            )

        def done(result):
            status, quick, groups = result
            if self.gmail:
                self.gmail.setVisible(quick)
                self.send_button.setVisible(not quick)
            self.mail_status.setText(
                "Осталось подтвердить доступ к почте" if quick else status
            )
            previous = self.analysis.currentData()
            blocker = QSignalBlocker(self.analysis)
            self.analysis.clear()
            self.analysis.addItem("Без дополнительного анализа", None)
            for kind, rows in groups:
                for r in rows:
                    self.analysis.addItem(
                        f"{dict(expert='Эксперты', ai='ИИ', strategy='Стратегии')[kind]} · №{r['id']}",
                        (kind, r["id"]),
                    )

            for index in range(self.analysis.count()):
                if self.analysis.itemData(index) == previous:
                    self.analysis.setCurrentIndex(index)
                    break
            blocker.unblock()
            if previous != self.analysis.currentData():
                self.invalidate_report()
                self.show_message(
                    "Выбранный анализ больше недоступен. Проверьте состав отчёта."
                )

        self.owner.jobs.run(operation, done, self.show_message)

    def preview(self):
        options = self.options()

        def operation():
            rows, filters, analysis = self.collect(options)
            return "\n".join(reports.report_lines(rows, filters, analysis))

        self.owner.jobs.run(
            operation,
            lambda text: (
                self.preview_text.setPlainText(text)
                if options == self.options()
                else None
            ),
            self.show_message,
        )

    def export(self):
        fmt = self.format.currentData()
        options = self.options()
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить отчёт", f"RELOAD_report.{fmt}", f"{fmt.upper()} (*.{fmt})"
        )
        if not path:
            return
        if not Path(path).suffix:
            path += "." + fmt

        def operation():
            rows, filters, snapshot = self.collect(options)
            attachment = reports.generate(fmt, rows, filters, snapshot)
            Path(path).write_bytes(attachment[0])
            return attachment

        def done(attachment):
            if options != self.options() or fmt != self.format.currentData():
                self.show_message("Сохранён файл с предыдущими параметрами.")
                return
            self.attachment = attachment
            self.delivery_id = str(uuid4())
            self.delivery_key = None
            self.deliveries.clear()
            self.attachment_info.setText(
                f"Готов файл: {attachment[1]}. Размер: {len(attachment[0]) / 1024:.0f} КБ."
            )
            self.show_message("Отчёт сохранён. Его можно отправить по почте.")

        self.owner.jobs.run(operation, done, self.show_message)

    def save_draft(self):
        from email.policy import SMTP

        if self.owner.jobs.threads:
            return
        recipient, subject = self.recipient.text().strip(), self.subject.text().strip()
        try:
            mail.compose_message(recipient, subject, "")
        except ValueError as error:
            self.show_message(str(error))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить письмо", "RELOAD.eml", "Письмо (*.eml)"
        )
        if not path:
            return
        if not path.lower().endswith(".eml"):
            path += ".eml"
        options, fmt = self.options(), self.format.currentData()
        self.show_message("Готовим письмо с вложением…")

        def operation():
            current = reports.generate(fmt, *self.collect(options))
            draft = mail.compose_message(
                recipient, subject, "Отчёт RELOAD во вложении.", current
            )
            Path(path).write_bytes(draft.as_bytes(policy=SMTP))

        self.owner.jobs.run(
            operation,
            lambda _: self.show_message(
                "Письмо сохранено. Откройте файл в почтовой программе и отправьте вручную. RELOAD письмо не отправлял."
            ),
            self.show_message,
        )

    def send(self):
        if self.owner.jobs.threads:
            return
        recipient, subject = self.recipient.text().strip(), self.subject.text().strip()
        options = self.options()
        fmt = self.format.currentData()
        # Reuse the key on retries, even after switching recipients and back.
        key = (recipient.lower(), subject, fmt, *options[:4], repr(options[4]))
        if self.delivery_key != key:
            if self.delivery_key is not None:
                self.delivery_id = self.deliveries.get(key, str(uuid4()))
            self.delivery_key = key
        delivery = self.delivery_id
        self.deliveries[key] = delivery
        self.show_message("Подготавливаем отчёт и отправляем письмо…")

        def operation():
            mail.compose_message(recipient, subject, "")
            mail.mail_settings()
            current = reports.generate(fmt, *self.collect(options))
            reports.send_report(delivery, recipient, subject, current)
            return current

        def sent(current):
            if options == self.options() and fmt == self.format.currentData():
                self.attachment = current
                self.attachment_info.setText(f"Отправлен файл: {current[1]}.")
            self.show_message(
                "Почтовый сервер принял письмо для "
                + recipient
                + ". Проверьте входящие и папку «Спам». Получение письма приложением не подтверждено."
            )

        self.owner.jobs.run(operation, sent, self.show_message)


from .settings_panel import SettingsPanel  # noqa: F401 — compatibility export
