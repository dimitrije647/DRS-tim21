# Database (PostgreSQL)

The `database` service runs the official `postgres:18-alpine` image. Only the
Engine (`engine` and `worker` containers) connects to it. The client never does.

| Item | Value |
| --- | --- |
| Host (inside Docker network) | `database:5432` |
| Published to the host machine | No (internal network only) |
| Data volume | `postgres_data` → `/var/lib/postgresql` |
| Credentials | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` from `.env` |
| Test database | `${POSTGRES_DB}_test`, created by `init/01-create-test-database.sh` |

## Schema and migrations

The schema is managed only through **Flask-Migrate (Alembic)** migrations in
`engine/migrations/`. Do not create tables by hand or with `db.create_all()`.

```powershell
# 1. Add or modify a model in engine/app/models/<feature>.py (imported automatically)
# 2. Generate a migration (announce it first, see the rule below)
docker compose exec engine flask db migrate -m "describe the change"
# 3. Review the generated file in engine/migrations/versions/, then apply and check it
docker compose exec engine flask db upgrade
docker compose exec engine flask db check
```

The `engine` container runs `flask db upgrade` automatically on every start.

- Data model, constraints and deletion rules: [docs/DATABASE.md](../docs/DATABASE.md).
- **One migration at a time**: the team rule is in
  [docs/DEPENDENCIES.md](../docs/DEPENDENCIES.md#database-migrations). If
  `flask db heads` shows more than one head, regenerate your unpushed migration.
- Every migration needs a working `downgrade()`. CI runs upgrade → `flask db check` →
  downgrade to `base` → upgrade on a fresh database.
- Never edit a migration that is already on `main`; add a new one.

Current migrations:

| Revision | Description |
| --- | --- |
| `195af9e5203d` | Initial shared models: `users`, `fish_species`, `fishing_locations`, `location_fish_species` |

## Development seed data

```powershell
docker compose exec engine flask seed-dev
```

Adds 6 development accounts (1 admin, 2 authors, 3 anglers), 9 fish species and 7 fishing
locations. Idempotent and non-destructive; disabled when `APP_ENV=production`.
Accounts and passwords: [README](../README.md#development-data-and-test-accounts).

## Useful commands

```powershell
# Open psql inside the container
docker compose exec database psql -U drstim21 -d drstim21

# Show the current migration revision / heads
docker compose exec engine flask db current
docker compose exec engine flask db heads

# List seeded users and locations
docker compose exec database psql -U drstim21 -d drstim21 -c "SELECT id, email, role FROM users ORDER BY id"

# Reset ALL local data (deletes the volume; the init script runs again)
docker compose down -v
```

## Init scripts

Files in `database/init/` are mounted into `/docker-entrypoint-initdb.d/` and run
**only once**, when the data volume is empty. After changing them, run
`docker compose down -v` to recreate the volume.
