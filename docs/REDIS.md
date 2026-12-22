# Redis Conventions

Redis 8 runs in the `redis` container (internal network only, password from `.env`,
AOF persistence, `maxmemory 256mb`, policy **`volatile-lru`**: only keys **with a TTL**
can be evicted under memory pressure).

## Logical databases

| DB | Used for | Owner |
| --- | --- | --- |
| 0 | Application keys (this document) and the Socket.IO message queue (pub/sub channel `flask-socketio`) | everyone, by namespace |
| 1 | Celery broker (queue `celery`, `_kombu.*`, `unacked*`) — never touch directly | Dimitrije |
| 2 | Celery results (`celery-task-meta-<task_id>`, expire after 1 h) | Dimitrije |
| 15 | Automated tests (`TEST_REDIS_URL`) | – |

## Key naming

`<namespace>:<entity>:<id or qualifier>` — lowercase, no spaces. Build keys with
`redis_key()` (`engine/app/utils/redis_keys.py`), which rejects unknown namespaces
and invalid parts:

```python
from app.utils.redis_keys import redis_key
redis_key("weather", "forecast", location.id)   # "weather:forecast:7"
```

| Namespace | Owner | Responsible for |
| --- | --- | --- |
| `auth` | Luka | failed logins, lockouts, JWT blocklist |
| `users` | Luka | (reserved) |
| `locations` | Milos | popular locations, other location caches |
| `authors` | Milos | top authors |
| `catches` | Dusan | (reserved, e.g. record catches cache) |
| `stats` | Dusan | admin statistics cache |
| `reports` | Dusan | report job status |
| `weather` | Dimitrije | forecasts, last-known fallback, circuit breaker, suitability |

A new namespace is added to `NAMESPACES` in `redis_keys.py` and to this table
(shared file — announce it). The **namespace owner** is responsible for writing,
expiring and invalidating its keys; other features only read them.

## Keys, TTLs and invalidation

All TTL values are proposals; make them configuration values (`app/config.py` + `.env.example`).

### Authentication (Luka)

| Key | Type | TTL | Purpose / invalidation |
| --- | --- | --- | --- |
| `auth:failed_logins:<email hash>` | string counter (`INCR`) | 15 min window, set on first failure (`EXPIRE ... NX`) | Failed login attempts per normalised email. Deleted on successful login and when the lock is set. |
| `auth:lockout:<email hash>` | string (`1`) | lock duration, 15 min | Set when the counter reaches the limit (3). While present, login returns `429` with `retry_after_seconds = TTL`, even for the correct password. Expires by itself; admin unlock = `DEL`. |
| `auth:blocklist:<jti>` | string (`1`) | remaining token lifetime (`exp - now`) | Logout / revoked tokens. Checked by `token_in_blocklist_loader` (HTTP) and by `resolve_user_from_token()` (Socket.IO). Expires when the token would have expired anyway. |

Use the **email**, not the user id, so unknown emails are rate-limited too. `<email hash>`
is the SHA-256 hex digest of the normalised email (no personal data in Redis, and always a
valid key part). The limit and lock time default to 3 and 900 s (`app/services/login_attempts.py`)
and can be overridden with the config values `LOGIN_MAX_FAILED_ATTEMPTS` / `LOGIN_LOCKOUT_SECONDS`.
If Redis is down: fail **closed** for the blocklist check (return 503 rather than accept
a possibly revoked token) and fail open for the failed-login counter (log a warning).

### Locations and authors (Milos)

| Key | Type | TTL | Purpose / invalidation |
| --- | --- | --- | --- |
| `locations:popular` | string (JSON list of location ids + scores) | 10 min | Popular locations. Delete (`DEL`) when a rating or favorite changes, or when a location is created/updated/deleted. |
| `locations:detail:<id>` | string (JSON) | 5 min | Optional detail cache. Delete on update/delete of that location, its ratings or comments count. |
| `authors:top` | string (JSON) | 10 min | Top authors. Delete when locations or ratings change. |

Rule: **invalidate on write, rebuild on read** (cache-aside). The writer deletes the key
after the database commit; the next reader recomputes it from PostgreSQL and stores it with a TTL.
Never update a cached value in place.

### Catches, statistics and reports (Dusan)

| Key | Type | TTL | Purpose / invalidation |
| --- | --- | --- | --- |
| `stats:admin` | string (JSON) | 5 min | Admin statistics cache. May be stale up to the TTL; no explicit invalidation needed. |
| `reports:job:<report_id>` | hash (`status`, `type`, `requested_by`, `requested_at`, `completed_at`, `file`, `error`) | 24 h | Report job status written by the API (PENDING) and the worker (RUNNING/COMPLETED/FAILED). The PDF itself is a file (see BACKGROUND_TASKS.md), deleted together with the key. |

### Weather (Dimitrije)

| Key | Type | TTL | Purpose / invalidation |
| --- | --- | --- | --- |
| `weather:forecast:<location_id>` | string (JSON `WeatherForecast`) | 30 min | **Fresh** forecast cache. Served while present. |
| `weather:last_known:<location_id>` | string (JSON `WeatherForecast` incl. `fetched_at`) | 7 days, renewed on every successful fetch | **Last-known fallback**. Written together with the fresh cache. Used when the provider fails or the circuit is open, even though the fresh key has expired → response has `is_stale: true`. |
| `weather:suitability:<location_id>` | string (JSON `FishingSuitability`) | same as forecast | Cached result; recomputed when the forecast changes. |
| `weather:circuit:<provider>` | hash (`state` = `CLOSED`/`OPEN`/`HALF_OPEN`, `failures`, `opened_at`) | none | Circuit breaker state shared by all Engine and worker processes. |
| `weather:circuit:<provider>:cooldown` | string | open duration, e.g. 60 s | While present the circuit stays OPEN; when it expires the next request is a HALF_OPEN probe. |

Why two forecast keys: the fresh key must expire so data is refreshed, but the requirement
is that **expired current weather may still be shown** as a fallback. Keeping it in a
separate long-lived key means normal cache expiry never deletes the fallback.
Because `volatile-lru` may evict TTL keys under memory pressure, the fallback is
best-effort; if it is gone the API returns `503 DEPENDENCY_UNAVAILABLE`.

### Celery and Socket.IO (infrastructure, Dimitrije)

- Celery uses DB 1 (broker) and DB 2 (results, `result_expires = 3600`). Application code
  never reads these keys; use `AsyncResult(task_id)` instead.
- Socket.IO uses the pub/sub channel `flask-socketio` on DB 0 (no stored keys).

## Rules for everyone

- Always set a TTL on cache keys (`SET key value EX <seconds>`); only keys documented
  above as "none" may live without one.
- Store JSON strings for structured values; keep values small (< 100 KB).
- Never store passwords, full tokens or personal data in Redis (the blocklist stores `jti` only).
- Never use `KEYS *` or `FLUSHDB` in application code; use `SCAN` if iteration is needed.
- Redis is a cache, not the source of truth (except the blocklist, lockouts and circuit
  state, which are short-lived by design). Everything else must be rebuildable from PostgreSQL.
