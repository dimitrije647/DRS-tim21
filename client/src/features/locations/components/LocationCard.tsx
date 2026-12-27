import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { FishingLocation } from '../../../types/location'
import { AuthorLink } from '../../authors/AuthorLink'
import { RatingSummary } from '../../interactions/RatingSummary'
import { LocationImage } from './LocationImage'

export function LocationCard({ location, children, savedAt, heading: Heading = 'h2' }: {
  location: FishingLocation
  children: ReactNode
  savedAt?: string
  heading?: 'h2' | 'h3'
}) {
  return (
    <article className="location-card">
      <LocationImage
        imageUrl={location.image_url}
        locationName={location.name}
        className="location-card__image"
        fallbackClassName="location-card__image-fallback"
      />
      <div className="location-card__content">
        <div className="location-card__heading">
          <Heading>{location.name}</Heading>
          {children}
        </div>
        <p className="location-card__meta">
          <span className="location-card__difficulty">{location.difficulty}</span> {location.water_type} · by <AuthorLink author={location.author} />
        </p>
        {savedAt && <p className="location-card__meta">Saved <time dateTime={savedAt}>
          {new Date(savedAt).toLocaleDateString()}
        </time></p>}
        <RatingSummary location={location} />
        {location.description && <p className="location-card__description">{location.description}</p>}
        <dl className="location-card__details">
          <div>
            <dt>Recommended duration</dt>
            <dd>{location.recommended_duration_hours} h</dd>
          </div>
          <div>
            <dt>Fish species</dt>
            <dd>{location.fish_species.map((species) => species.name).join(', ') || 'Not specified'}</dd>
          </div>
        </dl>
        {location.tags.length > 0 && (
          <ul className="location-card__tags" aria-label="Location tags">
            {location.tags.map((tag) => <li key={tag}>{tag}</li>)}
          </ul>
        )}
        <Link className="location-card__details-link" to={`/locations/${location.id}`}>
          View location details <span aria-hidden="true">→</span>
        </Link>
      </div>
    </article>
  )
}
