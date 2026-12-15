# features/locations — Fishing locations

**Owner:** Milos

Scope: location list, map, details, create/edit/delete, popular locations, public author profiles.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
