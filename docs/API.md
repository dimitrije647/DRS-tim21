# API Contract

Shared agreement for the Engine REST API. The machine-readable version is
[`openapi.yaml`](openapi.yaml) (OpenAPI 3.1, validated in CI). Real-time events are in
[WEBSOCKET.md](WEBSOCKET.md). Frontend types: `client/src/types/`.

> **Status.** See `x-status` in [openapi.yaml](openapi.yaml) for the current REST
> implementation status of each endpoint. Planned endpoints are contracts for
> their owners to implement; there are no placeholder or fake responses.

- Base URL (local): `http://localhost:5000/api`
- Format: JSON (`Content-Type: application/json`), UTF-8; field names `snake_case`
- IDs: integers (reports: UUID strings)
- Enum values: `UPPER_SNAKE_CASE` strings (`ANGLER`, `RIVER`, `ALL_YEAR`, …)

## 1. Conventions

### Success responses

```json
{ "data": { "id": 1, "name": "Srebrno jezero — north shore" } }
```

Lists are paginated:

```json
{
  "data": [{ "id": 1 }, { "id": 2 }],
  "meta": { "page": 1, "per_page": 20, "total": 42, "pages": 3 }
}
```

- `POST` that creates → `201` with the new resource in `data`.
- `DELETE` and idempotent toggles (`PUT …/favorite`) → `204` with no body.
- Background work (PDF reports) → `202` with a job resource.
- Helpers: `success_response()`, `no_content_response()` (`app/utils/responses.py`).

### Error responses

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The submitted data is invalid.",
    "details": { "latitude": ["Must be between -90 and 90."] }
  }
}
```

- `code`: stable `UPPER_SNAKE_CASE`, safe for the client to branch on.
- `message`: human-readable. Never contains stack traces, SQL, hostnames or secrets.
- `details`: optional. For `VALIDATION_ERROR` it maps **field → list of messages**.
- Raise an exception from `app/utils/errors.py` anywhere in a request:
  `ValidationError`, `UnauthorizedError`, `ForbiddenError`, `NotFoundError`,
  `ConflictError` (or `ApiError(status=…, code=…)`). Database constraint violations
  that slip through become `409 CONFLICT`; unexpected exceptions become `500`.

| Status | Codes | When |
| --- | --- | --- |
| 200 | – | Read or update succeeded |
| 201 | – | Resource created |
| 202 | – | Background job accepted |
| 204 | – | Deleted / toggled (no body) |
| 400 | `BAD_REQUEST`, `VALIDATION_ERROR` | Invalid input or query parameters |
| 401 | `AUTHORIZATION_REQUIRED`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `INVALID_CREDENTIALS` | Missing/invalid token, wrong login |
| 403 | `FORBIDDEN` | Authenticated, but wrong role or not the owner |
| 404 | `NOT_FOUND` | Unknown resource or route |
| 405 | `METHOD_NOT_ALLOWED` | Wrong HTTP method |
| 409 | `CONFLICT` | Duplicate, still referenced, or wrong state |
| 429 | `TOO_MANY_REQUESTS` | Failed-login lockout (`details.retry_after_seconds`) |
| 500 | `INTERNAL_SERVER_ERROR` | Unexpected error |
| 503 | `DEPENDENCY_UNAVAILABLE` | Database, Redis, worker or weather provider unavailable |

### Validation

- Body must be a JSON object (`get_json_object()`); required fields via `require_fields()`;
  enum values via `parse_enum()` (`app/utils/validation.py`).
- Collect **all** field problems and raise one `ValidationError(details=…)`.
- Unknown fields are ignored. Strings are trimmed. Empty strings count as missing.
- `PATCH` accepts any subset of the fields of the matching create body.

### Pagination, filtering and sorting

- `?page=` (1-based, default 1) and `?per_page=` (default 20, max 100); invalid values → `400`.
- The offset `(page - 1) * per_page` must fit PostgreSQL's signed 64-bit range.
  Values above `9223372036854775807` return `400 VALIDATION_ERROR` on `page` before pagination.
- Use `paginate(select(...).order_by(...))` from `app/utils/pagination.py`.
- Filters are plain query parameters (`?water_type=RIVER&difficulty=EASY`).
- Sorting: `?sort=<field>` ascending, `?sort=-<field>` descending; each endpoint lists allowed fields.

### Timestamps

- ISO 8601 with UTC offset: `2026-12-14T19:47:50.736337+00:00` (`to_iso()`, `app/utils/time.py`).
- Dates without time (date of birth): `YYYY-MM-DD`.
- Clients send timestamps in ISO 8601 with an offset; the server stores UTC.

### Authentication and identity

- Header `Authorization: Bearer <access_token>` (Flask-JWT-Extended, HS256).
- Token claims: `sub` = user id **as a string**, `role` = role at issue time (UI hint only),
  `type` = `access`, `jti`, `iat`, `exp`. Lifetime: `JWT_ACCESS_TOKEN_EXPIRES_SECONDS` (1 h).
- The server **always authorises with the role stored in the database**, so role
  changes (e.g. an approved author request) apply immediately.
- Tokens are created only by `create_access_token_for(user)` (`app/utils/auth.py`).
- Logout adds the token's `jti` to the Redis blocklist (Luka; see [REDIS.md](REDIS.md)).

### Roles and ownership

| Helper (`app/utils/auth.py`) | Meaning |
| --- | --- |
| `@login_required` | any authenticated user |
| `@roles_required(UserRole.AUTHOR, UserRole.ADMIN)` | one of the listed roles; **roles are not hierarchical**, list ADMIN explicitly when allowed |
| `ensure_owner_or_admin(resource.owner_id)` | owner or ADMIN (default rule for editing/deleting owned resources) |
| `ensure_owner(resource.owner_id)` | owner only (e.g. editing your own comment) |
| `get_current_user()` / `get_current_user_optional()` | the authenticated `User` (optional on public endpoints) |
| `get_or_404(Model, id)` | load or raise `NOT_FOUND` |

Check order: authentication (401) → role (403) → existence (404) → ownership (403) → validation (400) → conflicts (409).

Column legend for the tables below: **Auth** – 🔓 public, 🔐 token required.
**Role** – required role(s). **Own** – ownership rule.

## 2. Implemented endpoints (health)

| Method | Path | Auth | Response | Status |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | 🔓 | `HealthResponse` | 200 |
| GET | `/api/health/db` | 🔓 | `HealthResponse` (real `SELECT 1`) | 200, 503 |
| GET | `/api/health/redis` | 🔓 | `HealthResponse` (real `PING`) | 200, 503 |
| GET | `/api/health/worker` | 🔓 | `HealthResponse` (Celery test task) | 200, 503 |

```json
{ "status": "ok", "service": "database", "timestamp": "2026-12-14T19:47:50.866061+00:00",
  "details": { "database": "postgresql", "latency_ms": 2.4 } }
```

```json
{ "status": "error", "service": "redis", "timestamp": "…",
  "error": { "code": "DEPENDENCY_UNAVAILABLE", "message": "Redis is unreachable" } }
```

## 3. Endpoint contracts

Schemas (`User`, `FishingLocation`, …) are defined in `openapi.yaml` and mirrored in
`client/src/types/`. "Paginated X" means `{ data: X[], meta }`. Every 🔐 endpoint can also
return `401`; every path with an `{id}` can return `404`.

### Authentication — Luka

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| POST | `/api/auth/register` | 🔓 | – | – | `RegisterRequest` | `User` (role `ANGLER`) | 201, 400, 409 |
| POST | `/api/auth/login` | 🔓 | – | – | `LoginRequest` | `LoginResponse` | 200, 400, 401, 429 |
| POST | `/api/auth/logout` | 🔐 | any | – | – | – | 204 |

Failed logins are counted per email in Redis; the third failed attempt locks the email for
15 minutes and login returns `429` with `details.retry_after_seconds` (also for the correct
password, and also for emails that have no account). A wrong password and an unknown email
return the same `401 INVALID_CREDENTIALS`. Passwords need 8–128 characters with at least one
letter and one digit. Logout puts the token id on the Redis blocklist until the token expires;
a revoked token gets `401 TOKEN_REVOKED`.

### User profiles — Luka

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/users/me` | 🔐 | any | self | – | `User` | 200 |
| PATCH | `/api/users/me` | 🔐 | any | self | `UserUpdate` | `User` | 200, 400 |
| PUT | `/api/users/me/password` | 🔐 | any | self | `PasswordChange` | – | 204, 400 |

Email and role cannot be changed through `PATCH /api/users/me`.

### Author verification requests — Luka

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| POST | `/api/author-requests` | 🔐 | ANGLER | – | `AuthorRequestCreate` | `AuthorVerificationRequest` | 201, 400, 403, 409 (pending exists) |
| GET | `/api/author-requests/me` | 🔐 | any | self | – | `AuthorVerificationRequest[]` | 200 |
| GET | `/api/admin/author-requests` | 🔐 | ADMIN | – | `?status=&page=&per_page=` | Paginated `AuthorVerificationRequest` | 200, 403 |
| PATCH | `/api/admin/author-requests/{request_id}` | 🔐 | ADMIN | – | `AuthorRequestDecision` | `AuthorVerificationRequest` | 200, 400, 403, 409 (already decided) |

Approving sets the user's role to `AUTHOR`. Events: `author_request:created`, `author_request:decided`.

### User administration — Luka

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/admin/users` | 🔐 | ADMIN | – | `?role=&q=&page=&per_page=` | Paginated `User` | 200, 403 |
| GET | `/api/admin/users/{user_id}` | 🔐 | ADMIN | – | – | `User` | 200, 403 |
| PATCH | `/api/admin/users/{user_id}` | 🔐 | ADMIN | – | `AdminUserUpdate` (`role`) | `User` | 200, 400, 403, 409 (own role / last admin) |
| DELETE | `/api/admin/users/{user_id}` | 🔐 | ADMIN | – | – | – | 204, 403, 409 (owns locations) |

An admin cannot demote or delete their own account (`409`).

### Fish species — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/fish-species` | 🔓 | – | – | – | `FishSpecies[]` (sorted by name) | 200 |
| POST | `/api/fish-species` | 🔐 | ADMIN | – | `FishSpeciesInput` | `FishSpecies` | 201, 400, 403, 409 |

Public retrieval is implemented. Administrative creation remains planned.

### Fishing locations — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/locations` | 🔓 | – | – | `?q=&water_type=&difficulty=&fish_species_id=&author_id=&tag=&sort=&page=&per_page=` | Paginated `FishingLocation` | 200, 400 |
| GET | `/api/locations/popular` | 🔓 | – | – | `?limit=` (default 10, range 1–50) | `FishingLocation[]` | 200, 400 |
| GET | `/api/locations/{location_id}` | 🔓 | – | – | – | `FishingLocation` | 200 |
| POST | `/api/locations` | 🔐 | AUTHOR | – | `FishingLocationInput` | `FishingLocation` | 201, 400, 401, 403, 409, 500, 503 |
| PATCH | `/api/locations/{location_id}` | 🔐 | any | owner only | partial `FishingLocationInput` | `FishingLocation` | 200, 400, 401, 403, 404, 409, 500, 503 |
| DELETE | `/api/locations/{location_id}` | 🔐 | any | owner only | – | – | 204, 401, 403, 404, 409, 500, 503 |

Only the original owner can update or delete a location, including when the owner
is an ADMIN. PATCH preserves omitted fields. Use null to clear optional text and
`[]` to clear tags. Supplied species IDs replace the selection and must remain
nonempty. DELETE returns 204 with no response body.

Location writes can also return 409 (`CONFLICT`) for database integrity conflicts,
500 (`INTERNAL_SERVER_ERROR`) for unexpected failures, or 503
(`DEPENDENCY_UNAVAILABLE`) when the token revocation check is unavailable.

#### Creating a fishing location

Send a JSON object to `POST /api/locations`. The engine assigns ownership from the
authenticated AUTHOR and returns the created location in `data` (201).

| Required field | Accepted values |
| --- | --- |
| `name` | 1–120 characters after trimming |
| `latitude`, `longitude` | Numbers in −90…90 and −180…180 respectively, up to 6 decimal places |
| `water_type` | RIVER, LAKE, RESERVOIR, POND, CANAL, SEA |
| `fish_species_ids` | Nonempty array of existing integer IDs (1–2147483647). Duplicates collapse to one species |
| `recommended_season` | SPRING, SUMMER, AUTUMN, WINTER, ALL_YEAR |
| `recommended_time_of_day` | DAWN, MORNING, AFTERNOON, EVENING, NIGHT, ANY_TIME |
| `recommended_duration_hours` | Number from 0.1 to 720, up to 1 decimal place |
| `difficulty` | EASY, MEDIUM, HARD |
| `recommended_anglers` | Integer from 1 to 50 |

Send numbers as JSON numbers. Required values cannot be null or blank. The engine
trims text and enum strings. Text must be UTF-8 encodable and contain no NUL characters.

Optional text fields accept null. Missing or blank text becomes null on creation.
`description` and `equipment_and_bait` have no explicit character limit.
`fishing_technique` allows 200 characters.

Locations and comments accept an optional `image_url` of up to 500 Unicode characters
after trimming. Use an absolute HTTP or HTTPS URL with a valid host and an
optional port from 1 to 65535. Credentials, embedded whitespace, control
characters, backslashes and malformed percent escapes are rejected. Valid
escapes, query strings and fragments are preserved. Invalid input returns
`400 VALIDATION_ERROR` with `error.details.image_url`.
Null or blank clears the image. Omitting it on PATCH preserves the stored
reference, including legacy values. The server checks syntax only. It does
not fetch or verify the image, and these endpoints do not accept binary uploads.

The server checks decoded hostname labels before Python's standard-library IDNA
conversion. Labels cannot begin with a Unicode mark or contain U+200C or U+200D.
This conservative policy can reject some modern Punycode labels accepted by browsers.
These hostname rules do not apply to paths, queries or fragments.

Optional `tags` defaults to `[]` and cannot be null. Submit at most 10 strings of
up to 40 characters each, counted before normalization. The engine collapses
whitespace, trims and lowercases tags, drops blanks and duplicates in first-seen
order, and also enforces the length limit after normalization.

The public list, detail and popular location `GET` endpoints are implemented.

Sort fields currently supported by the list endpoint: `-created_at` (default, newest first),
`created_at` (oldest first), `name` (ascending), and `-name` (descending).
Rating-based sorting and filtering on the general list remain planned.

`GET /api/locations/popular` returns the same ranking for anonymous and authenticated
callers. Supply at most one `limit` of 1–50 in ASCII decimal digits (default 10).
Blank, repeated, malformed or out-of-range values return 400 `VALIDATION_ERROR`
with `details.limit`. Other query parameters are ignored. The 200 response contains
full `FishingLocation` objects in `data`, without pagination metadata, scores or
favorite counts. An empty database returns `{"data":[]}`.

The assignment requires caching popular locations and leaves the formula open.
The [Redis ranking cache](REDIS.md#popular-locations) is disabled by default.
After location, rating or favorite writes commit, the service attempts to
invalidate the ranking and revoke build ownership before responding, even if
reads are disabled. When enabled, all limits share one top-50
ranking. PostgreSQL supplies current details and rating summaries for the selected
locations. Ranking order and membership can lag behind writes until expiry or
invalidation. Redis failures fall back to PostgreSQL without changing the contract.

PostgreSQL ranks all locations before applying the limit. Our chosen score is
`favorite_count + SUM(rating_score - 3)`, using
integer contributions and zero for missing interactions. A favorite adds one point.
Ratings from 1 through 5 contribute −2, −1, 0, +1 and +2 respectively. Comments
and catches have no effect. Negative scores are valid, and locations without
interactions remain eligible with zero points. Sort by score, favorite count,
rating count, creation time and location ID, all descending.

Full location responses include `rating_count` and `average_rating`. The engine
computes both from stored ratings, rounding the numeric mean to two decimal places.
An unrated location has `rating_count: 0` and `average_rating: null` and remains
visible in the list.

### Ratings — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/locations/{location_id}/ratings` | 🔓 | – | – | `?page=&per_page=` | Paginated `Rating` | 200, 400, 404, 500 |
| GET | `/api/locations/{location_id}/ratings/me` | 🔐 | any | self | – | `Rating` or null | 200, 401, 404, 500, 503 |
| PUT | `/api/locations/{location_id}/ratings/me` | 🔐 | any | not the location's author | `RatingInput` | `Rating` | 200, 400, 401, 403, 404, 409, 500, 503 |
| DELETE | `/api/locations/{location_id}/ratings/me` | 🔐 | any | self | – | – | 204, 401, 404, 409, 500, 503 |

All four rating operations are implemented. A missing location returns 404.
Public GET orders by `created_at` descending, then `id` descending. An unrated location
returns an empty `data` array with zero total and pages. Invalid pagination returns 400.

GET `/ratings/me` uses the Bearer token to identify the caller. It returns 200
with the caller's rating in `data` or `{"data": null}` if they have no rating.
Missing or invalid authentication returns 401, an unavailable authentication
dependency returns 503 and unexpected errors return 500.

PUT accepts a JSON object such as `{"score": 4}`. Only a JSON integer from 1 through
5 is valid. Missing scores, strings, booleans, null and floating-point values
(including `4.0`) return 400. Only `score` is writable. The route supplies the
location and the authenticated session supplies the user. Even an ADMIN receives
403 when rating their own location. Both insert and update return 200 with a
single `Rating` in `data`. Updates preserve the ID and creation time, and repeating
the same score preserves the modification time too.

DELETE removes only the caller's rating, including for administrators. It returns
204 without a body or 404 if the caller has no rating. Both writes require a valid
Bearer token (401). Integrity conflicts, unexpected errors and unavailable
authentication dependencies follow the location write errors above.

### Comments — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/locations/{location_id}/comments` | 🔓 | – | – | `?page=&per_page=` (newest first) | Paginated `Comment` | 200, 400, 404, 500 |
| POST | `/api/locations/{location_id}/comments` | 🔐 | any | – | `CommentInput` | `Comment` | 201, 400, 401, 404, 409, 500, 503 |
| PATCH | `/api/comments/{comment_id}` | 🔐 | any | comment author | `CommentPatch` | `Comment` | 200, 400, 401, 403, 404, 409, 500, 503 |
| DELETE | `/api/comments/{comment_id}` | 🔐 | any | comment author | – | – | 204, 401, 403, 404, 409, 500, 503 |

All four endpoints are implemented. Public GET returns only this location's comments
ordered by `created_at DESC, id DESC`. Page numbers start at 1 and page size defaults
to 20 (range 1 to 100). Invalid pagination returns 400. An empty location returns
`data: []` with zero total and pages. Missing locations or comments return 404.

Writes require a valid Bearer token (401). Any role may post repeatedly, including
on a location they own. Only the comment author may edit or delete it (403 for
all other users, including administrators and location owners). DELETE has no body.

POST requires a JSON object with `title` and `content`. PATCH accepts any subset
and preserves omitted fields. Both trim surrounding whitespace, preserve internal
formatting and require nonblank strings for submitted titles and content. Titles
have no application length limit. Content allows up to 2000 characters after trimming.
Optional `image_url` follows the location image rules above. Submit an absolute
HTTP or HTTPS URL (up to 500 characters after trimming), null or blank to clear,
or omit the field on PATCH to keep the existing reference.
Invalid Unicode, embedded NULs and invalid field types return 400 with field errors.
Other keys, including IDs, user details and timestamps, are ignored.

Each `Comment` contains `id`, `location_id`, `user_id`, public `user` (`PublicUser`),
`title`, `content`, nullable `image_url`, `created_at` and `updated_at`. POST and PATCH
return the comment in `data`. Conflicts (409), unexpected errors (500) and unavailable
authentication dependencies (503) follow the shared error contract.
After a successful POST commit the server attempts to queue an email to the
location author, including for the author's own comments. A 201 confirms comment
creation only. Publication or delivery failure does not undo it. The message uses
the original title, content and display names, even after edits or deletion.
PATCH and DELETE never send mail. See [background tasks](BACKGROUND_TASKS.md#comment-email).

### Favorites — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/users/me/favorites` | 🔐 | any | self | `?page=&per_page=` | Paginated `Favorite` | 200 |
| GET | `/api/users/me/favorites/status` | 🔐 | any | self | `?location_ids=12,42,87` | ID to boolean map | 200 |
| PUT | `/api/locations/{location_id}/favorite` | 🔐 | any | self | – | – | 204 |
| DELETE | `/api/locations/{location_id}/favorite` | 🔐 | any | self | – | – | 204 |

All four favorites endpoints are implemented. ANGLER, AUTHOR and ADMIN may manage
only their own favorites, including locations they own. The bearer token identifies
the user. Ownership fields in the query or body have no effect.

- The collection GET returns `data` entries with a full `location` (public author, species,
  `average_rating` and `rating_count`) and the favorite's UTC `created_at`.
  Sort order is favorite creation time descending, then location ID descending.
  Defaults are `page=1&per_page=20`, with a maximum of 100 per page. Empty and
  out-of-range pages return 200 with `data: []` and the usual pagination metadata.
  Invalid pagination returns 400. An ID missing from one page may be on another.
- The status GET accepts exactly one `location_ids` parameter with 1–100 comma-separated
  ASCII decimal IDs in the range 1–2147483647. The limit applies before deduplication.
  Missing, repeated, empty or malformed input (including spaces and empty elements)
  returns 400 with `VALIDATION_ERROR`. Leading zeros are normalized. Each distinct ID
  appears once as a string key. Unknown and unsaved locations both return false.
  For example, `?location_ids=12,42,87` can return
  `{"data":{"12":true,"42":false,"87":true}}`. The UI uses this lookup for
  visible cards and details. The personal collection is available at `/favorites`.
- PUT and DELETE need no body and return 204 with an empty body after commit.
  PUT uses the composite key and `ON CONFLICT DO NOTHING` to preserve the original
  timestamp across duplicate requests. DELETE succeeds even if the existing
  location is already absent from the caller's favorites.
- Both mutations return 404 if the location is missing at lookup. A concurrent
  location deletion that causes a PUT foreign-key violation returns 409.
  Missing, invalid, expired or revoked tokens return 401. An unavailable token
  blocklist returns 503.
- Deleting a user or location cascades to its favorites. Removing a favorite
  only deletes that pair. Committed membership changes invalidate Popular
  Locations through the [ranking invalidation helpers](REDIS.md#ranking-invalidation).
  Future user deletion paths must also account for cascaded favorites.

### Public author profiles — Milos

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/authors/top` | 🔓 | – | – | `?limit=` (default 10, range 1–50) | `AuthorProfile[]` | 200, 400 |
| GET | `/api/authors/{user_id}` | 🔓 | – | – | – | `AuthorProfile` | 200, 404 |
| GET | `/api/authors/{user_id}/locations` | 🔓 | – | – | `?page=&per_page=` | Paginated `FishingLocation` | 200, 400, 404 |

All three endpoints are implemented and public. The profile and published
locations endpoints return 404 for
missing users, roles other than AUTHOR or ADMIN, and IDs outside the positive
32-bit integer range. An eligible account needs no publications to have a profile.

`GET /api/authors/top` returns the same ordered `AuthorProfile` array in `data`
for all callers. Positions follow array order. There is no pagination metadata.
An empty leaderboard returns 200 with `{"data":[]}`. Supply at most one `limit`
using ASCII decimal digits (1–50, default 10, leading zeros accepted). Blank,
repeated, malformed or out-of-range values return 400 `VALIDATION_ERROR` with
`details.limit`. Other query parameters are ignored.

The assignment calls for the five highest-rated authors in administrative reports.
For the public ranking, the project includes AUTHOR and ADMIN accounts with at
least one current publication. Rank by the unrounded all-time mean of individual
ratings across those publications, highest first, with unrated publishers last.
Break ties by more ratings, then more distinct publications, then lower user ID.
Only the displayed mean is rounded to two decimals. Favorites, comments and
catches do not affect rank. Each entry includes the same `largest_catch` as the
profile below.

The [Top Authors cache](REDIS.md#top-authors) is disabled by default. Committed
location and rating writes trigger synchronous best-effort invalidation before
the response, regardless of read flags. A Redis failure preserves the successful
write response. All limits share one top-50 ranking when
enabled. Order, membership, counts and average ratings can lag behind the
individual profile until invalidation or expiry. PostgreSQL verifies selected
publishers and supplies current public identities and largest catches on each
hit. Redis failures fall back to PostgreSQL. Internal reports use PostgreSQL
directly.

The profile returns a flat `data` object. All ten fields are present. The public
identity fields are `id`, `first_name`, `last_name`, `role` and nullable
`profile_image_url`. The UTC registration timestamp is `created_at`.
`location_count` counts all existing locations owned by the account.

The following implementation decisions define the statistics.

- `rating_count` counts individual ratings across those locations.
  `average_rating` is the arithmetic mean of those scores, rounded once to two
  decimal places. Unrated locations contribute no scores. With no ratings the
  count is zero and the average is null.
- `largest_catch` is the public `RecordCatch` for the heaviest catch by **any**
  angler at those locations. Equal weights favor the earliest `caught_at`, then
  the smallest catch ID. The actual angler is included. Notes, images and
  detached catches are excluded. With no qualifying catch the field is null.

The locations endpoint returns complete `FishingLocation` objects with per-location
rating summaries, ordered by `created_at` descending then ID descending. Only
`page` (default 1) and `per_page` (default 20, maximum 100) affect the result.
Query parameters cannot change the author, filters or ordering. Invalid pagination
returns 400 with `VALIDATION_ERROR`. Empty and out-of-range pages return 200 with
`data: []` and the standard `page`, `per_page`, `total` and `pages` metadata.

### Location following — Dusan

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/users/me/follows` | 🔐 | any | self | `?page=&per_page=` | Paginated `LocationFollow` | 200 |
| PUT | `/api/locations/{location_id}/follow` | 🔐 | any | self | – | – | 204 |
| DELETE | `/api/locations/{location_id}/follow` | 🔐 | any | self | – | – | 204 |

### Catch records — Dusan

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/catches` | 🔐 | any | own diary | `?location_id=&fish_species_id=&from=&to=&sort=&page=&per_page=` | Paginated `CatchRecord` | 200, 400 |
| POST | `/api/catches` | 🔐 | any | – | `CatchRecordInput` | `CatchRecord` | 201, 400 |
| GET | `/api/catches/{catch_id}` | 🔐 | any | owner or ADMIN | – | `CatchRecord` | 200, 403 |
| PATCH | `/api/catches/{catch_id}` | 🔐 | any | owner or ADMIN | partial `CatchRecordInput` | `CatchRecord` | 200, 400, 403 |
| DELETE | `/api/catches/{catch_id}` | 🔐 | any | owner or ADMIN | – | – | 204, 403 |

Catch CRUD and record catch REST endpoints are implemented.
The `catch:recorded` and `location:catch_recorded` WebSocket notifications are
planned and will be implemented in the location-following feature.

### Record catches — Dusan

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/catches/records` | 🔓 | – | – | `?fish_species_id=&location_id=&limit=` | `RecordCatch[]` (heaviest per species, heaviest first) | 200, 400 |

### Location catches — Dusan

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/locations/{location_id}/catches` | 🔓 | – | – | `?page=&per_page=` | Paginated public catches | 200, 400, 404 |

Returns public catches at the selected fishing location, newest first.
Private notes and email addresses are excluded from the response.

The location catches endpoint is implemented.

### Weather and fishing suitability — Dimitrije

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/locations/{location_id}/weather` | 🔐 | any | – | – | `WeatherForecast` | 200, 503 |
| GET | `/api/locations/{location_id}/suitability` | 🔐 | any | – | – | `FishingSuitability` | 200, 503 |

When the provider fails (timeout or open circuit breaker), the last known forecast is
returned with `is_stale: true`. `503 DEPENDENCY_UNAVAILABLE` only if no data exists at all.

### Administrative statistics and PDF reports — Dusan

| Method | Path | Auth | Role | Own | Request | Response | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/admin/statistics` | 🔐 | ADMIN | – | – | `AdminStatistics` | 200, 403 |
| POST | `/api/admin/reports` | 🔐 | ADMIN | – | `ReportRequest` | `Report` (status `PENDING`) | 202, 400, 403 |
| GET | `/api/admin/reports/{report_id}` | 🔐 | ADMIN | – | – | `Report` | 200, 403 |
| GET | `/api/admin/reports/{report_id}/download` | 🔐 | ADMIN | – | – | `application/pdf` | 200, 403, 409 (not completed) |

## 4. Payload reference

Full schemas: [`openapi.yaml`](openapi.yaml) → `components/schemas`. Summary:

| Schema | Fields |
| --- | --- |
| `PublicUser` | `id`, `first_name`, `last_name`, `role`, `profile_image_url` |
| `User` | `PublicUser` + `email`, `date_of_birth`, `gender`, `country`, `street`, `street_number`, `created_at`, `updated_at` |
| `RegisterRequest` | `first_name`, `last_name`, `email`, `password`, `date_of_birth`, `gender`, `country`, `street`, `street_number` |
| `LoginRequest` / `LoginResponse` | `email`, `password` / `access_token`, `token_type` (`Bearer`), `expires_in`, `user` |
| `AuthorVerificationRequest` | `id`, `user`, `status`, `motivation`, `admin_comment`, `reviewed_by_id`, `reviewed_at`, `created_at`, `updated_at` |
| `FishSpecies` | `id`, `name`, `scientific_name` |
| `FishingLocation` | `id`, `author`, `name`, `description`, `latitude`, `longitude`, `water_type`, `fish_species`, `recommended_season`, `recommended_time_of_day`, `recommended_duration_hours`, `difficulty`, `recommended_anglers`, `equipment_and_bait`, `fishing_technique`, `image_url`, `tags`, `average_rating`, `rating_count`, `created_at`, `updated_at` |
| `FishingLocationInput` | as `FishingLocation` without `id`/`author`/timestamps/ratings; species as `fish_species_ids` |
| `RatingInput` | `score` (integer 1–5) |
| `Rating` | `id`, `location_id`, `user_id`, `user` (PublicUser), `score`, `created_at`, `updated_at` |
| `Comment` / `Favorite` | see openapi |
| `CatchRecord` | `id`, `user_id`, `location` (`LocationSummary` or null), `fish_species`, `weight_kg`, `length_cm`, `caught_at`, `notes`, `image_url`, `created_at`, `updated_at` |
| `WeatherForecast` | `location_id`, `source`, `fetched_at`, `is_stale`, `current`, `hourly` |
| `FishingSuitability` | `location_id`, `score` (0–100), `level`, `factors`, `calculated_at`, `forecast_fetched_at`, `is_stale` |

`FishingLocation` serialisation is implemented in `app/schemas/location.py`, users in
`app/schemas/user.py`; reuse them so every endpoint returns the same shape.

## 5. Environment configuration

All configuration comes from environment variables. Compose reads the root `.env`
(copied from `.env.example`) and passes each container only what it needs.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `APP_ENV` | engine, worker | `development`, `testing` or `production` (production disables dev tools) |
| `SECRET_KEY`, `JWT_SECRET_KEY` | engine, worker | Flask and JWT signing keys |
| `JWT_ACCESS_TOKEN_EXPIRES_SECONDS` | engine | Access token lifetime |
| `CORS_ORIGINS` | engine | Allowed browser origins (REST and Socket.IO), comma-separated |
| `LOG_LEVEL` | engine, worker | `DEBUG`, `INFO`, `WARNING`, … |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | database, engine, worker | PostgreSQL credentials |
| `REDIS_PASSWORD` | redis, engine, worker | Redis password |
| `CELERY_HEALTH_TIMEOUT_SECONDS` | engine | Wait time for the worker health check |
| `VITE_API_URL`, `VITE_SOCKET_URL` | client | Engine URL as seen **from the browser** |
| `CLIENT_PORT`, `ENGINE_PORT` | compose | Host ports (default 5173 / 5000) |

Compose derives `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`,
`TEST_DATABASE_URL` and `TEST_REDIS_URL` from these (see `docker-compose.yml`).
When adding a variable: add it to `.env.example` with a safe local default, read it in
`engine/app/config.py` (or `client/src/services/env.ts`), pass it in `docker-compose.yml`,
document it here, and tell the team (see [DEPENDENCIES.md](DEPENDENCIES.md)).
