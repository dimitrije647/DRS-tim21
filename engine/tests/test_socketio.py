from datetime import timedelta

import pytest

from app.extensions import socketio
from app.sockets.rooms import ADMINS_ROOM, user_room
from app.utils.auth import create_access_token_for
from tests.conftest import requires_postgres


def _by_name(received: list[dict], name: str) -> list:
    """Payloads of one event type. get_received() drains the queue, so call it once."""
    return [message["args"][0] for message in received if message["name"] == name]


def test_client_connects_and_receives_welcome(socket_client):
    assert socket_client.is_connected()

    welcome = _by_name(socket_client.get_received(), "server:welcome")
    assert len(welcome) == 1
    assert welcome[0]["sid"]
    assert welcome[0]["authenticated"] is False


def test_health_ping_is_acknowledged(socket_client):
    ack = socket_client.emit("health:ping", {"hello": "engine"}, callback=True)

    assert ack["status"] == "ok"
    assert ack["echo"] == {"hello": "engine"}


# --- Connection authentication and private rooms ------------------------------


@requires_postgres
def test_authenticated_user_joins_only_own_private_room(app, angler_user, make_user):
    other = make_user()
    client = socketio.test_client(app, auth={"token": create_access_token_for(angler_user)})
    assert client.is_connected()

    socketio.emit("test:private", {"for": angler_user.id}, to=user_room(angler_user.id))
    socketio.emit("test:private", {"for": other.id}, to=user_room(other.id))
    socketio.emit("test:admins", {}, to=ADMINS_ROOM)
    received = client.get_received()

    assert _by_name(received, "server:welcome")[0]["authenticated"] is True
    assert _by_name(received, "test:private") == [{"for": angler_user.id}]
    assert _by_name(received, "test:admins") == []
    client.disconnect()


@requires_postgres
def test_admin_joins_admins_room(app, admin_user):
    client = socketio.test_client(app, auth={"token": create_access_token_for(admin_user)})

    socketio.emit("test:admins", {"ok": True}, to=ADMINS_ROOM)

    assert _by_name(client.get_received(), "test:admins") == [{"ok": True}]
    client.disconnect()


@requires_postgres
@pytest.mark.parametrize("kind", ["garbage", "expired"])
def test_invalid_token_connection_is_refused(app, angler_user, kind):
    token = (
        "garbage"
        if kind == "garbage"
        else create_access_token_for(angler_user, expires_delta=timedelta(seconds=-1))
    )

    client = socketio.test_client(app, auth={"token": token})

    assert not client.is_connected()
