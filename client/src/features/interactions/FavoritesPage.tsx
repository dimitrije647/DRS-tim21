import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import { tokenStore } from '../../services/authToken'
import type { PaginatedResponse } from '../../types/api'
import type { Favorite } from '../../types/location'
import { LocationCard } from '../locations/components/LocationCard'
import { getFavorites } from './api'
import { FavoriteButton, FavoriteFeedback } from './FavoriteButton'
import { rejectFavoriteToken, useFavorites } from './useFavorites'
import '../locations/locations.css'

type Result = { key: string; collection: PaginatedResponse<Favorite> } | { key: string; error: unknown; title: string }

function Collection({ favorites }: { favorites: ReturnType<typeof useFavorites> }) {
  const [page, setPage] = useState(1)
  const [retry, setRetry] = useState(0)
  const [result, setResult] = useState<Result>()
  const heading = useRef<HTMLHeadingElement>(null)
  const { successId } = favorites
  // Keep the refresh context through retries and page correction until data arrives.
  const loaded = useRef({ successId, hasPage: false })
  const key = [page, retry, favorites.version].join(':')
  const current = result?.key === key ? result : undefined

  useEffect(() => {
    const controller = new AbortController()
    const token = tokenStore.getToken()
    const title = successId !== loaded.current.successId
      ? 'Favorites changed, but the list could not refresh'
      : loaded.current.hasPage ? 'Could not load this favorites page' : 'Could not load favorites'
    getFavorites(page, 12, controller.signal).then(collection => {
      if (controller.signal.aborted || tokenStore.getToken() !== token) return
      const last = Math.max(1, collection.meta.pages)
      if (page > last) setPage(last)
      else {
        loaded.current = { successId, hasPage: true }
        setResult({ key, collection })
      }
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return
      rejectFavoriteToken(error, token)
      if (tokenStore.getToken() === token) setResult({ key, error, title })
    })
    return () => controller.abort()
  }, [key, page, successId])

  useEffect(() => {
    if (!current && document.activeElement === document.body) heading.current?.focus()
  }, [current])

  const collection = current && 'collection' in current ? current.collection : null
  return (
    <>
      <h1 className="page__title" tabIndex={-1} ref={heading}>My Favorites
        {collection && ` (${collection.meta.total})`}
      </h1>
      <FavoriteFeedback favorites={favorites} />
      {!current ? <LoadingState label="Loading favorites…" />
        : 'error' in current ? (
          <ErrorState title={current.title}
            error={current.error} onRetry={() => setRetry(n => n + 1)} />
        ) : collection && (
          <>
            {!collection.data.length ? (
              <EmptyState title="No favorites yet" description="Use the heart on a fishing location to save it here."
                action={<Link to="/locations">Explore fishing locations</Link>} />
            ) : (
              <div className="locations-grid">
                {collection.data.map(({ location, created_at }) => (
                  <LocationCard key={location.id} location={location} savedAt={created_at}>
                    <FavoriteButton location={location} favorites={favorites} saved />
                  </LocationCard>
                ))}
              </div>
            )}
            {collection.meta.pages > 1 && (
              <nav className="locations-pagination" aria-label="Favorite pages">
                <button className="location-button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
                <span aria-live="polite">Page {page} of {collection.meta.pages}</span>
                <button className="location-button" disabled={page >= collection.meta.pages} onClick={() => setPage(page + 1)}>Next</button>
              </nav>
            )}
          </>
        )}
    </>
  )
}

export function FavoritesPage() {
  const favorites = useFavorites()
  return (
    <main className="page locations-page">
      <nav className="locations-nav" aria-label="Favorites navigation">
        <Link to="/locations">← Back to locations</Link>
      </nav>
      {favorites.access.userId
        ? <Collection key={favorites.epoch} favorites={favorites} />
        : <EmptyState title={favorites.access.message ?? 'Sign in required'} description="Sign in to view your favorite locations." />}
    </main>
  )
}
