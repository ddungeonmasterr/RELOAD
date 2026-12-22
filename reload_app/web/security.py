"""HTTP identity gate, same-origin mutations and per-client token binding."""

import secrets
from urllib.parse import urlparse

from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

from reload_app.services.accounts import session_user

COOKIE = "reload_session"
PUBLIC = {"/login", "/register", "/forgot", "/reset"}


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        from nicegui import run

        request.state.csrf = request.cookies.get(
            "reload_csrf"
        ) or secrets.token_urlsafe(32)
        path = request.url.path
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return PlainTextResponse("Запрос с другого сайта запрещён.", 403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not path.startswith(
            "/_nicegui"
        ):
            csrf_cookie = request.cookies.get("reload_csrf", "")
            await request.body()
            form = await request.form()
            csrf_form = str(form.get("csrf", ""))
            if not csrf_cookie or not secrets.compare_digest(csrf_cookie, csrf_form):
                return PlainTextResponse("Обновите страницу и повторите действие.", 403)
        token = request.cookies.get(COOKIE, "")
        user = None
        # Static assets contain no user data. Per-client resources remain protected.
        static = path.startswith(("/_nicegui/3.", "/assets/")) or path == "/favicon.ico"
        is_public = path in PUBLIC or path.startswith("/auth/")
        if not static and (token or not is_public):
            try:
                user = await run.io_bound(session_user, token)
            except Exception:
                return PlainTextResponse(
                    "База данных недоступна. Повторите позже.", 503
                )
        request.state.user = user
        if not static and not is_public and not user:
            return RedirectResponse("/login", 303)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if not static:
            response.headers["Cache-Control"] = "no-store"
        if not request.cookies.get("reload_csrf"):
            response.set_cookie(
                "reload_csrf",
                request.state.csrf,
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https",
            )
        return response
