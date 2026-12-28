# features/locations — Fishing locations

**Owner:** Milos

Scope: location list, map, details, create/edit/delete, popular locations, public author profiles.

Location, rating, comment and favorite writes share `mutationConfig()` in `locationSession.ts`.
It uses the same temporary session checks as `useLocationAccess` and captures the
Bearer token synchronously before Axios runs its interceptor. A later account
switch, token refresh or logout cannot change the identity of a submitted write.
The engine verifies the token and permissions. Location editors and deletion
dialogs ignore late results when the exact submitting token is no longer active.

Signed-in visitors can open My Favorites at `/favorites` from the listing and
details navigation. The interactions feature owns the route, favorite controls
and batch membership lookup. The public grid and personal collection share
`components/LocationCard.tsx`. The heart and details link are separate controls.
Anonymous visitors see a sign-in prompt. No login route is assumed.

Location cards (including My Favorites) and location details use `AuthorLink`
for AUTHOR and ADMIN bylines. The [public profile](../authors/README.md) at
`/authors/:userId` links back to browsing and reuses the same cards for
published locations. ANGLER names and the current profile's own bylines stay
plain text. The public [Rankings](../rankings/README.md) link opens
`/rankings` with Popular Locations and Top Authors. Popular Locations reuses
LocationCard and the same batched favorite controls in server ranking order.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
