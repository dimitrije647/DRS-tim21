import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import { LoadingState } from '../../../components/LoadingState'
import { ErrorState } from '../../../components/ErrorState'
import { EmptyState } from '../../../components/EmptyState'

import type { CatchRecord } from '../../../types/catch'
import type { PaginatedResponse } from '../../../types/api'

import type {
  FishingLocation,
  FishSpecies,
} from '../../../types/location'

import {
  deleteCatch,
  getCatches,
  getLocationOptions,
  getFishSpecies,
  type CatchFilters,
} from '../api'

import { CatchForm } from '../components/CatchForm'
import '../catches.css'

type Sort = NonNullable<CatchFilters['sort']>

export function CatchDiaryPage() {
  const [result, setResult] =
    useState<PaginatedResponse<CatchRecord> | null>(null)

  const [locations, setLocations] =
    useState<FishingLocation[]>([])

  const [species, setSpecies] =
    useState<FishSpecies[]>([])

  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<Sort>('-caught_at')
  const [revision, setRevision] = useState(0)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [actionError, setActionError] = useState<unknown>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] =
    useState<CatchRecord | undefined>()

  const [deleting, setDeleting] =
    useState<number | null>(null)

  useEffect(() => {
    let active = true

    Promise.all([
      getCatches({ page, per_page: 8, sort }),
      getLocationOptions(),
      getFishSpecies(),
    ])
      .then(([catches, locationData, speciesData]) => {
        if (!active) return

        setResult(catches)
        setLocations(locationData)
        setSpecies(speciesData)
        setError(null)
      })
      .catch((error: unknown) => {
        if (active) {
          setError(error)
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [page, sort, revision])

  function refresh() {
    setError(null)
    setLoading(true)
    setRevision((previous) => previous + 1)
  }

  function changePage(value: number) {
    setLoading(true)
    setPage(value)
  }

  function openCreateForm() {
    setEditing(undefined)
    setFormOpen(true)
  }

  function openEditForm(catchRecord: CatchRecord) {
    setEditing(catchRecord)
    setFormOpen(true)
  }

  function handleSaved() {
    setFormOpen(false)
    setEditing(undefined)
    refresh()
  }

  async function handleDelete(catchRecord: CatchRecord) {
    const confirmed = window.confirm(
      `Delete your ${catchRecord.fish_species.name} catch?`,
    )

    if (!confirmed) return

    setDeleting(catchRecord.id)
    setActionError(null)

    try {
      await deleteCatch(catchRecord.id)

      if (result?.data.length === 1 && page > 1) {
        changePage(page - 1)
      } else {
        refresh()
      }
    } catch (error) {
      setActionError(error)
    } finally {
      setDeleting(null)
    }
  }

  return (
    <main className="page catch-page">

      <nav className="catch-nav">
        <Link className="catch-link" to="/">
          ← Home
        </Link>

        <Link className="catch-link" to="/catches/records">
          Record catches
        </Link>

        <Link className="catch-link" to="/catches/locations">
          Location catches
        </Link>
      </nav>

      <header className="catch-page__header">
        <div>
          <h1 className="page__title">My Catch Diary</h1>

          <p className="page__subtitle">
            Record and manage your fishing catches.
          </p>
        </div>

        <button
          className="catch-button catch-button--primary"
          onClick={openCreateForm}
          disabled={loading || error !== null}
        >
          + Add catch
        </button>
      </header>

      {formOpen && (
        <CatchForm
          key={editing?.id ?? 'new'}
          locations={locations}
          species={species}
          initialCatch={editing}
          onSaved={handleSaved}
          onCancel={() => setFormOpen(false)}
        />
      )}

      <section className="catch-toolbar">
        <div>
          <strong>{result?.meta.total ?? 0}</strong>
          {' '}total catches
        </div>

        <label>
          Sort by

          <select
            value={sort}
            onChange={(event) => {
              setLoading(true)
              setPage(1)
              setSort(event.target.value as Sort)
            }}
          >
            <option value="-caught_at">Newest first</option>
            <option value="caught_at">Oldest first</option>
            <option value="-weight_kg">Heaviest first</option>
            <option value="weight_kg">Lightest first</option>
          </select>
        </label>
      </section>

      {actionError !== null && (
        <ErrorState error={actionError} />
      )}

      {loading ? (
        <LoadingState label="Loading catches…" />

      ) : error !== null ? (
        <ErrorState
          error={error}
          onRetry={refresh}
        />

      ) : result?.data.length === 0 ? (
        <EmptyState
          title="No catches yet"
          description="Record your first catch to start your diary."
        />

      ) : (
        <section className="catch-grid">
          {result?.data.map((catchRecord) => (
            <article className="catch-card" key={catchRecord.id}>

              {catchRecord.image_url && (
                <img
                  className="catch-card__image"
                  src={catchRecord.image_url}
                  alt={catchRecord.fish_species.name}
                />
              )}

              <div className="catch-card__body">
                <h2>{catchRecord.fish_species.name}</h2>

                <p className="catch-muted">
                  {catchRecord.location?.name ?? 'No location'}
                </p>

                <div className="catch-card__stats">
                  <strong>{catchRecord.weight_kg} kg</strong>

                  <span>
                    {catchRecord.length_cm !== null
                      ? `${catchRecord.length_cm} cm`
                      : '—'}
                  </span>
                </div>

                <p className="catch-muted">
                  {new Date(
                    catchRecord.caught_at,
                  ).toLocaleString()}
                </p>

                {catchRecord.notes && (
                  <p className="catch-notes">
                    {catchRecord.notes}
                  </p>
                )}

                <div className="catch-actions">
                  <button
                    className="catch-button"
                    onClick={() => openEditForm(catchRecord)}
                    disabled={deleting === catchRecord.id}
                  >
                    Edit
                  </button>

                  <button
                    className="catch-button catch-button--danger"
                    onClick={() => handleDelete(catchRecord)}
                    disabled={deleting !== null}
                  >
                    {deleting === catchRecord.id
                      ? 'Deleting…'
                      : 'Delete'}
                  </button>
                </div>
              </div>
            </article>
          ))}
        </section>
      )}

      {!loading && error === null && result && (
        <div className="catch-pagination">
          <button
            className="catch-button"
            disabled={page <= 1}
            onClick={() => changePage(page - 1)}
          >
            Previous
          </button>

          <span>
            Page {page} of {Math.max(1, result.meta.pages)}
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

    </main>
  )
}