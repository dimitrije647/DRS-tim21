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
| `locations:popular` | string (ordered JSON array) | 600 s default | Canonical top 50, disabled by default. |
| `locations:popular:build` | string (random ownership token) | 30 s | Temporary right to publish a rebuild. |
| `locations:detail:<id>` | string (JSON) | 5 min | Optional detail cache. Delete on update/delete of that location, its ratings or comments count. |
| `authors:top` | string (ordered JSON array) | 600 s default | Canonical top 50 publishers, disabled by default. |
| `authors:top:build` | string (random ownership token) | 30 s | Temporary right to publish a rebuild. |

**Invalidate on write, rebuild on read** (cache-aside). The writer deletes the
affected keys after commit. The next enabled reader rebuilds from PostgreSQL.
Never update a cached value in place.

#### Popular locations

Engine forwards `POPULAR_LOCATIONS_CACHE_ENABLED=false` and
`POPULAR_LOCATIONS_CACHE_TTL_SECONDS=600` (1–86400 integer seconds).
With reads off, GET requests use the original
PostgreSQL ranking at the requested limit and perform no ranking Redis operations.

When enabled, the existing application client (DB 0) uses cache-aside after limit
validation. All limits share one SQL-ordered array, for example
`[{"id":12,"score":7},{"id":21,"score":7},{"id":4,"score":-3}]`.
Scores are internal. An empty array is a hit and requires no SQL. Reads never
extend expiry. No profiles, membership flags, serialized locations or rating
summaries are cached.

* On a hit, slice first. PostgreSQL loads the locations with public authors,
  ratings grouped only for those IDs, and a second query for fish species.
  Restore array order before serialization. A missing selected location triggers
  one rebuild attempt instead of returning a partial list.
* A Lua read removes wrong-type or oversized values (over 64 KiB) atomically.
  On a miss or invalid entry, Lua checks that the key is absent or still holds
  the observed stale bytes, acquires a random token with `SET NX EX 30` and
  removes any matching stale value in the same operation. A competing reader
  uses PostgreSQL at its own limit without waiting or publishing.
* The owner queries the top 50 after acquisition and returns the requested slice
  from those rows. One Lua script checks the token, writes only to an absent
  data key with absolute TTL and releases ownership. Expired, replaced or
  revoked owners cannot publish or release another owner's token.
* Redis read or acquisition errors log a warning and fall back to SQL.
  Publication failure preserves the SQL result. Database errors propagate,
  with best-effort token cleanup after a failed rebuild.

#### Top authors

Engine forwards `TOP_AUTHORS_CACHE_ENABLED=false` and
`TOP_AUTHORS_CACHE_TTL_SECONDS=600`. Both ranking TTLs accept 1–86400 integer
seconds. With reads off, the public endpoint ranks the requested limit directly
in PostgreSQL. Internal reports can call `ranked_authors(5)` directly.

When enabled, `authors:top` holds one ordered top-50 array for all limits.
For example, two publishers could produce the following value.

```json
[
  {"id":12,"average_rating_hundredths":467,"rating_count":6,"location_count":3},
  {"id":35,"average_rating_hundredths":null,"rating_count":0,"location_count":2}
]
```

PostgreSQL ranks by unrounded mean. Store its rounded display value in integer
hundredths (467 means 4.67) and preserve array order even for equal displayed
means. Unrated publishers have zero ratings and a null mean. An empty array
needs no SQL. On a hit, slice first and load current AUTHOR or ADMIN users
with an existing publication using a batched existence check. Load only those
publishers' largest catches in one further query. Identity, images, registration
dates and catch details stay in PostgreSQL. Counts and averages reflect the
cached ranking and can differ from the current individual profile.

Both rankings use the same 64 KiB limit, absolute expiration and Lua ownership
protocol described above. A missing or ineligible selected author triggers
one rebuild attempt. Acquisition rechecks type and length before comparing
observed bytes and leaves unexpected replacements intact. A competing reader
or Redis read/acquisition failure falls back to the requested SQL limit.
The owner ranks 50 after acquisition, prepares the requested profiles with
their catches, then publishes conditionally. Publication failures preserve
the SQL response. Rebuilding after eligibility checks assumes PostgreSQL
READ COMMITTED so the ranking statement obtains a fresh snapshot.

#### Ranking invalidation

The flags control reads and publication only. Services authorize and validate,
write to PostgreSQL, complete the outer commit, then synchronously attempt one
Redis DEL before returning success. Flushes, rejected requests and rolled-back
transactions do not invalidate. This applies even with both flags off and on
successful no-ops (same rating, repeated favorite state, unchanged edits or seed).

| Committed operation | Popular locations | Top authors |
| --- | --- | --- |
| Location create, update or delete, including cascaded interactions | Yes | Yes |
| Rating create, update or delete | Yes | Yes |
| Favorite add or remove | Yes | No |
| Development seed, once after its final commit | Yes | Yes |
| Comments, catches, ordinary registration | No | No |
| Future publisher eligibility change across the ANGLER boundary | No | Yes |
| Future ownership reassignment or user deletion cascading ratings | Yes | Yes |
| Future user deletion cascading only favorites among ranking inputs | Yes | No |
| Public names, images, species display edits, AUTHOR ↔ ADMIN | No | No |

Use `invalidate_both_rankings()` for one atomic four-key deletion in standalone
Redis. Each single-ranking helper deletes exactly the data key and its build
key together. This revokes an older builder's publication rights. Bulk imports,
deletions and future services must apply the matrix to all direct and cascaded
effects. Direct SQL outside the services bypasses these hooks. The operator must
invalidate affected pairs after commit. Fresh eligibility checks alone cannot
discover newly eligible publishers outside the cached selection.

PostgreSQL and Redis do not share a transaction. An in-flight reader can return
the order it already obtained. Redis errors log a sanitized warning without
rolling back a committed write, failing the response or retrying in application
code. A timeout may occur before or after deletion. Existing stale entries can
survive until absolute expiry. If deletion failed, an older builder may still
publish before its token expires, starting a new ranking TTL. For an isolated
failure with normal expiration, the practical window can approach 30 + 600 =
630 seconds at defaults. This is a conditional estimate, not a consistency guarantee.

Stale recovery compares observed bytes. It protects changed replacements but
cannot distinguish byte-identical generations (ABA). A delayed reader can
evict an identical newer entry unnecessarily. Any rebuild still needs fresh
ownership before calculating its ranking, so this does not authorize publication
of a pre-ownership snapshot.

Pytest gives all tests private ranking keys and suppresses only ranking
invalidation by default. The three ranking cache integration modules request
`real_rankings` to restore production invalidation after checking configured
and actual Redis DB 15. Before migrations and table resets, the shared database
fixtures require `SELECT current_database()` on the connection doing the work
to match the configured database name ending in `_test`. Teardown deletes only the four
UUID-scoped keys and an unrelated test sentinel.

#### Controlled development activation

Keep both defaults off pending approval. First deploy the invalidation-capable
writers everywhere with ranking reads disabled, including workers and CLI jobs.
Drain older processes. Recreate every Engine and worker instance from the
intended checkout. Confirm container IDs changed and all instances are healthy
with `docker compose ps`. The example assumes one instance per service.
Compose bind-mounts `./engine` at `/app`. Rebuild the shared image if its
dependencies or image contents changed. Keep PostgreSQL and Redis running.
Use a quiet development window and a fresh PowerShell session. Check every
Docker exit code and abort activation if cleanup or verification fails.

The check below loads the application entry point to inspect effective Flask
configuration in each container. A new Python process verifies the current
environment and available source. It cannot independently prove what a running
Flask or Celery process has loaded. Require recreation, worker readiness and
the live HTTP-to-Redis checks below before accepting activation. Insert those
checks in the indicated try block before running this temporary procedure.

```powershell
$flags = 'POPULAR_LOCATIONS_CACHE_ENABLED','TOP_AUTHORS_CACHE_ENABLED'
$saved = @{}
foreach ($flag in $flags) {
    $saved[$flag] = [Environment]::GetEnvironmentVariable($flag, 'Process')
}
function Test-RankingContainers([string]$expected) {
    foreach ($service in 'engine','worker') {
        docker compose exec -T $service python -B -c "from run import app; from app.services import ranking_cache as r; c=app.config; flags=(c['POPULAR_LOCATIONS_CACHE_ENABLED'],c['TOP_AUTHORS_CACHE_ENABLED']); print(flags,c['POPULAR_LOCATIONS_CACHE_TTL_SECONDS'],c['TOP_AUTHORS_CACHE_TTL_SECONDS']); raise SystemExit(0 if callable(r.invalidate_both_rankings) and flags == ($expected,$expected) else 1)"
        if ($LASTEXITCODE) { throw "Check failed for $service" }
    }
}
try {
    foreach ($flag in $flags) { [Environment]::SetEnvironmentVariable($flag,'false','Process') }
    docker compose up -d --no-deps --force-recreate --wait engine worker
    if ($LASTEXITCODE) { throw 'Deployment failed' }
    Test-RankingContainers False
    docker compose exec -T redis redis-cli -e -n 0 DEL locations:popular locations:popular:build authors:top authors:top:build
    if ($LASTEXITCODE) { throw 'Ranking cleanup failed' }
    foreach ($flag in $flags) { [Environment]::SetEnvironmentVariable($flag,'true','Process') }
    docker compose up -d --no-deps --force-recreate --wait engine worker
    if ($LASTEXITCODE) { throw 'Activation failed' }
    Test-RankingContainers True
    # Required: run the live checks below here, with nested try/finally cleanup.
} finally {
    try {
        foreach ($flag in $flags) { [Environment]::SetEnvironmentVariable($flag,'false','Process') }
        docker compose up -d --no-deps --force-recreate --wait engine worker
        if ($LASTEXITCODE) { throw 'Deactivation failed' }
        Test-RankingContainers False
    } finally {
        foreach ($flag in $flags) { [Environment]::SetEnvironmentVariable($flag,$saved[$flag],'Process') }
    }
}
```

**Mandatory live checks.** The Redis container already sets REDISCLI_AUTH.
Never print credentials, bearer tokens or ownership values. Pause other readers
and use `docker compose exec -T redis redis-cli -e -n 0` with `EXISTS`, `TTL`
and `PEXPIRETIME` on the four named keys only. Fail the check on any discrepancy.

1. In a nested try/finally, create a disposable location via HTTP. Use an angler
   with no rating or favorite there. Verify all four keys are absent.
2. GET `/api/locations/popular` and `/api/authors/top` from the running Engine.
   Each cold read must populate its data key with positive TTL bounded by its
   configured lifetime and leave no build key. Record both absolute expirations.
3. Repeat both GETs with a smaller limit. Verify matching response prefixes
   and unchanged absolute expirations.
4. Commit a rating via HTTP. Immediately verify both pairs are absent. GET
   both rankings again and confirm repopulation, current scores and order,
   publication counts and rating summaries against the controlled data.
5. Record the new author expiration. Add a favorite via HTTP. Verify only the
   Popular pair disappears and the author expiration stays unchanged. Rebuild
   Popular via GET and check the resulting order. Refresh `/rankings` and
   compare it with the API.
6. In the nested finally, remove temporary interactions and the disposable
   location, even if a check failed. Verify cleanup before leaving the session.

Restoring an old score or favorite membership cannot restore historical timestamps.
The outer finally leaves containers disabled and restores prior shell overrides.
Check those overrides before future Compose runs. Do not edit the local .env.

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
