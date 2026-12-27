import { useState } from 'react'
import { Link } from 'react-router'
import type { AuthorProfile } from '../../types/user'
import { RatingSummary } from '../interactions/RatingSummary'

function DateLabel({ value }: { value: string }) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return <>Unavailable</>
  return <time dateTime={value}>{date.toLocaleDateString()}</time>
}

function Avatar({ author }: { author: AuthorProfile }) {
  const [failed, setFailed] = useState(false)
  const initials = [author.first_name, author.last_name].map(name => Array.from(name.trim())[0]).join('')
  return (
    <div className="author-avatar" aria-hidden="true">
      {author.profile_image_url && !failed
        ? <img alt="" src={author.profile_image_url} onError={() => setFailed(true)} />
        : initials.toUpperCase() || '?'}
    </div>
  )
}

export function ProfileHeader({ author, total }: { author: AuthorProfile; total: number }) {
  const record = author.largest_catch
  return (
    <header className="author-panel">
      <div className="author-overview">
        <Avatar author={author} />
        <div>
          <p className="page__eyebrow">{author.role}</p>
          <h1 className="page__title">{author.first_name} {author.last_name}</h1>
          <p className="author-muted">Joined <DateLabel value={author.created_at} /></p>
        </div>
        <div className="author-stats">
          <strong>{total} published {total === 1 ? 'location' : 'locations'}</strong>
          <RatingSummary location={author} />
          {author.average_rating === null && <span className="author-muted"> · {author.rating_count} ratings</span>}
        </div>
      </div>
      <section className="author-catch" aria-labelledby="catch-title">
        <h2 id="catch-title">Largest catch at this author's locations</h2>
        {record ? (
          <div className="author-record">
            <div>
              <strong>{record.fish_species.name}</strong>
              <p className="author-muted">Caught by {record.angler.first_name} {record.angler.last_name}</p>
            </div>
            <div>
              <strong>{record.weight_kg} kg{record.length_cm != null && ` · ${record.length_cm} cm`}</strong>
              <p className="author-muted"><DateLabel value={record.caught_at} /></p>
            </div>
            {record.location && (
              <Link className="author-link" to={`/locations/${record.location.id}`}>{record.location.name}</Link>
            )}
          </div>
        ) : <p className="author-muted">No catches recorded at these locations yet.</p>}
      </section>
    </header>
  )
}
