import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useParams, useSearchParams } from 'react-router'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import { ApiRequestError } from '../../services/apiClient'
import type { PaginatedResponse } from '../../types/api'
import type { FishingLocation } from '../../types/location'
import type { AuthorProfile } from '../../types/user'
import { FavoriteButton, FavoriteFeedback } from '../interactions/FavoriteButton'
import { useFavoriteStatuses } from '../interactions/useFavorites'
import { LocationCard } from '../locations/components/LocationCard'
import { parseLocationId as parsePositiveId } from '../locations/locationId'
import { getAuthorLocations, getAuthorProfile } from './api'
import { ProfileHeader } from './ProfileHeader'
import '../locations/locations.css'
import './authors.css'

type Result<T> = { data: T } | { error: unknown }
type LocationPage = PaginatedResponse<FishingLocation>

function pageSearch(page: number) {
  return page === 1 ? '' : `?page=${page}`
}

function Publications({ userId, page, onTotal }: {
  userId: number
  page: number
  onTotal: (total: number) => void
}) {
  const [result, setResult] = useState<Result<LocationPage>>()
  const [retry, setRetry] = useState(0)
  const collection = result && 'data' in result ? result.data : undefined
  const favorites = useFavoriteStatuses(collection?.data.map(location => location.id) ?? [])
  const [, setSearch] = useSearchParams()

  useEffect(() => {
    const controller = new AbortController()
    getAuthorLocations(userId, page, 12, controller.signal).then(data => {
      if (controller.signal.aborted) return
      onTotal(data.meta.total)
      setResult({ data })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult({ error })
    })
    return () => controller.abort()
  }, [userId, page, retry, onTotal])

  if (!result) return <LoadingState label="Loading published locations…" />
  if ('error' in result) {
    return <ErrorState title="Could not load published locations" error={result.error}
      onRetry={() => { setResult(undefined); setRetry(n => n + 1) }} />
  }

  const { data, meta } = result.data
  const last = Math.max(1, meta.pages)
  if (page > last) return <Navigate replace to={{ search: pageSearch(last) }} />
  if (!data.length) return <EmptyState title="No published locations yet" />

  return (
    <>
      <FavoriteFeedback favorites={favorites} />
      <div className="locations-grid">
        {data.map(location => (
          <LocationCard key={location.id} location={location} heading="h3">
            <FavoriteButton location={location} favorites={favorites} saved={favorites.status(location.id)} />
          </LocationCard>
        ))}
      </div>
      {meta.pages > 1 && (
        <nav className="locations-pagination" aria-label="Published location pages">
          <button className="location-button" disabled={page === 1}
            onClick={() => setSearch(pageSearch(page - 1))}>Previous</button>
          <span aria-live="polite">Page {meta.page} of {meta.pages} · {meta.total} locations</span>
          <button className="location-button" disabled={page >= meta.pages}
            onClick={() => setSearch(pageSearch(page + 1))}>Next</button>
        </nav>
      )}
    </>
  )
}

function MissingAuthor() {
  return (
    <div role="status">
      <h1 className="page__title">Author not found</h1>
      <p className="page__subtitle">Check the address or return to the location list.</p>
    </div>
  )
}

function Author({ userId }: { userId: number }) {
  const [search] = useSearchParams()
  const page = parsePositiveId(search.get('page') ?? undefined) ?? 1
  const [result, setResult] = useState<Result<AuthorProfile>>()
  const [total, setTotal] = useState<number>()
  const [retry, setRetry] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const previousPage = useRef(page)

  useEffect(() => {
    const controller = new AbortController()
    getAuthorProfile(userId, controller.signal).then(data => {
      if (!controller.signal.aborted) setResult({ data })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult({ error })
    })
    return () => controller.abort()
  }, [userId, retry])

  useEffect(() => {
    if (previousPage.current === page) return
    previousPage.current = page
    heading.current?.focus()
    heading.current?.scrollIntoView({ block: 'start' })
  }, [page])

  if (result && 'error' in result && result.error instanceof ApiRequestError && result.error.status === 404) {
    return <MissingAuthor />
  }

  return (
    <>
      {result && 'data' in result ? <ProfileHeader author={result.data} total={total ?? result.data.location_count} /> : (
        <>
          <h1 className="page__title">Author profile</h1>
          {result
            ? <ErrorState title="Could not load author profile" error={result.error}
                onRetry={() => { setResult(undefined); setRetry(n => n + 1) }} />
            : <LoadingState label="Loading author profile…" />}
        </>
      )}
      <section className="author-publications" aria-labelledby="published-title">
        <h2 id="published-title" ref={heading} tabIndex={-1}>Published locations</h2>
        <Publications key={page} userId={userId} page={page} onTotal={setTotal} />
      </section>
    </>
  )
}

export function AuthorProfilePage() {
  const { userId } = useParams()
  const id = parsePositiveId(userId)
  return (
    <main className="page locations-page author-page">
      <nav className="locations-nav" aria-label="Author navigation">
        <Link to="/locations">← Back to locations</Link>
      </nav>
      {id ? <Author key={id} userId={id} /> : <MissingAuthor />}
    </main>
  )
}
