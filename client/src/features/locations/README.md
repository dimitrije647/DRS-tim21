# features/locations — Fishing locations

**Owner:** Milos

Scope: location list, map, details, create/edit/delete, popular locations, public author profiles.

Location, rating, comment and favorite writes share `mutationConfig()` in `locationSession.ts`.
It uses the same temporary session checks as `useLocationAccess` and captures the
Bearer token synchronously before Axios runs its interceptor. A later account
switch, token refresh or logout cannot change the identity of a submitted write.
The engine verifies the token and permissions. Location editors and deletion
dialogs ignore late results when the exact submitting token is no longer active.

Location and comment forms share `src/utils/imageUrl.ts`. New image references
must be absolute HTTP(S) URLs of at most 500 Unicode code points after trimming
Python whitespace. The forms check the raw authority, explicit ports (1–65535),
DNS labels, canonical IP literals and percent escapes before accepting a URL.
They reject credentials, backslashes, embedded whitespace and controls. The
one-row text areas preserve pasted line breaks for validation.

The forms compare the original draft before trimming. Unchanged legacy values
stay out of PATCH. Clearing sends null, and replacements retain the trimmed
text. Browser and Python IDNA processing can disagree on internationalized
hosts, including some Punycode labels. Backend field errors remain authoritative.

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
