import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import { FavoriteButton, FavoriteFeedback } from '../interactions/FavoriteButton'
import { useFavoriteStatuses } from '../interactions/useFavorites'
import { LocationCard } from '../locations/components/LocationCard'
import { getPopularLocations, useRanking } from './api'

export function PopularLocations({ refresh, successId }: { refresh: number; successId: number }) {
  // The initial successId is part of the first request key. Only a new success changes it.
  const { heading, items, pending, error, retry, settledRefresh } = useRanking(getPopularLocations, refresh, successId)
  // Wait for the visible IDs before rechecking membership, including unchanged lists.
  const favorites = useFavoriteStatuses(items?.map(location => location.id) ?? [], settledRefresh)

  return (
    <section aria-labelledby="popular-locations">
      <h2 id="popular-locations" ref={heading} tabIndex={-1}>Popular Locations</h2>
      <p className="rankings-description">Ranked by ratings and favorites.</p>
      {pending && !items && <LoadingState label="Loading popular locations…" />}
      <div role="status">{pending && items && 'Refreshing popular locations…'}</div>
      {error != null && <ErrorState error={error} onRetry={retry}
        title={items ? 'Refresh failed. Showing previous location results.' : 'Could not load popular locations'} />}
      <FavoriteFeedback favorites={favorites} />
      {items && (items.length === 0 ? <EmptyState title="No fishing locations yet" /> : (
        <ol className="locations-grid rankings-list" role="list">
          {items.map((location, index) => (
            <li className="ranked-location" key={location.id}>
              <span className="ranking-position" aria-hidden="true">#{index + 1}</span>
              <LocationCard location={location} heading="h3">
                <FavoriteButton location={location} favorites={favorites} saved={favorites.status(location.id)} />
              </LocationCard>
            </li>
          ))}
        </ol>
      ))}
    </section>
  )
}
