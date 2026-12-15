# WebSocket (Socket.IO) Contract

Real-time communication uses **Flask-SocketIO** on the Engine and **socket.io-client 4**
in the browser (protocol v5), at the same origin as the REST API (`/socket.io`).
Redis is the Socket.IO **message queue**, so the Celery worker can emit events too.

**Status:** ✅ implemented · 📝 planned (contract for the owner).

## 1. Connection and authentication ✅

The client sends its access token in the Socket.IO `auth` payload on every (re)connect.
The shared client (`client/src/services/socket.ts`) does this automatically:

```ts
io(url, { auth: (cb) => cb(token ? { token } : {}) })
```

| Situation | Server behaviour (`app/sockets/health.py`) |
| --- | --- |
| No token | Anonymous connection (status page, public pages). No private rooms. |
| Valid access token | Joins `user:<id>`; users with role `ADMIN` also join `admins`. |
| Invalid / expired / revoked token, or deleted user | **Connection refused** (`connect_error` with message `invalid_token`). |

Token validation uses the same rules as HTTP (`resolve_user_from_token()`: signature,
expiry, token type, blocklist, user exists). The server never trusts room names or user
ids sent by the client.

After the server accepts the connection it sends:

| Event | Direction | Payload |
| --- | --- | --- |
| `server:welcome` ✅ | server → client | `{ sid, authenticated: boolean, timestamp }` |
| `health:ping` ✅ | client → server (ack) | any → ack `{ status: "ok", sid, timestamp, echo }` |

## 2. Rooms

Room names come only from `app/sockets/rooms.py`.

| Room | Members | Joined | Status |
| --- | --- | --- | --- |
| `user:<user_id>` | every authenticated connection of that user (all tabs) | automatically on connect | ✅ |
| `admins` | connections of users whose **current** role is `ADMIN` | automatically on connect | ✅ |
| `location:<location_id>` | followers of that location who subscribed | `location:subscribe` | 📝 Dusan |

**Private events are only ever emitted to `user:<id>`, `admins` or `location:<id>`.
Never broadcast private data to everyone.**

## 3. Location subscriptions 📝 (Dusan)

| Event | Direction | Payload | Ack |
| --- | --- | --- | --- |
| `location:subscribe` | client → server | `{ location_id: number }` | `{ status: "ok" }` or `{ status: "error", error: { code, message } }` |
| `location:unsubscribe` | client → server | `{ location_id: number }` | `{ status: "ok" }` |

Authorization: the connection must be authenticated **and** the user must follow the
location (`location_followers`); otherwise the ack is `{ status: "error", error: { code: "FORBIDDEN" } }`
and the socket does not join the room. Unfollowing over REST should also make the server
remove the user's sockets from the room (`leave_room` for the user's sids, or simply ignore
events for non-followers on the client and re-check on the next subscribe).

## 4. Notification events 📝

Every notification event carries the same envelope (`Notification` in
`client/src/types/notification.ts`); `type` equals the event name:

```json
{
  "id": "6f1c0f7e-3a0b-4f3e-9a52-0b7b8a3f1c2d",
  "type": "location:catch_recorded",
  "title": "New catch at Srebrno jezero — north shore",
  "message": "Stefan Ilić caught a Common carp (4.2 kg).",
  "created_at": "2026-12-14T19:47:50.736337+00:00",
  "data": { "...": "event-specific, see below" }
}
```

| Event | Emitted by | Recipients (room) | `data` | Owner |
| --- | --- | --- | --- | --- |
| `author_request:created` | `POST /api/author-requests` | `admins` | `{ request_id, user: PublicUser }` | Luka |
| `author_request:decided` | `PATCH /api/admin/author-requests/{id}` | `user:<requester_id>` | `{ request_id, status: "APPROVED" \| "REJECTED", admin_comment }` | Luka |
| `catch:recorded` | `POST /api/catches` | `admins` | `{ catch_id, angler: PublicUser, location: LocationSummary \| null, fish_species, weight_kg }` | Dusan |
| `location:catch_recorded` | `POST /api/catches` (catch at a location) | `location:<location_id>` | same as `catch:recorded` | Dusan |

Rules:

- Payloads never contain private data (no emails, no catch `notes`).
- Emit **after** the database transaction commits, never before.
- Emit from routes or Celery tasks with `socketio.emit(event, payload, to=room)`.
  Inside a Socket.IO handler, reply to the sender with `emit(..., ignore_queue=True)`.
- The catching angler may also receive `location:catch_recorded` if they follow the
  location; the client ignores notifications where `data.angler.id` is the current user.
- `author_request:decided` with `APPROVED`: the user's role is already `AUTHOR` in the
  database, so the next REST call is authorised as an author. The client should refresh
  the profile (`GET /api/users/me`); a new token is not required.

## 5. Reconnection behaviour

- socket.io-client reconnects automatically (backoff up to 10 s, `reconnectionDelayMax`).
- On every reconnect the token is sent again, so `user:<id>` / `admins` are re-joined
  automatically. **Location rooms are not**: the client must re-emit
  `location:subscribe` for each followed location in its `connect` handler.
- Events emitted while a client is offline are **not** replayed (no persistence in this
  version). Clients refetch relevant REST data after reconnecting.
- After **login or logout**, reconnect (`socket.disconnect().connect()`) so the server
  sees the new identity. On logout, the token is blocklisted and future connections
  with it are refused.
- If the server refuses with `invalid_token` (expired token), the client clears the
  token and connects anonymously or redirects to login (auth feature, Luka).
- Deduplicate notifications by `id` after reconnects.

## 6. Adding a handler

Create a module in `engine/app/sockets/` (imported automatically):

```python
from flask_socketio import join_room
from app.extensions import socketio
from app.sockets.rooms import location_room

@socketio.on("location:subscribe")
def subscribe(data):
    ...  # authenticate via the connection, check following, then join_room(...)
    return {"status": "ok"}
```
