# Architecture

## Overview

```text
                 ┌──────────────────────────────────────────────────────────┐
                 │                    Docker Compose                        │
                 │                                                          │
 Browser ───────▶│ client      React + Vite dev server          :5173       │
   │             │   (network: frontend)                                    │
   │  REST /api  │                                                          │
   │  Socket.IO  │                                                          │
   └────────────▶│ engine      Flask + Flask-SocketIO           :5000       │
                 │   (networks: frontend, backend)                          │
                 │      │  SQLAlchemy         │ redis-py / Celery           │
                 │      ▼                     ▼                             │
                 │ database  PostgreSQL     redis  cache, broker,          │
                 │   (backend, no host port)  Socket.IO queue              │
                 │                            ▲    (backend, no host port)  │
                 │                            │                             │
                 │ worker    Celery (engine image) ─────┘                   │
                 │   (network: backend)                                     │
                 └──────────────────────────────────────────────────────────┘
                                 Engine / worker ──▶ external weather API (later)
```

| Component | Container | Technology | Responsibility |
| --- | --- | --- | --- |
| Client | `client` | React 19, Vite 8, TypeScript, React Router, Axios, socket.io-client | UI. Talks only to the Engine. |
| Engine | `engine` | Flask 3, SQLAlchemy 2, Flask-Migrate, Flask-JWT-Extended, Flask-SocketIO, Flask-CORS | REST API, WebSocket, business logic, migrations |
| Database | `database` | PostgreSQL 18 | Persistent data |
| Redis | `redis` | Redis 8 | Cache, rate limiting, JWT blacklist, Celery broker/results, Socket.IO message queue |
| Worker | `worker` | Celery 5 (same image as the Engine) | Background tasks: reports, weather refresh, e-mail |

## Communication rules

1. The **client communicates only with the Engine**, over REST (`/api/...`) and
   Socket.IO (`/socket.io`). The browser calls `VITE_API_URL`.
2. Only the Engine and the worker access **PostgreSQL** and **Redis**. Both sit
   on the `backend` network, which the client container is not attached to, and
   neither publishes a port to the host.
3. Long-running or slow work (PDF reports, e-mails, weather refresh) runs in the
   **worker**. The Engine queues a task through Redis and returns immediately.
4. The worker pushes real-time events to browsers through the **Socket.IO Redis
   message queue**. The Engine delivers them to connected clients.
5. The **external weather API** is called only from the Engine and worker, with a
   timeout, a circuit breaker and a Redis cache (Dimitrije, see [REDIS.md](REDIS.md)).

## Engine layout (`engine/app/`)

| Folder / file | Contents |
| --- | --- |
| `__init__.py` | `create_app()` application factory |
| `config.py` | Development / Testing / Production config from environment variables |
| `extensions.py` | `db`, `migrate`, `jwt`, `cors`, `socketio`, `redis_client`, Celery setup |
| `cli.py` | Development-only CLI commands `flask seed-dev` and `flask dev-token` |
| `models/` | SQLAlchemy models: `enums.py` (roles and choices), `mixins.py` (UTC timestamps), `user.py`, `location.py` |
| `schemas/` | Response serialisation (`serialize_user`, `serialize_location`, …) |
| `services/` | Business logic. Routes stay thin and call services. `dev_seed.py` holds the seed data. |
| `routes/` | Flask blueprints: each module defines `bp` with its own `/api/...` prefix |
| `sockets/` | Socket.IO handlers; `rooms.py` defines room names |
| `tasks/` | Celery tasks (`@shared_task(name="<area>.<action>")`) |
| `utils/` | `responses`, `errors` (ApiError + handlers), `validation`, `pagination`, `auth` (JWT identity, `roles_required`, ownership), `redis_keys`, `time`, `discovery`, `logging` |

**Auto-discovery.** `models/`, `routes/`, `sockets/` and `tasks/` import every module in
their folder automatically (`utils/discovery.py`), and the client loads every
`features/*/routes.tsx`. Adding a feature therefore never requires editing a central
registry file, which keeps parallel work on `main` conflict-free.

Request flow: `route → service → model / Redis / Celery task → JSON response`.

## Cross-cutting conventions

| Concern | Convention | Where |
| --- | --- | --- |
| Responses | `{ "data": ..., "meta"?: ... }` / `{ "error": { code, message, details? } }` | [API.md](API.md) |
| Authentication | JWT access token (`Authorization: Bearer`), `sub` = user id; the role is read from the database on every request | `utils/auth.py` |
| Authorization | `@roles_required(...)` (roles are not hierarchical), `ensure_owner_or_admin(...)` | `utils/auth.py` |
| Time | Stored as `TIMESTAMP WITH TIME ZONE`, produced with `utc_now()`, returned as ISO 8601 UTC | `utils/time.py` |
| Database | Named constraints, migrations only, deletion rules | [DATABASE.md](DATABASE.md) |
| Redis | `<namespace>:<entity>:<id>` via `redis_key()` | [REDIS.md](REDIS.md) |
| Real time | Rooms `user:<id>`, `admins`, `location:<id>` | [WEBSOCKET.md](WEBSOCKET.md) |
| Background work | Celery task conventions | [BACKGROUND_TASKS.md](BACKGROUND_TASKS.md) |
| Development tools | `DEV_TOOLS_ENABLED` is true only in Development/Testing; the CLI commands also refuse `APP_ENV=production`. No HTTP endpoint bypasses authentication. | `config.py`, `cli.py` |

## Client layout (`client/src/`)

| Folder | Contents |
| --- | --- |
| `pages/` | Route-level components (`StatusPage`, `NotFoundPage`) |
| `components/` | Shared UI components (`LoadingState`, `ErrorState`, `EmptyState`, status cards) |
| `features/<area>/` | Feature code per team member (see each `README.md`); `routes.tsx` exporting `routes` is picked up automatically |
| `services/` | `apiClient` (Axios, token + error normalisation), `authToken` (token store), `socket` (Socket.IO), `env` |
| `hooks/` | Shared React hooks |
| `types/` | Shared TypeScript types mirroring `docs/openapi.yaml` (import from `src/types`) |

## Startup order and health checks

`database` and `redis` start first. `engine` waits until both are healthy, runs
`flask db upgrade`, then starts. `worker` and `client` wait for a healthy `engine`.

| Service | Health check |
| --- | --- |
| database | `pg_isready` |
| redis | `redis-cli ping` |
| engine | `GET /api/health` |
| worker | `celery inspect ping` for its own node |
| client | HTTP request to the Vite dev server |

## Development setup

- Source folders are bind-mounted: the Engine reloads on Python changes
  (Werkzeug stat reloader), and Vite hot-reloads React changes (polling, because
  file events from Windows do not reach containers).
- The Celery worker does not auto-reload: `docker compose restart worker`.
- The Engine runs the Werkzeug development server with Socket.IO in threading
  mode. That is fine for development and the course demo. A production setup would
  use a production WSGI server (e.g. Gunicorn with eventlet/gevent) and a static
  client build, which is out of scope for this foundation.

## Scaling notes

- The Engine is stateless apart from Socket.IO connections. Because Socket.IO
  uses a Redis message queue, several Engine instances can run behind a load
  balancer with sticky sessions.
- More workers: `docker compose up -d --scale worker=3`.
