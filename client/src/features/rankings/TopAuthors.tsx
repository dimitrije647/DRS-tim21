import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import { AuthorAvatar } from '../authors/AuthorAvatar'
import { AuthorLink } from '../authors/AuthorLink'
import { RatingSummary } from '../interactions/RatingSummary'
import { getTopAuthors, useRanking } from './api'

export function TopAuthors({ refresh }: { refresh: number }) {
  const { heading, items, pending, error, retry } = useRanking(getTopAuthors, refresh)

  return (
    <section aria-labelledby="top-authors">
      <h2 id="top-authors" ref={heading} tabIndex={-1}>Top Authors</h2>
      <p className="rankings-description">Ranked by average rating across all published locations.</p>
      {pending && !items && <LoadingState label="Loading top authors…" />}
      <div role="status">{pending && items && 'Refreshing top authors…'}</div>
      {error != null && <ErrorState error={error} onRetry={retry}
        title={items ? 'Refresh failed. Showing previous author results.' : 'Could not load top authors'} />}
      {items && (items.length === 0 ? <EmptyState title="No published authors yet" /> : (
        <ol className="rankings-list ranked-authors" role="list">
          {items.map((author, index) => (
            <li className="ranked-author" key={author.id}>
              <span className="ranking-position" aria-hidden="true">#{index + 1}</span>
              <AuthorAvatar author={author} />
              <div>
                <h3><AuthorLink author={author} /></h3>
                <span className="ranked-author-role">{author.role}</span>
              </div>
              <div className="ranked-author-stats">
                <strong>{author.location_count} published {author.location_count === 1 ? 'location' : 'locations'}</strong>
                <RatingSummary location={author} />
                {author.average_rating === null && <span> · 0 ratings</span>}
              </div>
            </li>
          ))}
        </ol>
      ))}
    </section>
  )
}
