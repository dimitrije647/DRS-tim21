import type { FishingLocation } from '../../types/location'
import { ErrorState } from '../../components/ErrorState'
import type { useFavorites, useFavoriteStatuses } from './useFavorites'

type Favorites = ReturnType<typeof useFavorites>

export function FavoriteFeedback({ favorites }: { favorites: Favorites | ReturnType<typeof useFavoriteStatuses> }) {
  if (!favorites.access.userId) return null
  return (
    <div className="favorite-feedback">
      <div role="status">{favorites.notice || ('loading' in favorites && favorites.loading && 'Checking favorites…')}</div>
      {Array.from(favorites.warnings, ([id, warning]) => (
        <div key={id} role="alert">
          {warning.name}: {warning.message}
          {warning.uncertain && ' Change unconfirmed. The server may still be processing it.'}{' '}
          <button type="button" className="location-button" aria-label={`Dismiss warning for ${warning.name}`}
            onClick={() => favorites.dismiss(id)}>Dismiss</button>
        </div>
      ))}
      {Array.from(favorites.warnings.values()).some(warning => warning.uncertain) && (
        <button type="button" className="location-button" onClick={favorites.checkAgain}>
          Check favorites again
        </button>
      )}
      {'loadError' in favorites && favorites.loadError != null && (
        <ErrorState title="Favorite status unavailable" error={favorites.loadError} onRetry={favorites.retry} />
      )}
    </div>
  )
}

export function FavoriteButton({ location, favorites, saved }: {
  location: FishingLocation
  favorites: Favorites
  saved: boolean | undefined
}) {
  const { id, name } = location
  const pending = favorites.pending.has(id)
  const loading = 'loading' in favorites && !!favorites.loading
  const signedIn = !!favorites.access.userId
  const unknown = saved === undefined
  const label = !signedIn ? 'Sign in to save favorites' : pending ? 'Updating favorite'
    : loading ? 'Checking favorites' : unknown ? 'Favorite status unavailable'
      : saved ? 'Remove from favorites' : 'Add to favorites'
  return (
    <button type="button" className="favorite-button" title={label}
      aria-label={`${label}: ${name}`} aria-pressed={signedIn ? saved : undefined}
      aria-disabled={!signedIn || pending || unknown} aria-busy={pending || loading}
      onClick={() => {
        if (signedIn && !unknown && !pending) favorites.toggle(id, name, !saved)
      }}>
      <span aria-hidden="true">{!signedIn ? '🔒' : pending || loading ? '…' : unknown ? '?' : saved ? '♥' : '♡'}</span>
      {!signedIn && 'Sign in to save'}
    </button>
  )
}
