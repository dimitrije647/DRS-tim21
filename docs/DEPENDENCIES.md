# Parallel Development and Ownership

How four people work on one `main` branch at the same time without blocking each other.
There is **no required order**: everyone can start immediately with the shared foundation
(seeded users and locations, test tokens, shared models, helpers and contracts).

## What the shared foundation provides

| Need | Provided by | Where |
| --- | --- | --- |
| Users with every role | `flask seed-dev` (dev DB), `admin_user` / `author_user` / `angler_user` / `make_user` fixtures (tests) | `app/services/dev_seed.py`, `tests/conftest.py` |
| Locations with real coordinates | `flask seed-dev` (7 locations, 9 species), `location` / `make_location` / `fish_species` fixtures | same |
| Authenticated requests before login exists | `flask dev-token <email>` (dev), `auth_headers(user)` fixture (tests) | `app/cli.py`, `tests/conftest.py` |
| Roles, ownership, current user | `UserRole`, `@login_required`, `@roles_required`, `ensure_owner_or_admin`, `get_current_user` | `app/models/enums.py`, `app/utils/auth.py` |
| Responses, errors, validation, pagination | `success_response`, `ApiError` subclasses, `get_json_object`, `paginate` | `app/utils/` |
| Serialisation of users/locations | `serialize_user`, `serialize_public_user`, `serialize_location` | `app/schemas/` |
| Redis keys, Socket.IO rooms | `redis_key()`, `user_room()`, `ADMINS_ROOM`, `location_room()` | `app/utils/redis_keys.py`, `app/sockets/rooms.py` |
| Frontend API access | `apiClient`, `tokenStore`, `getErrorMessage`, `getFieldErrors`, shared types | `client/src/services/`, `client/src/types/` |
| UI states | `LoadingState`, `ErrorState`, `EmptyState` | `client/src/components/` |
| Contracts | REST, WebSocket, DB, Redis, tasks | `docs/` |

## Members

### Luka — authentication, users, roles, profiles, author verification, administration

- **Starts with:** register/login/logout endpoints using `create_access_token_for()`,
  JWT blocklist (`token_in_blocklist_loader`, key `auth:blocklist:<jti>`), failed-login
  protection, `GET/PATCH /api/users/me`, author request model + migration, admin endpoints,
  `features/auth`, `features/users`, `features/admin`.
- **Does not block others:** everyone else uses seeded users and `flask dev-token` / the
  `auth_headers` fixture. The frontend token interface (`tokenStore`) already exists;
  Luka's login page only calls `tokenStore.setToken()`.
- **Others depend on Luka for:** the real login UI (until then, paste a dev token, see README),
  `author_request:*` events, the email task.
- **Owns shared:** `app/models/user.py`, `app/utils/auth.py`, `client/src/types/user.ts`,
  `client/src/services/authToken.ts`.

### Milos — locations, ratings, comments, favorites, popular locations, author profiles

- **Starts with:** location CRUD (model already exists), fish species endpoints,
  ratings/comments/favorites models + migrations, popular locations and top authors
  caches, `features/locations`, `features/interactions`.
- **Does not block others:** Dusan and Dimitrije use the seeded locations and the
  `FishingLocation` model directly; they never need Milos's endpoints to start.
- **Others depend on Milos for:** `average_rating`/`rating_count` on locations and data for reports.
- **Owns shared:** `app/models/location.py`, `app/schemas/location.py`, `client/src/types/location.ts`.

### Dusan — catches, following, catch notifications, statistics, PDF reports

- **Starts with:** `catch_records` and `location_followers` models + migrations
  (referencing `users`, `fishing_locations`, `fish_species`, which exist), catch diary and
  record catches endpoints, follow endpoints, `catch:recorded` / `location:catch_recorded`
  events and `location:subscribe`, statistics, report task, `features/catches`,
  `features/notifications`, `features/reports`.
- **Coordinate:** report contents with Luka (users) and Milos (locations, ratings); the
  notification UI also displays Luka's `author_request:*` events.
- **Owns shared:** `client/src/types/catch.ts`, `client/src/types/notification.ts`,
  `docs/WEBSOCKET.md` event table.

### Dimitrije — weather, suitability, caching, circuit breaker, infrastructure, integration

- **Starts with:** weather provider client with timeout + circuit breaker, Redis caching and
  last-known fallback, suitability algorithm, `GET /api/locations/{id}/weather|suitability`,
  weather tasks, `features/weather`. Seeded locations provide coordinates immediately.
- **Infrastructure owner:** Docker, Compose, CI, environment configuration, cross-machine testing.
- **Owns shared:** `docker-compose.yml`, Dockerfiles, `.github/workflows/ci.yml`,
  `.env.example`, `app/config.py`, `app/extensions.py`, `client/src/types/weather.ts`.

## Remaining dependencies (soft, not blocking)

| Consumer | Needs | From | Until it exists |
| --- | --- | --- | --- |
| everyone (frontend) | real login | Luka | `flask dev-token` + `tokenStore.setToken()` in the browser console |
| Dusan, Dimitrije | location CRUD | Milos | seeded locations / fixtures |
| Dusan (reports) | ratings data, user data | Milos, Luka | report on what exists; agree on columns early |
| Milos, Dusan, Dimitrije | token blocklist / logout | Luka | tokens simply expire (1 h) |
| Dusan (notifications UI) | `author_request:*` events | Luka | contract in WEBSOCKET.md |
| Locations UI | `average_rating`, `rating_count` | Milos | fields are optional in the types |

## Feature-local files first

Most work happens in files only one person edits. Auto-discovery removes the classic
"registry" conflicts:

| You add… | Location | Registration |
| --- | --- | --- |
| a model | `engine/app/models/<feature>.py` | automatic (`app/models/__init__.py` imports every module) |
| an HTTP blueprint | `engine/app/routes/<feature>.py` with `bp = Blueprint(..., url_prefix="/api/...")` | automatic |
| Socket.IO handlers | `engine/app/sockets/<feature>.py` | automatic |
| Celery tasks | `engine/app/tasks/<feature>.py` | automatic |
| services / schemas | `engine/app/services/<feature>_service.py`, `engine/app/schemas/<feature>.py` | import where used |
| tests | `engine/tests/test_<feature>.py` | pytest discovers them |
| frontend pages/components/api | `client/src/features/<feature>/` | – |
| frontend routes | `client/src/features/<feature>/routes.tsx` exporting `routes` | automatic (`App.tsx` uses `import.meta.glob`) |

Several blueprints may share a URL prefix (e.g. Dusan's `follow` and Dimitrije's
`weather` routes both live under `/api/locations/<id>/...`) as long as the full paths differ.

## Shared files — coordinate before editing

Announce in the team chat **before** editing, keep the change small, commit and push it
on its own, and tell the others to pull.

| File(s) | Coordinator | Notes |
| --- | --- | --- |
| `engine/app/__init__.py` (factory), `engine/app/extensions.py` | Dimitrije | rarely needs changes thanks to auto-discovery |
| `engine/app/config.py`, `.env.example`, `docker-compose.yml` | Dimitrije | every new env variable goes in all three + docs/API.md §5 |
| `engine/app/models/user.py`, `engine/app/utils/auth.py` | Luka | other features read, do not change |
| `engine/app/models/location.py`, `engine/app/schemas/location.py` | Milos | |
| `engine/app/models/enums.py` | owner of the enum | changing values needs a migration and type updates |
| `engine/migrations/versions/` | see migration rule below | |
| `engine/app/utils/*` (responses, errors, validation, pagination, time, redis_keys) | Dimitrije | additions welcome; no breaking changes without agreement |
| `engine/requirements.txt`, `client/package.json` + `package-lock.json` | Dimitrije | see dependency rule below |
| `client/src/types/*.ts` | file owner (see headers) | must match `docs/openapi.yaml` |
| `client/src/services/*`, `client/src/App.tsx`, `client/src/components/*` | Dimitrije | |
| `docs/openapi.yaml`, `docs/API.md` | each owner edits **their own section** | change contract + types + code in the same commit |
| `.github/workflows/ci.yml`, Dockerfiles | Dimitrije | |

## Database migrations

Alembic migrations form a chain; two people generating migrations from the same
starting point create **two heads** and break `flask db upgrade` for everyone. Rule:

1. **Announce** "I'm creating a migration" in the team chat (one person at a time).
2. `git pull --rebase origin main`, then `docker compose exec engine flask db upgrade`.
3. Change the model, then `docker compose exec engine flask db migrate -m "<what changed>"`.
4. **Review** the generated file (constraint names, `ondelete`, server defaults, no
   unexpected drops), then `flask db upgrade`, run the tests and `flask db check`.
5. Commit the model **and** the migration together, push immediately, and announce "done".
6. If someone pushed a migration first (`flask db heads` shows two heads after pulling):
   delete your **unpushed** migration file, `flask db upgrade`, and generate it again.
   Never edit or delete a migration that is already on `main`; fix forward with a new one.

Migrations must never delete data silently. Renames use `op.alter_column` / `op.rename_table`,
not drop + create.

## Dependencies (packages)

Adding a Python or npm package: announce it, add an exact version
(`requirements.txt` direct section / `npm install <pkg>@<version>`), rebuild
(`docker compose up --build -d`), run all checks, and commit the dependency files in a
**separate small commit** so conflicts are easy to resolve. Never edit
`package-lock.json` by hand; on a conflict, take `main`'s version and re-run `npm install`.
