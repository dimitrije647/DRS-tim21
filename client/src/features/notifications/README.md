# features/notifications — Real-time notifications

**Owner:** Dusan

Scope: Socket.IO notification handling and display (events in docs/WEBSOCKET.md). Luka emits the author-verification events; this folder displays all notifications.

Put everything for this feature here: components, pages, hooks, API calls
(`api.ts` using `services/apiClient`) and feature-only types.

Routes: create `routes.tsx` in this folder exporting `routes: RouteObject[]`. Keep page components in their own files (`routes.tsx` may export only `routes`; ESLint enforces it).
It is picked up automatically by `src/App.tsx`; no shared file needs editing.

```tsx
import type { RouteObject } from 'react-router'
export const routes: RouteObject[] = [{ path: '/example', element: <ExamplePage /> }]
```

Shared types live in `src/types/`; see docs/DEPENDENCIES.md before changing them.
