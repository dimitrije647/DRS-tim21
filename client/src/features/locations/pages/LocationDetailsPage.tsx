import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import type { FishingLocation } from '../../../types/location'
import { AuthorLink } from '../../authors/AuthorLink'
import { LocationLoader } from '../components/LocationLoader'
import { CatchPreview } from '../components/CatchPreview'
import { LocationActions } from '../components/LocationActions'
import { parseLocationId } from '../locationId'
import { useLocationAccess } from '../hooks/useLocationAccess'
import { LocationImage } from '../components/LocationImage'
import { RatingSection } from '../../interactions/RatingSection'
import { CommentSection } from '../../interactions/CommentSection'
import { FavoriteButton, FavoriteFeedback } from '../../interactions/FavoriteButton'
import { useFavoriteStatuses } from '../../interactions/useFavorites'
import '../locations.css'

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
  const favorites = useFavoriteStatuses([location.id])
  const { access } = favorites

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
            <p className="location-details__author">Published by <AuthorLink author={location.author} /></p>
          </div>
          <div className="favorite-actions">
            <FavoriteButton location={location} favorites={favorites} saved={favorites.status(location.id)} />
            <span className="location-card__difficulty">{readableEnum(location.difficulty)}</span>
          </div>
        </header>
        <FavoriteFeedback favorites={favorites} />

        {access.userId === location.author.id && access.isCurrent && (
          <LocationActions key={access.sessionId} location={location} isCurrent={access.isCurrent} />
        )}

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

        <CatchPreview id={location.id} signedIn={!!access.userId} />
        <RatingSection location={location} access={access} />
        <CommentSection locationId={location.id} access={access} />

        <footer className="location-details__dates">
          <span>Created {formatDate(location.created_at)}</span>
          {location.updated_at !== location.created_at && <span>Updated {formatDate(location.updated_at)}</span>}
        </footer>
      </div>
    </article>
  )
}

export function LocationDetailsPage() {
  const access = useLocationAccess()
  const { locationId } = useParams()
  const id = parseLocationId(locationId)
  return (
    <main className="page locations-page location-details-page">
      <nav className="locations-nav" aria-label="Location navigation">
        <Link to="/locations">← Back to locations</Link>
        {access.userId && <Link to="/favorites">My Favorites</Link>}
      </nav>

      <LocationLoader id={id}>
        {location => <LocationDetails key={location.id} location={location} />}
      </LocationLoader>
    </main>
  )
}
