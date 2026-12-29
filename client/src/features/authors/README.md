# Public author profiles

`/authors/:userId` is a public route discovered by `App.tsx`. AUTHOR and ADMIN
profiles are available to visitors of every role and to signed-out visitors.
Invalid IDs are rejected locally. Missing and ineligible accounts show the
same not-found state. [Top Authors](../rankings/README.md) at
`/rankings#top-authors` links to these profiles and shares AuthorAvatar,
including its initials fallback when a profile image is missing or fails.

The page uses the shared API client to load `GET /authors/{user_id}` and
`GET /authors/{user_id}/locations?page=1&per_page=12` under the API base URL.
The two requests start independently and have separate loading, error and
retry states. Switching authors cancels both requests. Changing the URL's
`page` parameter replaces only the locations request. The server supplies
newest-first ordering and the current total. If the page disappears, the
last available page replaces the invalid history entry.

Both requests validate successful responses before rendering. The profile must
match the requested author and contain a valid public identity, rating summary
and nullable catch. Publications must belong to that author, have distinct IDs
and fit the requested page size. The page and size must match the request and
the page count must agree with the total. The collection and count queries
can observe different committed states, so the total may imply a different
number of rows than the server returned. Invalid data shows a retry action for
the affected section. HTTP 404 on the profile still shows Author not found.
An author with no locations can have an empty publications list.

Shared response checks preserve name text. Historical user and species names
must be strings without applying new-entry rules. Location names must contain
text after Python-style whitespace removal. Timestamps require a valid ISO
datetime with a timezone and support up to six fractional digits.

The profile uses the public registration date and `RatingSummary` for all
individual ratings received across the author's locations. The largest catch
is the heaviest catch by any angler at those locations. The public `RecordCatch`
supplies the actual angler, species, measurements and date. Its location links
to the location details page. No diary notes or catch images are requested.

`AuthorLink` links eligible bylines in location cards and details to profiles.
The current author's name stays plain text on their own page. The profile
links back to public browsing and uses `LocationCard`, `FavoriteButton` and
one `useFavoriteStatuses` call per visible page. Only signed-in visitors
request membership. Writes and session changes use the shared interactions store.
