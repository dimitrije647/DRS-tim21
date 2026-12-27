# features/locations — Fishing locations

**Owner:** Milos

Scope: location list, map, details, create/edit/delete, popular locations, public author profiles.

Location, rating and comment writes share `mutationConfig()` in `locationSession.ts`.
It uses the same temporary session checks as `useLocationAccess` and captures the
Bearer token synchronously before Axios runs its interceptor. A later account
switch, token refresh or logout cannot change the identity of a submitted write.
The engine verifies the token and permissions. Location editors and deletion
dialogs ignore late results when the exact submitting token is no longer active.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
