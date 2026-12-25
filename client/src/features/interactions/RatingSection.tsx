import { useEffect, useState } from 'react'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import type { FishingLocation } from '../../types/location'
import { getLocation } from '../locations/api'
import { RatingSummary, Stars } from './RatingSummary'
import { useRatings, type Access } from './useRatings'

interface Props {
  location: FishingLocation
  access: Access
}

export function RatingSection({ location, access }: Props) {
  const [summary, setSummary] = useState(location)
  const [refresh, setRefresh] = useState(0)
  const [publicVersion, setPublicVersion] = useState(0)
  const [error, setError] = useState<Error>()
  const [loading, setLoading] = useState(false)

  function refreshSummary() {
    setError(undefined)
    setLoading(true)
    setRefresh(value => value + 1)
  }

  // LocationDetails is keyed by location. Session changes replace only RatingPanel.
  function refreshPublic() {
    setPublicVersion(value => value + 1)
    refreshSummary()
  }

  useEffect(() => {
    if (!refresh) return
    const controller = new AbortController()
    getLocation(location.id, controller.signal).then(data => {
      if (!controller.signal.aborted) setSummary(data)
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [location.id, refresh])

  return (
    <section className="location-details__section ratings" aria-label="Location ratings">
      <h2>Ratings</h2>
      {loading ? <LoadingState label="Updating average…" /> : error
        ? <ErrorState title="Could not refresh the rating summary" error={error} onRetry={refreshSummary} />
        : <RatingSummary location={summary} />}
      <RatingPanel key={JSON.stringify([location.id, access.userId, access.sessionId])} location={location}
        access={access} publicVersion={publicVersion} refreshPublic={refreshPublic} />
    </section>
  )
}

function RatingPanel({ location, access, publicVersion, refreshPublic }: Props & {
  publicVersion: number
  refreshPublic: () => void
}) {
  const owner = access.userId === location.author.id
  const { page, pages, heading, navigation, load, result, loadError, saved, personalError,
    retryPersonal, selected, setSelected, pending, notice, failure, blocked, change, refresh } =
    useRatings(location.id, access, owner, publicVersion, refreshPublic)
  const previousDisabled = pending || !result || page <= 1
  const nextDisabled = pending || !result || page >= pages

  return (
    <>
      {access.message ? <p>{access.message}. Sign in to rate this location.</p> : owner
        ? <p>You cannot rate your own location.</p>
        : (
          <div>
            {personalError && <ErrorState title="Could not load your rating" error={personalError}
              onRetry={retryPersonal} />}
            {saved === undefined && !personalError && !pending && !blocked &&
              <LoadingState label="Loading your rating…" />}
            {saved !== undefined && (
              <p>{saved === null ? 'You have no saved rating.' : `Your saved rating: ${saved} / 5`}</p>
            )}
            <fieldset className="rating-choice" disabled={pending || blocked}>
              <legend>{selected ? `Selected: ${selected} / 5` : 'Select a rating'}</legend>
              {[1, 2, 3, 4, 5].map(score => (
                <label key={score}>
                  <input type="radio" name="rating" value={score} checked={selected === score}
                    aria-label={`${score} ${score === 1 ? 'star' : 'stars'}`}
                    onChange={() => setSelected(score)} />
                  <span aria-hidden="true">{score <= (selected ?? 0) ? '★' : '☆'}</span>
                </label>
              ))}
            </fieldset>
            <div className="rating-row">
              <button type="button" className="location-button location-button--primary"
                disabled={!selected || pending || blocked} onClick={() => selected && change(selected)}>
                Save rating
              </button>
              <button type="button" className="location-button"
                disabled={saved == null || pending || blocked} onClick={() => change(null)}>
                Remove my rating
              </button>
            </div>
            <div role="status">{pending ? 'Updating rating…' : notice}</div>
            {failure && (
              <div role="alert" className="location-filters__error">
                <p>{failure}</p>
                {!blocked && <button className="location-button" onClick={refresh}>Refresh ratings</button>}
              </div>
            )}
          </div>
        )}
      <h3 ref={heading} tabIndex={-1}>Public ratings</h3>
      {loadError ? <ErrorState error={loadError} title="Could not load public ratings"
        onRetry={() => load(page)} /> : !result ? <LoadingState label="Loading ratings…" />
        : !result.data.length ? <p>No public ratings yet.</p> : (
          <ul className="rating-list">
            {result.data.map(({ id, user, score, created_at }) => (
              <li key={id} className="rating-row">
                <strong>{user.first_name} {user.last_name}</strong>
                <Stars score={score} />
                <span>{score} / 5</span>
                <time dateTime={created_at}>{new Date(created_at).toLocaleDateString()}</time>
              </li>
            ))}
          </ul>
        )}
      {pages > 1 && (
        <nav ref={navigation} className="rating-row" aria-label="Rating pages">
          <button className="location-button" aria-disabled={previousDisabled}
            onClick={() => !previousDisabled && load(page - 1)}>Previous</button>
          <span aria-live="polite">Page {page} of {pages}</span>
          <button className="location-button" aria-disabled={nextDisabled}
            onClick={() => !nextDisabled && load(page + 1)}>Next</button>
        </nav>
      )}
    </>
  )
}
