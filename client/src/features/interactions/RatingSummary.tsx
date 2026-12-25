import type { FishingLocation } from '../../types/location'
import './ratings.css'

export function Stars({ score }: { score: number }) {
  return (
    <span className="rating-stars" aria-hidden="true">
      <span>★★★★★</span><span style={{ width: `${score * 20}%` }}>★★★★★</span>
    </span>
  )
}

export function RatingSummary({ location }: {
  location: Pick<FishingLocation, 'average_rating' | 'rating_count'>
}) {
  const { average_rating: average, rating_count: count } = location
  if (average == null) return <span>No ratings yet</span>
  return (
    <div className="rating-row">
      <Stars score={average} />
      <span>{average} / 5 · {count} {count === 1 ? 'rating' : 'ratings'}</span>
    </div>
  )
}
