import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import { getRecordCatches } from '../api'
import type { RecordCatch } from '../../../types/catch'

import { LoadingState } from '../../../components/LoadingState'
import { ErrorState } from '../../../components/ErrorState'
import { EmptyState } from '../../../components/EmptyState'

import '../catches.css'


export function RecordCatchesPage() {

  const [records, setRecords] = useState<RecordCatch[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {

    let active = true

    getRecordCatches({ limit: 50 })
      .then((data) => {
        if (active) setRecords(data)
      })
      .catch((error: unknown) => {
        if (active) setError(error)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }

  }, [])


  return (
    <main className="page catch-page">

      <nav className="catch-nav">
        <Link className="catch-link" to="/">
          Home
        </Link>

        <Link className="catch-link" to="/catches">
          My diary
        </Link>

        <Link className="catch-link" to="/catches/locations">
          Location catches
        </Link>
      </nav>

      <header className="catch-page__header">
        <div>
          <h1 className="page__title">
            Record Catches
          </h1>

          <p className="page__subtitle">
            The heaviest recorded catch for each fish species.
          </p>
        </div>
      </header>

      {loading ? (
        <LoadingState label="Loading records…" />

      ) : error !== null ? (
        <ErrorState error={error} />

      ) : records.length === 0 ? (
        <EmptyState title="No records yet" />

      ) : (
        <section className="catch-grid">

          {records.map((record) => (

            <article
              key={record.catch_id}
              className="catch-card"
            >

              <div className="catch-card__body">

                <h2>{record.fish_species.name}</h2>

                <div className="catch-card__stats">
                  <strong>{record.weight_kg} kg</strong>

                  <span>
                    {record.length_cm === null
                      ? '—'
                      : `${record.length_cm} cm`}
                  </span>
                </div>

                <p>
                  {record.angler.first_name}
                  {' '}
                  {record.angler.last_name}
                </p>

                <p className="catch-muted">
                  {record.location?.name ?? 'Unknown location'}
                </p>

                <p className="catch-muted">
                  {new Date(record.caught_at).toLocaleString()}
                </p>

                {record.location && (
                  <Link
                    className="catch-link"
                    to={
                      `/catches/locations/${record.location.id}`
                    }
                  >
                    View location catches →
                  </Link>
                )}

              </div>

            </article>

          ))}

        </section>
      )}

    </main>
  )
}