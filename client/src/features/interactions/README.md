# features/interactions — Location interactions

**Owner:** Milos

Ratings are implemented on location cards and details. Location details also support
comments. Signed-in users can manage favorites on both views, at `/favorites`
and in the published locations on [public author profiles](../authors/README.md).
Profiles use the same batch lookup, feedback and per-user mutation locks.
Public profile and location requests are independent of membership failures.

## Favorites

`useFavoriteStatuses` performs one cancellable GET to `/users/me/favorites/status`
per visible batch (one ID for details). Send 1–100 positive 32-bit decimal IDs
in a single comma-separated `location_ids` parameter. The server applies the limit
before deduplication and returns false for nonexistent IDs. Failed reads leave
membership unknown and offer a retry without blocking public content.

`useFavorites` shares pending IDs and versioned, confirmed changes across mounted
views and navigation. A newer write takes precedence over an older read. The
session generation changes when the token changes, resetting results and feedback.
In-flight locks belong to a user and location. If that user returns before a
write settles, the lock still applies. A successful or uncertain old write
triggers fresh reads for that user without applying the old response.
Requests capture the token synchronously via `mutationConfig()`. Only a 401
for the current token clears it. The server verifies identity and allows all
three roles to manage their own collection, including their own locations.

`FavoritesPage` reads 12 nested favorites at a time in server order. The date
on a card is the outer favorite timestamp. Successful changes refresh the
collection and correct the page when necessary. A failed refresh is reported
separately. Network errors, timeouts and server failures trigger a read to
reconcile membership. If the server may still be processing a write, users
can check favorites again. Warnings are kept per location until dismissed,
superseded by a successful write there, or cleared by a session change.
Writes are never automatically replayed.

## Ratings

Cards use the aggregate fields from the location response. The details panel loads five public
ratings per page. It uses the existing location access hook until shared frontend auth is ready.
The server enforces ownership and identity for PUT and DELETE on `/locations/{id}/ratings/me`.

Authenticated non-owners load their saved score independently of public pagination.
GET `/api/locations/{location_id}/ratings/me` requires a Bearer token and returns 200
with the caller's rating or `data: null`. Errors include 401 for invalid or missing
authentication, 404 for a missing location, 500 for server errors and 503 for an
unavailable authentication dependency. Retrying this read preserves unsaved selections.
Rating and comment writes use the same synchronous token capture as location
writes. A rating rejection affects only the submitting session's panel and
does not clear credentials. Successful rating changes refresh the public list
and summary even after a session change. Writes are never automatically retried.

## Comments

`CommentSection` loads public comments with `GET /locations/{id}/comments` through
the shared Axios client. It requests five at a time in server order (newest first),
uses the returned total and page count, and corrects pages that disappear after a
deletion. Navigation aborts superseded reads. Retry repeats only the public read.

The temporary `useLocationAccess` hook provides session and ownership hints.
Any signed-in role may post multiple times, including on its own location.
Only a matching `user_id` reveals Edit and Delete, even for administrators. The
server enforces permissions. Each write captures its submitting token before Axios
runs its asynchronous interceptor. A 401 clears that token from the shared store
only if it is still active, even if the request completes after navigation. A
replacement token for the same or another user stays valid. Public browsing
continues across locations, and signing in again restores comment controls.
Session changes intentionally discard the previous dialog, draft and feedback
to protect the previous user's data. Other failures preserve the draft. Editing
a field clears only its own error. General feedback stays until resubmission or
dismissal.

The dialog posts to `/locations/{id}/comments`, sends only changed fields to
`PATCH /comments/{id}`, and confirms permanent removal before `DELETE /comments/{id}`.
Title and content must contain text after trimming. There is no title length cap.
Content allows 2,000 Unicode code points. The [shared location image rules](../locations/README.md)
apply to new and replaced image references. Blank clears the reference with
`null`. Unchanged legacy references stay out of PATCH. Rendering still uses
the HTTP(S) check and a text fallback when an image cannot load.

Writes are never retried automatically. A successful write invalidates public data
for that location even after logout or account replacement. A current-session POST
returns to page one. PATCH and DELETE refresh the current page. A failed refresh
has its own retry and does not reverse a confirmed success. On uncertain network
outcomes, check the list before resubmitting. The backend alone handles post-commit
email notifications. A successful POST confirms creation only.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
