"""Bind NiceGUI's client capability to its authenticated browser session.

NiceGUI is pinned to 3.19.0. Original handlers retain all framework behavior;
this boundary adds ownership and revocation checks before dispatching events.
"""

from http.cookies import SimpleCookie
from urllib.parse import parse_qs

from socketio.exceptions import ConnectionRefusedError
from nicegui import core, run
from nicegui.client import Client
from reload_app.services.accounts import session_user


def install():
    sio = core.sio
    original_connect = sio.handlers["/"]["connect"]
    original_handshake = sio.handlers["/"]["handshake"]
    original_disconnect = sio.handlers["/"]["disconnect"]
    bindings = {}

    async def handshake(sid, data):
        if not isinstance(data, dict):
            return False
        client = Client.instances.get(data.get("client_id"))
        token = getattr(client, "reload_token", None) if client else None
        environ = sio.get_environ(sid) or {}
        cookie = SimpleCookie()
        cookie.load(environ.get("HTTP_COOKIE", ""))
        supplied = cookie["reload_session"].value if "reload_session" in cookie else ""
        if not token or supplied != token:
            return False
        user = await run.io_bound(session_user, token)
        if not user:
            return False
        bindings[sid] = (client.id, token)
        accepted = False
        try:
            accepted = await original_handshake(sid, data)
            return accepted
        finally:
            if not accepted:
                bindings.pop(sid, None)

    async def connect(sid, environ, auth=None):
        # NiceGUI 3.19 can initialize the client during connect, without
        # emitting the separate handshake event.
        query = {
            key: values[0]
            for key, values in parse_qs(environ.get("QUERY_STRING", "")).items()
        }
        if query.get("implicit_handshake") != "true":
            return await original_connect(sid, environ, auth)
        if not await handshake(sid, query):
            raise ConnectionRefusedError("Implicit handshake failed")

    sio.on("connect", connect)
    sio.on("handshake", handshake)

    async def disconnect(sid, *args):
        bindings.pop(sid, None)
        original_disconnect(sid)

    sio.on("disconnect", disconnect)
    for name in ("event", "javascript_response", "ack", "log"):
        original = sio.handlers["/"][name]

        def wrap(handler):
            async def guarded(sid, msg):
                if not isinstance(msg, dict):
                    return
                bound = bindings.get(sid)
                if not bound or msg.get("client_id") != bound[0]:
                    return
                if not await run.io_bound(session_user, bound[1]):
                    await sio.disconnect(sid)
                    return
                handler(sid, msg)

            return guarded

        sio.on(name, wrap(original))
