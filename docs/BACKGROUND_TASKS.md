# Background Tasks (Celery)

The `worker` container runs Celery 5 with the Engine image
(`celery -A run:celery_app worker --concurrency=2`). Redis DB 1 is the broker, DB 2 the
result backend. Every task runs inside a Flask application context, so models,
`db.session`, `socketio.emit` and configuration work as in a request.

**Implemented:** `health.ping` (used by `GET /api/health/worker`) and
`comments.notify_author` (new location comments).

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

## Comment email

After a comment POST commits, the Engine publishes one `comments.notify_author`
event through the existing Celery broker. Every permitted role triggers the same
flow, including a location author commenting on their own location. Failed requests,
rolled-back writes, PATCH and DELETE do not publish. The HTTP handler never waits
for a task result or contacts SMTP.

The JSON event contains comment, commenter, location and original author IDs,
the original commenter and location names, and the validated title and content.
The worker reads only the original author's current registered email and releases
the database session before delivery. No recipient address is accepted from the
client or added to the event. Edits, renames and deletion of the comment, commenter
or location do not cancel or rewrite the event. A missing author skips delivery.
The subject is fixed. All submitted text goes in the plain-text body. Task log
arguments are redacted, but the broker carries the original text until processing.

### Delivery and failures

Publication uses two-second Redis connect and socket timeouts with no application
publish retries. A failure is logged and POST still returns 201. Delivery is
best effort. A crash between commit and publication or a broker outage can lose
an event. There is no outbox, delivery ledger or exactly-once guarantee. Retries
after ambiguous SMTP acceptance or duplicate task execution can send duplicate mail.

Before confirmed acceptance, the worker retries transient network failures,
SMTP 4xx responses and operational database lookup failures up to three times
after the first attempt, with exponential
backoff and jitter. SMTP 5xx responses and invalid configuration are permanent
failures. SMTP sockets use a five-second timeout. Task soft and hard limits are
25 and 30 seconds. Delivery failures cannot roll back the comment.

For the single recipient, successful submission requires an empty refusal
mapping from `send_message`. A refusal returned or raised by SMTP follows the
same 4xx/5xx rules. Once the server accepts the message, a failed QUIT or
socket close only produces a redacted warning. Cleanup cannot trigger another
submission or replace a delivery failure. Server acceptance does not verify inbox
delivery. If the final reply is lost, the worker cannot tell whether the server
accepted the message.

### Worker mail configuration

Compose passes mail settings only to the worker. The default `MAIL_BACKEND=console`
prepares the message and logs a redacted confirmation without contacting any server.
For SMTP set `MAIL_BACKEND=smtp`, `MAIL_SERVER`, `MAIL_PORT` (default 587) and
`MAIL_DEFAULT_SENDER` to a valid sender. SMTP requires STARTTLS with certificate
verification. Set both `MAIL_USERNAME` and `MAIL_PASSWORD` for authenticated
submission or leave both empty for a deliberately unauthenticated relay.
Setting only one causes a permanent configuration failure before connecting.
Console mode ignores these credentials. Keep credentials in the local environment.
After environment changes, recreate the worker with
`docker compose up -d --no-deps --force-recreate worker`.

### Safe local verification

With the Compose stack running, run these commands from the repository root.
Use the dedicated test databases only. The tests reset the PostgreSQL test tables.

```sh
docker compose config --quiet
docker compose exec worker celery -A run:celery_app inspect registered --timeout 5
docker compose exec engine pytest -q tests/test_comment_notifications.py
```

Look for `comments.notify_author` in the registered tasks. Restart the worker
after code changes if necessary. The test module checks message contents with
mock SMTP and runs a separate solo Celery worker with a unique test Redis key
prefix, test PostgreSQL and console mail. To repeat only that worker check, run
`docker compose exec engine pytest -q tests/test_comment_notifications.py::test_separate_worker`.
Neither check sends external mail or requires SMTP credentials. Real external
SMTP delivery remains unverified.

## Planned tasks

### Email notifications — Luka

| Task | Arguments | Triggered by | Does |
| --- | --- | --- | --- |
| `notifications.send_email` | `to_user_id`, `template`, `context` (small dict) | author request decided, account events | Renders a text/HTML template and sends it via SMTP. Retries with backoff on SMTP errors (max 3). |

- The shared plain-text transport in `app/services/email_service.py` and the worker
  configuration above are available for future account notifications.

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
