import { useEffect, useState } from 'react'

import {
  getLocationCatches,
  getRecordCatches,
  type LocationCatch,
} from '../api'

import type { RecordCatch } from '../../../types/catch'
import type { PaginatedResponse } from '../../../types/api'

import { LoadingState } from '../../../components/LoadingState'
import { ErrorState } from '../../../components/ErrorState'
import { EmptyState } from '../../../components/EmptyState'


interface LocationCatchesProps {
  locationId: number
}


export function LocationCatches({
  locationId,
}: LocationCatchesProps) {

  const [result, setResult] =
    useState<PaginatedResponse<LocationCatch> | null>(null)

  const [record, setRecord] =
    useState<RecordCatch | null>(null)

  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)


  useEffect(() => {

    let active = true

    Promise.all([
      getLocationCatches(locationId, {
        page,
        per_page: 8,
      }),

      getRecordCatches({
        location_id: locationId,
        limit: 1,
      }),
    ])
      .then(([catchData, recordData]) => {

        if (!active) return

        setResult(catchData)
        setRecord(recordData[0] ?? null)
        setError(null)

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

  }, [locationId, page])


  function changePage(value: number) {
    setLoading(true)
    setPage(value)
  }


  if (loading) {
    return <LoadingState label="Loading location catches…" />
  }

  if (error !== null) {
    return <ErrorState error={error} />
  }


  return (
    <section>

      {record && (

        <article className="catch-form">

          <p className="catch-muted">
            Location record
          </p>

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
            Caught by {record.angler.first_name}
            {' '}
            {record.angler.last_name}
          </p>

        </article>

      )}

      <h2>All catches ({result?.meta.total ?? 0})</h2>

      {result?.data.length === 0 ? (
        <EmptyState
          title="No catches at this location"
        />
      ) : (

        <div className="catch-grid">

          {result?.data.map((catchRecord) => (

            <article
              className="catch-card"
              key={catchRecord.catch_id}
            >

              {catchRecord.image_url && (
                <img
                  className="catch-card__image"
                  src={catchRecord.image_url}
                  alt={catchRecord.fish_species.name}
                />
              )}

              <div className="catch-card__body">

                <h2>{catchRecord.fish_species.name}</h2>

                <div className="catch-card__stats">
                  <strong>{catchRecord.weight_kg} kg</strong>

                  <span>
                    {catchRecord.length_cm === null
                      ? '—'
                      : `${catchRecord.length_cm} cm`}
                  </span>
                </div>

                <p>
                  {catchRecord.angler.first_name}
                  {' '}
                  {catchRecord.angler.last_name}
                </p>

                <p className="catch-muted">
                  {new Date(
                    catchRecord.caught_at,
                  ).toLocaleString()}
                </p>

              </div>

            </article>

          ))}

        </div>
      )}

      {result && result.meta.pages > 1 && (

        <div className="catch-pagination">

          <button
            className="catch-button"
            disabled={page <= 1}
            onClick={() => changePage(page - 1)}
          >
            Previous
          </button>

          <span>
            Page {page} of {result.meta.pages}
          </span>

          <button
            className="catch-button"
            disabled={page >= result.meta.pages}
            onClick={() => changePage(page + 1)}
          >
            Next
          </button>

        </div>

      )}

    </section>
  )
}