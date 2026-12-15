# Background Tasks (Celery)

The `worker` container runs Celery 5 with the Engine image
(`celery -A run:celery_app worker --concurrency=2`). Redis DB 1 is the broker, DB 2 the
result backend. Every task runs inside a Flask application context, so models,
`db.session`, `socketio.emit` and configuration work as in a request.

**Implemented:** `health.ping` (used by `GET /api/health/worker`). Everything else below is planned.

## Conventions

- **Location:** one module per feature in `engine/app/tasks/` (imported automatically):
  `tasks/notifications.py`, `tasks/reports.py`, `tasks/weather.py`.
- **Names:** `@shared_task(name="<area>.<action>")`, e.g. `reports.generate_pdf`.
  The name is the contract; do not rename tasks that may already be queued.
- **Arguments:** JSON-serialisable ids and small values only (never model objects,
  never passwords or tokens). Reload data from the database inside the task.
- **Queue after commit:** call `task.delay(...)` after `db.session.commit()`, so the
  worker sees the data.
- **Idempotent:** a task may run more than once (retries, worker restart). Design it so a
  second run does no harm (check status before acting).
- **Retries:** for external services use `autoretry_for=(...)`, `retry_backoff=True`,
  `retry_jitter=True`, `max_retries=3`.
- **Time limits:** set `soft_time_limit` / `time_limit` for anything that calls out or renders.
- **Results:** status the client needs lives in PostgreSQL or Redis (e.g. `reports:job:<id>`),
  not only in the Celery result backend (expires after 1 h).
- **Real-time results:** tasks notify users with
  `socketio.emit(event, payload, to=user_room(user_id))` (through the Redis message queue).
- **Logging:** `current_app.logger` / `logging.getLogger(__name__)`; never log personal data.
- **Testing:** tests run tasks eagerly (`task_always_eager` in `TestingConfig`); call the
  task function or `.delay()` and assert on the effects.
- **After changing tasks:** `docker compose restart worker` (the worker does not hot-reload).

## Planned tasks

### Email notifications — Luka

| Task | Arguments | Triggered by | Does |
| --- | --- | --- | --- |
| `notifications.send_email` | `to_user_id`, `template`, `context` (small dict) | author request decided, account events | Renders a text/HTML template and sends it via SMTP. Retries with backoff on SMTP errors (max 3). |

- SMTP settings (`MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`,
  `MAIL_DEFAULT_SENDER`) come from the environment; in development, a `MAIL_BACKEND=console`
  option should log the email instead of sending it, so no external service is needed.
- Seeded accounts use `@example.com` addresses, which never receive mail.

### PDF report generation — Dusan

| Task | Arguments | Triggered by | Does |
| --- | --- | --- | --- |
| `reports.generate_pdf` | `report_id` | `POST /api/admin/reports` (202) | Reads the job from `reports:job:<id>`, sets `RUNNING`, queries PostgreSQL, renders the PDF, writes the file, sets `COMPLETED` (or `FAILED` with an error message), then emits a `report:ready` notification to the requesting admin's `user:<id>` room. |

- Files: `REPORTS_DIR` (proposed `engine/instance/reports/`, already ignored by Git);
  file name `<report_id>.pdf`. The engine and worker share the `./engine` bind mount, so the
  engine can serve the file at `GET /api/admin/reports/{id}/download`.
- Clean-up: delete the file when the Redis job key expires (e.g. a periodic clean-up
  task or on download after expiry).
- The PDF library (e.g. ReportLab or WeasyPrint) is Dusan's choice; add it to
  `requirements.txt` following the dependency rule in DEPENDENCIES.md. Add `report:ready`
  to WEBSOCKET.md and the frontend `NotificationDataMap` when implemented.
- Report contents use data owned by Luka (users) and Milos (locations, ratings); agree on
  the queries/columns with them.

### Weather and fishing suitability — Dimitrije

| Task | Arguments | Triggered by | Does |
| --- | --- | --- | --- |
| `weather.refresh_forecast` | `location_id` | cache miss in the API, or the periodic refresh | Calls the provider with a timeout through the circuit breaker; on success writes `weather:forecast:<id>` and `weather:last_known:<id>`; on failure records it in `weather:circuit:<provider>`. |
| `weather.calculate_suitability` | `location_id` | after `refresh_forecast` succeeds | Computes the fishing suitability score from the forecast and location data and caches `weather:suitability:<id>`. |
| `weather.refresh_all` (optional) | – | periodic | Queues `refresh_forecast` for locations that were requested recently, so popular locations stay warm. |

- The HTTP endpoints should answer from cache / last-known data immediately and queue a
  refresh in the background, rather than block the request on the provider.
- **Periodic scheduling** needs Celery beat, which would be a sixth container
  (`scheduler`, same image, `celery -A run:celery_app beat`). Adding it is Dimitrije's
  decision; until then, refresh on demand.
