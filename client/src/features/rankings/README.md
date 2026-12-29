# Rankings

The public `/rankings` route is discovered through `routes.tsx`. The Locations
navigation links here for everyone. Native links target `#popular-locations`
and `#top-authors`.

Both sections start independently through the shared Axios client. They request
`GET /api/locations/popular?limit=10` and `GET /api/authors/top?limit=10`.
The fixed limit is ten per section. Array order determines every position.
The browser cannot derive popularity from public fields or distinguish author
averages that round to the same value. Never sort or filter these results locally.

Rankings share the author page's response checks. Zero ratings require a null
average. A positive safe integer count requires a finite average from 1 to 5.
Top Authors also requires at least one publication.

The API module checks the envelope, unique IDs, public identities, ratings and
nested fields before accepting a list. Invalid responses fail the whole affected
section. A valid empty array has its own empty state. Retry affects one section.
Refresh rankings requests both again. The last successful list stays visible
during refresh and is marked as previous data if the refresh fails. Superseded
requests and requests from unmounted sections are canceled.

Popular Locations reuses LocationCard and its details and author links. One
useFavoriteStatuses call batches visible IDs for signed-in visitors. Anonymous
visitors see the existing sign-in prompt. Membership errors leave both public
lists available. FavoriteButton and FavoriteFeedback use the shared session-aware
store. A change to its successId refreshes only Popular Locations, even if the
previous refresh is still pending. Token changes preserve successId. A write
finishing after an account switch may change public ordering without publishing
a success event for the new session. Use Refresh rankings to reconcile that case,
uncertain writes or changes made elsewhere. Failed writes are never replayed.

Top Authors reuses AuthorAvatar, AuthorLink and RatingSummary. Largest catches
remain on the full profile. Each section keeps only mounted request state.
There is no polling, persistent ranking cache or dependency on Redis.
