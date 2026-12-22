import { useEffect, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { EmptyState } from '../../../components/EmptyState'
import { ErrorState } from '../../../components/ErrorState'
import { LoadingState } from '../../../components/LoadingState'
import { ApiRequestError } from '../../../services/apiClient'
import type { FishingLocation } from '../../../types/location'
import { getLocation } from '../api'
import { LocationImage } from '../components/LocationImage'
import '../locations.css'

type DetailsState =
  | { id: number; status: 'loading' }
  | { id: number; status: 'success'; location: FishingLocation }
  | { id: number; status: 'error'; error: unknown }

function parseLocationId(value: string | undefined): number | null {
  if (!value || !/^\d+$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) && id >= 1 && id <= 2_147_483_647 ? id : null
}

function readableEnum(value: string | null | undefined): string {
  if (!value) return 'Not specified'
  return value.toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Unavailable' : date.toLocaleString()
}

function DetailItem({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="location-detail-item">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function LocationDetails({ location }: { location: FishingLocation }) {
  const authorName = `${location.author.first_name} ${location.author.last_name}`.trim()

  return (
    <article className="location-details">
      <LocationImage
        imageUrl={location.image_url}
        locationName={location.name}
        className="location-details__image"
        fallbackClassName="location-details__image-fallback"
      />
      <div className="location-details__body">
        <header className="location-details__header">
          <div>
            <p className="page__eyebrow">Fishing location</p>
            <h1 className="page__title">{location.name}</h1>
            <p className="location-details__author">Published by {authorName || 'Unknown author'}</p>
          </div>
          <span className="location-card__difficulty">{readableEnum(location.difficulty)}</span>
        </header>

        {location.description && (
          <section className="location-details__section">
            <h2>About this location</h2>
            <p className="location-details__description">{location.description}</p>
          </section>
        )}

        <section className="location-details__section">
          <h2>Location information</h2>
          <dl className="location-details__grid">
            <DetailItem label="Water type">{readableEnum(location.water_type)}</DetailItem>
            <DetailItem label="Difficulty">{readableEnum(location.difficulty)}</DetailItem>
            <DetailItem label="Coordinates">{location.latitude}, {location.longitude}</DetailItem>
            <DetailItem label="Target fish species">
              {location.fish_species.length
                ? location.fish_species.map((species) => species.name).join(', ')
                : 'Not specified'}
            </DetailItem>
            <DetailItem label="Recommended season">{readableEnum(location.recommended_season)}</DetailItem>
            <DetailItem label="Recommended time">{readableEnum(location.recommended_time_of_day)}</DetailItem>
            <DetailItem label="Recommended duration">{location.recommended_duration_hours} hours</DetailItem>
            <DetailItem label="Recommended anglers">{location.recommended_anglers}</DetailItem>
            <DetailItem label="Equipment and bait">{location.equipment_and_bait || 'Not specified'}</DetailItem>
            <DetailItem label="Fishing technique">{location.fishing_technique || 'Not specified'}</DetailItem>
          </dl>
        </section>

        {location.tags.length > 0 && (
          <section className="location-details__section">
            <h2>Tags</h2>
            <ul className="location-card__tags" aria-label="Location tags">
              {location.tags.map((tag) => <li key={tag}>{tag}</li>)}
            </ul>
          </section>
        )}

        <footer className="location-details__dates">
          <span>Created {formatDate(location.created_at)}</span>
          {location.updated_at !== location.created_at && <span>Updated {formatDate(location.updated_at)}</span>}
        </footer>
      </div>
    </article>
  )
}

export function LocationDetailsPage() {
  const { locationId } = useParams()
  const id = parseLocationId(locationId)
  const [retry, setRetry] = useState(0)
  const [state, setState] = useState<DetailsState>({ id: 0, status: 'loading' })

  useEffect(() => {
    if (id === null) return

    const controller = new AbortController()
    getLocation(id, controller.signal)
      .then((location) => {
        if (!controller.signal.aborted) setState({ id, status: 'success', location })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ id, status: 'error', error })
      })

    return () => controller.abort()
  }, [id, retry])

  function retryRequest() {
    if (id === null) return
    setState({ id, status: 'loading' })
    setRetry((value) => value + 1)
  }

  const currentState = id !== null && state.id === id ? state : null
  const notFound = currentState?.status === 'error'
    && currentState.error instanceof ApiRequestError
    && currentState.error.status === 404

  return (
    <main className="page locations-page location-details-page">
      <nav className="locations-nav" aria-label="Location navigation">
        <Link to="/locations">← Back to locations</Link>
      </nav>

      {id === null ? (
        <EmptyState title="Invalid location ID" description="The location ID must be a positive whole number." />
      ) : currentState === null || currentState.status === 'loading' ? (
        <LoadingState label="Loading location details…" />
      ) : currentState.status === 'error' && notFound ? (
        <EmptyState title="Location not found" description="This location may have been removed or the address may be incorrect." />
      ) : currentState.status === 'error' ? (
        <ErrorState error={currentState.error} title="Could not load location details" onRetry={retryRequest} />
      ) : (
        <LocationDetails key={currentState.location.id} location={currentState.location} />
      )}
    </main>
  )
}
