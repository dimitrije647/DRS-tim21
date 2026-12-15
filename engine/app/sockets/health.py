"""Socket.IO connection handling and the connectivity check used by the status page.

Connection authentication (docs/WEBSOCKET.md):
- No token: anonymous connection (status page, public pages). Joins no private rooms.
- Valid access token in the `auth` payload: joins `user:<id>`, and ADMINs also join `admins`.
- Invalid, expired or revoked token: the connection is refused.
"""

from flask import current_app, request
from flask_socketio import ConnectionRefusedError, emit, join_room

from app.extensions import socketio
from app.models.enums import UserRole
from app.sockets.rooms import ADMINS_ROOM, user_room
from app.utils.auth import resolve_user_from_token
from app.utils.time import to_iso, utc_now


def _now() -> str:
    return to_iso(utc_now())


@socketio.on("connect")
def handle_connect(auth=None):
    token = auth.get("token") if isinstance(auth, dict) else None
    user = None
    if token:
        user = resolve_user_from_token(token)
        if user is None:
            raise ConnectionRefusedError("invalid_token")
        join_room(user_room(user.id))
        if user.role == UserRole.ADMIN:
            join_room(ADMINS_ROOM)

    current_app.logger.debug(
        "Socket.IO client connected: %s (user=%s)", request.sid, user.id if user else None
    )
    # ignore_queue: reply to this client directly instead of through the Redis message
    # queue, so connecting does not depend on Redis being reachable. Broadcasts and
    # emits to rooms (e.g. notifications from the worker) must still use the queue.
    emit(
        "server:welcome",
        {"sid": request.sid, "authenticated": user is not None, "timestamp": _now()},
        ignore_queue=True,
    )


@socketio.on("disconnect")
def handle_disconnect(reason=None):
    current_app.logger.debug("Socket.IO client disconnected: %s (%s)", request.sid, reason)


@socketio.on("health:ping")
def handle_health_ping(data=None):
    """The return value is sent back to the client as the event acknowledgement."""
    return {"status": "ok", "sid": request.sid, "timestamp": _now(), "echo": data}
