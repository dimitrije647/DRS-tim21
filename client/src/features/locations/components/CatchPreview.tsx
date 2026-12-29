import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ErrorState } from '../../../components/ErrorState'
import { LoadingState } from '../../../components/LoadingState'
import type { RecordCatch } from '../../../types/catch'
import { timestamp } from '../../../utils/publicResponses'
import { getLocationCatches, getRecordCatches } from '../../catches/api'

async function recent(id: number) {
  return (await getLocationCatches(id, { page: 1, per_page: 3 })).data
}

function record(id: number) {
  return getRecordCatches({ location_id: id, limit: 1 })
}

function CatchGroup({ id, load, title, empty }: {
  id: number
  load: (id: number) => Promise<RecordCatch[]>
  title: string
  empty: string
}) {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ items: RecordCatch[] } | { error: unknown }>()

  useEffect(() => {
    let active = true
    // The diary APIs have no cancellation parameter. Skip a discarded mount.
    queueMicrotask(async () => {
      if (!active) return
      try {
        const items = await load(id)
        if (!Array.isArray(items) || items.some(item =>
          typeof item?.fish_species?.name !== 'string' || typeof item.angler?.first_name !== 'string'
          || typeof item.angler.last_name !== 'string' || !Number.isFinite(item.weight_kg)
          || !timestamp(item.caught_at) || !Number.isSafeInteger(item.catch_id))) {
          throw new Error('Invalid catch data.')
        }
        if (active) setResult({ items })
      } catch (error) {
        if (active) setResult({ error })
      }
    })
    return () => { active = false }
  }, [id, load, attempt])

  return (
    <div>
      <h3>{title}</h3>
      {!result ? <LoadingState label={`Loading ${title.toLowerCase()}…`} />
        : 'error' in result ? <ErrorState title={`Could not load ${title.toLowerCase()}`} error={result.error}
          onRetry={() => { setResult(undefined); setAttempt(n => n + 1) }} />
        : !result.items.length ? <p>{empty}</p>
        : <ul>{result.items.map(item => (
          <li key={item.catch_id}>
            <strong>{item.fish_species.name} · {item.weight_kg} kg</strong>
            {' — '}{item.angler.first_name} {item.angler.last_name}
            {' · '}<time dateTime={item.caught_at}>{new Date(item.caught_at).toLocaleDateString()}</time>
          </li>
        ))}</ul>}
    </div>
  )
}

export function CatchPreview({ id, signedIn }: { id: number; signedIn: boolean }) {
  return (
    <section className="location-details__section catch-preview" aria-labelledby="location-catches">
      <h2 id="location-catches">Recorded catches</h2>
      <CatchGroup id={id} load={record} title="Location record" empty="No record catch yet." />
      <CatchGroup id={id} load={recent} title="Recent catches" empty="No catches at this location yet." />
      <nav className="locations-nav" aria-label="Catch diary">
        <Link to={`/catches/locations/${id}`}>View all catches here</Link>
        {signedIn && <Link to="/catches">My Catch Diary</Link>}
      </nav>
    </section>
  )
}
