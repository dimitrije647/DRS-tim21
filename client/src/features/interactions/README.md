# features/interactions — Location interactions

**Owner:** Milos

Ratings are implemented on location cards and details. Comments and favorites remain planned.

Cards use the aggregate fields from the location response. The details panel loads five public
ratings per page. It uses the existing location access hook until shared frontend auth is ready.
The server enforces ownership and identity for PUT and DELETE on `/locations/{id}/ratings/me`.

Authenticated non-owners load their saved score independently of public pagination.
GET `/api/locations/{location_id}/ratings/me` requires a Bearer token and returns 200
with the caller's rating or `data: null`. Errors include 401 for invalid or missing
authentication, 404 for a missing location, 500 for server errors and 503 for an
unavailable authentication dependency. Retrying this read preserves unsaved selections.
Writes are never automatically retried. After a change the panel
reloads the current page and the location summary independently.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
