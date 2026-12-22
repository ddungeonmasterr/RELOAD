"""One native application owns login, a bound workspace, and logout."""

from PySide6.QtCore import QObject
from reload_app.services import accounts
from reload_app.web.context import actor
from .auth_window import AuthWindow
from .common import Jobs


class SessionController(QObject):
    def __init__(self, app, initial_page=0):
        super().__init__(app)
        self.app = app
        self.initial_page = initial_page
        self.window = None
        self.login = None
        self.token = None
        self.marker = None
        self.jobs = Jobs(self)

    def show_login(self):
        previous = self.window
        self.login = AuthWindow()
        self.login.authenticated.connect(self.signed_in)
        self.login.show()
        if previous:
            previous.hide()
            previous.close()
            self.window = None
        if self.marker is not None:
            actor.reset(self.marker)
            self.marker = None

    def signed_in(self, token, user):
        from .main_window import DesktopWindow

        self.token = token
        self.marker = actor.set(user)
        self.window = DesktopWindow(
            user=user, session_token=token, on_logout=self.logout
        )
        self.window.show()
        self.window.navigate(self.initial_page)
        self.login.hide()

    def logout(self):
        if self.jobs.threads:
            return
        token = self.token

        def done(_):
            self.token = None
            self.show_login()

        self.jobs.run(lambda: accounts.logout(token), done, lambda _: done(None))
