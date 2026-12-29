# Location and interaction verification

**Miloš completed independent development at commit `2fc5b41`.** Steps 28C.2
and 28C.2.1 found **zero confirmed application defects** in the workflows
tested. Development pauses here until the remaining team features are ready.
The complete application still requires team integration and end-to-end verification.

## Verified baseline

| Item | Result |
| --- | --- |
| Branch and revision | `main`, `2fc5b41 Harden frontend validation, response handling and usability` |
| Implementation history | 17 implementation commits, clean working tree before this documentation update |
| Docker Compose | Client, Engine, PostgreSQL, Redis and Celery worker healthy |
| Alembic and PostgreSQL | Source and applied migration heads both `45590543c0ac` |
| Development ranking caches | `POPULAR_LOCATIONS_CACHE_ENABLED=false` and `TOP_AUTHORS_CACHE_ENABLED=false`, both TTLs 600 seconds |
| Worker mail transport | `MAIL_BACKEND=console` |

## Step 28C.2 — Real-backend workflows

Headless Edge ran the React application against Flask, PostgreSQL, Redis and
Celery in the disposable Compose project `verify28c2`. The browser and direct
HTTP checks used real responses and real JWTs for two authors, two anglers
and one administrator. The stack had separate database and Redis volumes,
a temporary signing key and loopback-only ports.

| Workflow | Verified result |
| --- | --- |
| Public browsing | Homepage links, empty states, fish species retrieval, search, water type, difficulty, species, author and tag filters, name sorting, pagination across 13 locations and detail views passed. |
| Location management | An author created a location through React (201), retrieved it (200), edited it (200) and later deleted it (204). Independent retrieval confirmed the edit. |
| Permissions | Anonymous creation returned 401. Angler creation returned 403. Another author and an administrator both received 403 for editing or deleting the publisher's location. |
| Ratings | An angler replaced 4 stars with 5 on the same rating ID. Removal restored a null average and zero ratings. Restoring 5 stars produced one rating. The owner could not self-rate (403). |
| Comments | Creation, public attribution, editing and deletion passed. Another angler could not edit the comment and an administrator could not delete it (403). |
| Favorites | Add, remove, restore, My Favorites and batch membership agreed. After an independent API removal, refreshing rankings updated the saved state with unchanged location IDs. |
| Rankings | Popular Locations matched the order calculated from fixture scores of 3, 1 and 0, including tie-breaks. Top Authors placed the publisher averaging 5 above the publisher averaging 4. Both React lists accepted the responses. |
| Public authors | Profiles, publication lists, location counts, rating summaries and largest catches matched the committed data. A publisher with no remaining locations retained a public profile and left Top Authors. |

### Comment delivery

The isolated worker received two `comments.notify_author` tasks following
the two successful comment creations. Worker logs showed console preparation
and successful completion in approximately 0.121 and 0.005 seconds. The
console transport disabled delivery. No external email was sent, and external
SMTP delivery remains unverified.

### Catch diary and location deletion

Location details request the three most recent catches and independently
request `GET /api/catches/records?location_id={id}&limit=1` for the record.
The backend selects the heaviest catch per species at that location and
orders those records by weight. The preview does not calculate the record.

Two anglers recorded 3 kg and 8 kg catches through the diary. The location
preview, full public catch list, public records and publisher profile showed
the expected results. Editing the 8 kg catch to 2 kg restored the 3 kg record.
The profile identified the actual angler separately from the publisher.

Immediately before owner deletion, PostgreSQL showed one rating, one comment,
one favorite and two catches attached to the location. After deletion, the
location returned 404 and disappeared from public lists and rankings. The
three interaction rows were gone. Both catches remained in their owners'
diaries with null location IDs. The publisher's location and rating counts
fell to zero, and the average and largest catch became null.

### Account replacement and access tokens

Switching from author to angler removed management controls. Switching
between anglers isolated favorite membership and comment controls. Returning
to anonymous browsing hid private actions. Expired and revoked tokens returned
401 on private requests, and logout returned 204.

The browser held a real 200 membership response during an account switch.
Releasing it left the replacement account's membership intact. This covers
one controlled timing scenario. Other concurrent request sequences and the
future shared login UI still need integration testing.

### Cleanup

The remaining catches and locations were deleted through their owner APIs.
PostgreSQL confirmed zero locations, ratings, comments, favorites and catches
in the disposable database. Removing the project and its volumes discarded
the synthetic accounts, species and isolated Redis data. All five development
services remained healthy. Development records and the actual `.env` were
unchanged. No verification harness remained in the repository.

## Regression and build results

| Check | Result |
| --- | --- |
| Step 28C.2.1 complete backend regression | **803 passed, 0 failed, 0 skipped in 185.27 seconds (0:03:05)** |
| Step 28C.2 frontend ESLint | Passed in 6.958 seconds |
| TypeScript typecheck | Passed in 5.377 seconds |
| Production build | Passed in 6.228 seconds, 179 modules transformed |
| Git whitespace check | Passed |

The backend suite ran once with `REQUIRE_INTEGRATION_TESTS=1` after verifying
the live PostgreSQL connection to `drstim21_test`, Redis DB 15 and private
ranking namespaces. The separate development database was `drstim21`.

## Ranking caches and demonstration configuration

Both rankings implement Redis cache-aside reads, PostgreSQL fallback and
post-commit invalidation. Earlier controlled verification covered live cache
activation and invalidation. Step 28C.2 kept both read flags disabled and
verified database ranking results and frontend behavior. Invalidation remains
active with reads disabled.

For the final demonstration, follow the [controlled activation procedure](REDIS.md#controlled-development-activation)
with all Engine and worker instances on the integrated revision. Enable both
ranking flags, verify hits and post-commit invalidation, and confirm fallback.
Agree on console or approved STARTTLS delivery before demonstrating mail.

## Resume at Step 28C.3 — Team Integration

Keep the existing [team assignments](TEAM.md). Resume against the combined
checkout when the relevant interfaces are available.

| Dependency | Integration and verification |
| --- | --- |
| Shared authentication and administration — Luka | Connect `useLocationAccess` to the shared provider and `GET /api/users/me`. Preserve `tokenStore`, synchronous mutation authorization and favorite session isolation. Verify login, logout, role changes after author approval and delayed 401 responses across accounts. Apply the [invalidation matrix](REDIS.md#ranking-invalidation) to administrative writes. |
| Weather and suitability — Dimitrije | Mount the weather component on location details. Confirm coordinate-edit cache behavior, timeout, circuit breaker, stale fallback and independent error handling. |
| Following and notifications — Dusan | Agree on author follows, location follows and favorite-based subscriptions before adding controls. Coordinate authenticated Socket.IO reconnects, room subscriptions and catch notifications with the shared session lifecycle. |
| Administration and PDF reports — Luka and Dusan | Verify administrator access, background generation and download. Reuse uncached `ranked_authors(5)` and confirm the common-species metric and total catch counts. |
| Combined demonstration — team | Verify the integrated application across machines, including role transitions, private diary isolation, notifications, weather, reports and demonstration configuration. |

The official specification was unavailable in this checkout. Confirm map
scope, administrative fish-species creation, upload requirements and deployment
expectations against it. Public species retrieval is implemented. Location
and comment forms accept [image URL references](../client/src/features/locations/README.md).
Binary uploads and physical-device keyboard behavior were outside this verification.
