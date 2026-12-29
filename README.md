# DRS Tim 21 — Fishing Platform

A distributed platform for sharing fishing locations, fishing experiences and catches.
Team project for **Distributed Computer Systems (DRS) 2026/2027**.

**Team:** Luka, Milos, Dusan, Dimitrije

## Explore the application

The home page combines system status with links to `/locations`, `/rankings`
and `/catches/records`. A valid development session also shows My Favorites
(`/favorites`) and My Catch Diary (`/catches`). Shared login UI is still pending.
See [team responsibilities](docs/TEAM.md) and [integration dependencies](docs/DEPENDENCIES.md).
See [location and interaction verification](docs/LOCATION_VERIFICATION.md) for results and the team integration handoff.

- Browse and filter locations using the public fish species list. Authors can
  create locations and owners can edit or delete them. Location details show
  public ratings and comments. Signed-in visitors can rate, post comments,
  manage their own comments and save favorites, subject to server permissions.
- Details show the three newest catches and the server-selected location record.
  Open `/catches/locations/:locationId` for the paginated public list.
- Author links open `/authors/:userId`. Rankings show Popular Locations and
  Top Authors. Refresh rankings also rechecks signed-in favorite membership
  for the displayed locations, even when their IDs stay the same.
- New location and comment images use absolute HTTP(S) references up to 500
  Unicode characters after trimming. No binary upload is available. Unchanged
  legacy references are omitted from edits. See [image rules](client/src/features/locations/README.md).

Redis caching and post-commit invalidation are implemented for both rankings.
Development currently uses the defaults `POPULAR_LOCATIONS_CACHE_ENABLED=false`
and `TOP_AUTHORS_CACHE_ENABLED=false`. The settings `POPULAR_LOCATIONS_CACHE_TTL_SECONDS`
and `TOP_AUTHORS_CACHE_TTL_SECONDS` default to 600 seconds. For the final cache demonstration, enable
both flags after following the [controlled activation procedure](docs/REDIS.md#controlled-development-activation)
and verify cache hits and invalidation. Public rankings also work with caching off.

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, Vite 8, TypeScript 6, React Router 7, Axios, socket.io-client 4, ESLint 10 |
| Backend | Python 3.13, Flask 3.1, SQLAlchemy 2.1, Flask-Migrate (Alembic), Flask-JWT-Extended, Flask-SocketIO, Flask-CORS |
| Database | PostgreSQL 18 |
| Cache / broker | Redis 8 |
| Background jobs | Celery 5.7 (Redis broker and result backend) |
| Testing | Pytest 9 |
| Infrastructure | Docker, Docker Compose, GitHub Actions |

Exact versions are pinned in `client/package-lock.json` and `engine/requirements.txt`.

## Architecture

```text
Browser ──REST /api + Socket.IO──▶ engine (Flask) ──▶ database (PostgreSQL)
   ▲                                  │      └─────▶ redis ◀── worker (Celery)
   └── client (React, Vite) ──────────┘ (serves the UI only)
```

- The **client** communicates **only** with the Engine (REST + WebSocket).
- Only the **engine** and **worker** connect to PostgreSQL and Redis. Neither
  publishes a port to the host.
- Background work runs in the separate **worker** container (same image as the engine).
- An external weather API will be called by the Engine/worker later.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Documentation

| Document | Contents |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, communication rules, code layout |
| [docs/DATABASE.md](docs/DATABASE.md) | Full data model (ER diagram), constraints, deletion rules |
| [docs/API.md](docs/API.md) · [docs/openapi.yaml](docs/openapi.yaml) | REST conventions and the endpoint contract |
| [docs/WEBSOCKET.md](docs/WEBSOCKET.md) | Socket.IO authentication, rooms and events |
| [docs/REDIS.md](docs/REDIS.md) | Redis key namespaces, TTLs, invalidation |
| [docs/BACKGROUND_TASKS.md](docs/BACKGROUND_TASKS.md) | Celery task conventions and planned tasks |
| [docs/TEAM.md](docs/TEAM.md) | Responsibilities and code ownership |
| [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) | Parallel work, shared files, migration rule |
| [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md) | `main`-only Git workflow and commit conventions |

## Project structure

```text
DRStim21/
├── client/        React + Vite + TypeScript frontend
├── engine/        Flask backend (app/, migrations/, tests/, run.py)
├── database/      PostgreSQL notes and init scripts
├── redis/         Redis configuration
├── docs/          Architecture, database, API/OpenAPI, WebSocket, Redis, tasks, team, Git
├── .github/       GitHub Actions CI
├── docker-compose.yml
└── .env.example
```

## Prerequisites

- **Docker Desktop** (with Docker Compose v2), running with the WSL 2 backend
- **Git**
- For running tools outside Docker (optional, also used by CI):
  - **Node.js** 22 LTS (≥ 22.13) and npm
  - **Python** 3.13

## Getting started (Windows PowerShell)

```powershell
cd "$HOME\OneDrive\Documents\GitHub\DRStim21"

# 1. Create your local configuration (safe development defaults)
Copy-Item .env.example .env

# 2. Build and start all services
docker compose up --build -d

# 3. Check that every service is running and healthy (takes ~30 s the first time)
docker compose ps
```

Then open **http://localhost:5173**. The status page checks the Engine,
PostgreSQL, Redis, WebSocket and Celery worker live.

## Development data and test accounts

> **Development only.** These fictional accounts and the shared password exist only in
> your local database. The commands refuse to run when `APP_ENV=production`.

```powershell
docker compose exec engine flask seed-dev
```

Creates (idempotent: re-running creates nothing new, never deletes or overwrites data):

| Role | Email | Password |
| --- | --- | --- |
| ADMIN | `admin@example.com` | `DevPassword123!` |
| AUTHOR | `marko.author@example.com` | `DevPassword123!` |
| AUTHOR | `jelena.author@example.com` | `DevPassword123!` |
| ANGLER | `stefan.angler@example.com` | `DevPassword123!` |
| ANGLER | `milica.angler@example.com` | `DevPassword123!` |
| ANGLER | `nikola.angler@example.com` | `DevPassword123!` |

plus 9 fish species and 7 fishing locations in Serbia (rivers, lakes, reservoirs, a pond;
EASY/MEDIUM/HARD) owned by Marko (3), Jelena (3) and the admin (1). Every run prints the
current user and location **IDs** and coordinates; you can also query them:

```powershell
docker compose exec database psql -U drstim21 -d drstim21 -c "SELECT id, name, latitude, longitude FROM fishing_locations ORDER BY id"
```

### Test tokens (before the real login exists)

```powershell
docker compose exec engine flask dev-token marko.author@example.com --minutes 30
```

prints a short-lived access token (1–120 minutes) for an existing user:

```powershell
$token = docker compose exec -T engine flask dev-token marko.author@example.com
Invoke-RestMethod http://localhost:5000/api/... -Headers @{ Authorization = "Bearer $token" }
```

To use it in the browser, run `sessionStorage.setItem('drstim21.access_token', '<token>')`
in the developer console and reload: the shared API client and Socket.IO client send it
automatically. There is no HTTP endpoint that issues tokens without a password.

### Everyday Docker commands

```powershell
docker compose ps                         # service status
docker compose logs -f engine worker      # follow logs
docker compose restart worker             # reload Celery after changing tasks
docker compose up --build -d              # rebuild after dependency changes
docker compose down                       # stop (data is kept)
docker compose down -v                    # stop and DELETE database/redis data
```

### Hot reload

- `client/src` and `client/public` are mounted, so Vite reloads changes automatically.
- `engine/` is mounted, so the Flask server restarts on Python changes.
- The Celery worker needs `docker compose restart worker`.
- After changing `package.json`, `requirements.txt`, `index.html`, `vite.config.ts`
  or a Dockerfile, rebuild with `docker compose up --build -d`.

## Local URLs

| URL | Description |
| --- | --- |
| http://localhost:5173 | React client (system status page) |
| http://localhost:5000/api/health | Engine health |
| http://localhost:5000/api/health/db | PostgreSQL check (`SELECT 1`) |
| http://localhost:5000/api/health/redis | Redis check (`PING`) |
| http://localhost:5000/api/health/worker | Celery worker check (runs a test task) |
| ws://localhost:5000/socket.io/ | Socket.IO endpoint |

## Available endpoints

| Method | Path | Success | Failure |
| --- | --- | --- | --- |
| GET | `/api/health` | 200 | – |
| GET | `/api/health/db` | 200 | 503 `DEPENDENCY_UNAVAILABLE` |
| GET | `/api/health/redis` | 200 | 503 `DEPENDENCY_UNAVAILABLE` |
| GET | `/api/health/worker` | 200 | 503 `DEPENDENCY_UNAVAILABLE` |

Socket.IO events: `server:welcome` (server → client on connect), `health:ping`
(client → server, acknowledged). Response and error formats are in [docs/API.md](docs/API.md).

```powershell
Invoke-RestMethod http://localhost:5000/api/health/db
```

## Testing

### Backend (Pytest)

Inside Docker, against real PostgreSQL (`drstim21_test` database) and Redis (DB 15):

```powershell
docker compose exec engine pytest
```

Tests use the separate `drstim21_test` database (they refuse to run against a database
whose name does not end in `_test`), apply the real migrations once, and empty all tables
before each test. Shared fixtures (`admin_user`, `author_user`, `angler_user`, `make_user`,
`fish_species`, `location`, `make_location`, `auth_headers`) are in `engine/tests/conftest.py`.

Locally, without Docker, only the tests that need no database run (database and Redis tests are skipped):

```powershell
cd engine
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

### Frontend

```powershell
cd client
npm ci
npm run lint        # ESLint
npm run typecheck   # TypeScript (tsc -b)
npm run build       # production build into client/dist
```

### Docker Compose configuration

```powershell
docker compose config --quiet
```

### Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` (and manually): frontend lint,
type check and build; backend tests against PostgreSQL and Redis service containers;
migration upgrade → drift check → downgrade → upgrade; the seed command (twice); OpenAPI
validation; `docker compose config` validation. Because the team pushes directly to `main`,
CI reports problems **after** they land — test before pushing.

## Database migrations

```powershell
docker compose exec engine flask db migrate -m "add catch_records table"
docker compose exec engine flask db upgrade
docker compose exec engine flask db check     # models and migrations in sync
```

The engine runs `flask db upgrade` on every start. **Only one person creates a migration
at a time** — see the rule in [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md#database-migrations)
and [database/README.md](database/README.md).

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `docker: cannot connect to the Docker daemon` / `dockerDesktopLinuxEngine` not found | Start Docker Desktop and wait until it says *Engine running*. |
| `required variable ... is missing a value` | You have no `.env`. Run `Copy-Item .env.example .env`. |
| `port is already allocated` (5000 or 5173) | Another program uses the port. Stop it, or change `ENGINE_PORT` / `CLIENT_PORT` in `.env`. If you change `ENGINE_PORT`, also update `VITE_API_URL`. |
| A service is `unhealthy` | `docker compose logs <service>`. The engine waits for `database` and `redis`. The client and worker wait for `engine`. |
| Status page shows Engine *Offline* | Check `docker compose logs engine` and that `VITE_API_URL` matches the Engine address used by your browser. |
| WebSocket *Offline* / CORS errors in the browser console | Add the exact origin you open the client from (e.g. `http://192.168.1.20:5173`) to `CORS_ORIGINS` in `.env`, then `docker compose up -d`. |
| Celery Worker *Offline* | `docker compose logs worker`. After changing tasks, run `docker compose restart worker`. |
| Changes are not picked up | Source changes reload automatically. Dependency or Dockerfile changes need `docker compose up --build -d`. |
| Database init script or credentials changed but nothing happens | Init scripts only run on an empty volume: `docker compose down -v` (deletes local data). |
| Testing from another computer | Use this machine's LAN IP in `VITE_API_URL`/`VITE_SOCKET_URL` and `CORS_ORIGINS`, allow ports 5173/5000 in Windows Firewall, then `docker compose up -d`. |
| Scripts fail with `\r` errors in containers | Files must use LF line endings. `.gitattributes` enforces this. Re-checkout the file. |
| `Multiple head revisions` from `flask db upgrade` | Two migrations were created in parallel. Follow the migration rule in docs/DEPENDENCIES.md. |
| `'seed-dev' is a development-only command` | `APP_ENV` is not `development`; dev tools are disabled on purpose. |

## Team responsibilities

| Member | Area | Frontend features |
| --- | --- | --- |
| Luka | Authentication, users and administration | `auth`, `users`, `admin` |
| Milos | Fishing locations and interactions | `locations`, `interactions` |
| Dusan | Catch records, notifications and reports | `catches`, `notifications`, `reports` |
| Dimitrije | Weather, infrastructure and integration | `weather` (+ Docker, CI) |

Each member implements both the frontend and the backend of their features
(about 25% of the workload each). Full list: [docs/TEAM.md](docs/TEAM.md).

## Git workflow

The team works directly on **`main`** (no feature branches, no required pull requests):

```powershell
git status
git pull --rebase origin main
# ... make and test a small change ...
git add <relevant-files>
git commit -m "feat(scope): descriptive message"
git pull --rebase origin main
git push origin main
```

Never force-push, never commit `.env` or other secrets, coordinate shared files and
migrations, and fix a broken `main` immediately. Details: [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md).
