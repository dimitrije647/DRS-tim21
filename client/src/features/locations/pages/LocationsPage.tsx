import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { EmptyState } from '../../../components/EmptyState'
import { ErrorState } from '../../../components/ErrorState'
import { LoadingState } from '../../../components/LoadingState'
import type { PaginatedResponse } from '../../../types/api'
import type { FishingLocation, FishSpecies, WaterType, Difficulty } from '../../../types/location'
import { DIFFICULTIES, WATER_TYPES } from '../../../types/location'
import { LocationImage } from '../components/LocationImage'
import { RatingSummary } from '../../interactions/RatingSummary'
import { useLocationAccess } from '../hooks/useLocationAccess'
import { getFishSpecies, getLocations, type LocationFilters, type LocationSort } from '../api'
import '../locations.css'

interface FilterValues {
  q: string
  water_type: string
  difficulty: string
  fish_species_id: string
  author_id: string
  tag: string
}

const emptyFilters: FilterValues = {
  q: '',
  water_type: '',
  difficulty: '',
  fish_species_id: '',
  author_id: '',
  tag: '',
}

const SORT_OPTIONS: { value: LocationSort; label: string }[] = [
  { value: '-created_at', label: 'Newest first' },
  { value: 'created_at', label: 'Oldest first' },
  { value: 'name', label: 'Name: A to Z' },
  { value: '-name', label: 'Name: Z to A' },
]

function LocationCard({ location }: { location: FishingLocation }) {
  const authorName = `${location.author.first_name} ${location.author.last_name}`.trim()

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
          <h2>{location.name}</h2>
          <span className="location-card__difficulty">{location.difficulty}</span>
        </div>
        <p className="location-card__meta">
          {location.water_type} · by {authorName || 'Unknown author'}
        </p>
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

export function LocationsPage() {
  const access = useLocationAccess()
  const [draft, setDraft] = useState<FilterValues>(emptyFilters)
  const [filters, setFilters] = useState<FilterValues>(emptyFilters)
  const [sort, setSort] = useState<LocationSort>('-created_at')
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState<PaginatedResponse<FishingLocation> | null>(null)
  const [species, setSpecies] = useState<FishSpecies[]>([])
  const [speciesError, setSpeciesError] = useState<unknown>(null)
  const [speciesRevision, setSpeciesRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [authorError, setAuthorError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    getFishSpecies(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return
        setSpecies(data)
        setSpeciesError(null)
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) setSpeciesError(requestError)
      })
    return () => controller.abort()
  }, [speciesRevision])

  useEffect(() => {
    const controller = new AbortController()
    const params: LocationFilters = {
      page,
      per_page: 12,
      sort,
      ...(filters.q.trim() ? { q: filters.q.trim() } : {}),
      ...(filters.water_type ? { water_type: filters.water_type } : {}),
      ...(filters.difficulty ? { difficulty: filters.difficulty } : {}),
      ...(filters.fish_species_id ? { fish_species_id: Number(filters.fish_species_id) } : {}),
      ...(filters.author_id ? { author_id: Number(filters.author_id) } : {}),
      ...(filters.tag.trim() ? { tag: filters.tag.trim() } : {}),
    }

    getLocations(params, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return
        if (data.meta.pages === 0 && page !== 1) {
          setLoading(true)
          setPage(1)
          return
        }
        if (data.meta.pages > 0 && page > data.meta.pages) {
          setLoading(true)
          setPage(data.meta.pages)
          return
        }
        setResult(data)
        setError(null)
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) setError(requestError)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [filters, page, revision, sort])

  function submitFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const authorId = draft.author_id.trim()
    if (authorId && (!/^\d+$/.test(authorId) || Number(authorId) < 1 || Number(authorId) > 2_147_483_647)) {
      setAuthorError('Enter a positive author ID no greater than 2,147,483,647.')
      return
    }
    setAuthorError('')
    setLoading(true)
    setPage(1)
    setFilters({ ...draft, q: draft.q.trim(), tag: draft.tag.trim() })
  }

  function clearFilters() {
    setLoading(true)
    setDraft(emptyFilters)
    setFilters(emptyFilters)
    setAuthorError('')
    setPage(1)
    setRevision((value) => value + 1)
  }

  function changeSort(value: LocationSort) {
    setLoading(true)
    setSort(value)
    setPage(1)
  }

  return (
    <main className="page locations-page">
      <nav className="locations-nav" aria-label="Main navigation">
        <Link to="/">Home</Link>
      </nav>

      <header className="locations-header">
        <p className="page__eyebrow">Explore the waters</p>
        <h1 className="page__title">Fishing locations</h1>
        <p className="page__subtitle">Find a place for your next fishing trip.</p>
        {access.canCreate && (
          <Link className="location-create-action" to="/locations/create">Create Location</Link>
        )}
      </header>

      <form className="location-filters" onSubmit={submitFilters}>
        <div className="location-filters__grid">
          <label className="location-filters__search">
            Search locations
            <input
              type="search"
              value={draft.q}
              onChange={(event) => setDraft({ ...draft, q: event.target.value })}
              placeholder="Name or description"
            />
          </label>
          <label>
            Water type
            <select value={draft.water_type} onChange={(event) => setDraft({ ...draft, water_type: event.target.value as WaterType | '' })}>
              <option value="">All water types</option>
              {WATER_TYPES.map((waterType) => <option key={waterType} value={waterType}>{waterType}</option>)}
            </select>
          </label>
          <label>
            Difficulty
            <select value={draft.difficulty} onChange={(event) => setDraft({ ...draft, difficulty: event.target.value as Difficulty | '' })}>
              <option value="">All difficulties</option>
              {DIFFICULTIES.map((difficulty) => <option key={difficulty} value={difficulty}>{difficulty}</option>)}
            </select>
          </label>
          <label>
            Fish species
            <select value={draft.fish_species_id} onChange={(event) => setDraft({ ...draft, fish_species_id: event.target.value })} disabled={speciesError !== null && species.length === 0}>
              <option value="">All species</option>
              {species.map((fish) => <option key={fish.id} value={fish.id}>{fish.name}</option>)}
            </select>
          </label>
          <label>
            Author ID (optional)
            <input
              type="text"
              inputMode="numeric"
              pattern="[0-9]*"
              value={draft.author_id}
              onChange={(event) => setDraft({ ...draft, author_id: event.target.value })}
              aria-describedby={authorError ? 'author-filter-error' : undefined}
            />
          </label>
          <label>
            Tag
            <input type="text" value={draft.tag} onChange={(event) => setDraft({ ...draft, tag: event.target.value })} placeholder="e.g. boat access" />
          </label>
        </div>
        {authorError && <p className="location-filters__error" id="author-filter-error" role="alert">{authorError}</p>}
        {speciesError !== null && (
          <div className="location-filters__species-error">
            <ErrorState error={speciesError} title="Could not load fish species" onRetry={() => setSpeciesRevision((value) => value + 1)} />
          </div>
        )}
        <div className="location-filters__actions">
          <button className="location-button location-button--primary" type="submit">Apply filters</button>
          <button className="location-button" type="button" onClick={clearFilters}>Clear filters</button>
        </div>
      </form>

      <section className="locations-results" aria-label="Fishing locations" aria-live="polite">
        <div className="locations-results__toolbar">
          <p>{result ? `${result.meta.total} ${result.meta.total === 1 ? 'location' : 'locations'} found` : 'Browse locations'}</p>
          <label>
            Sort by
            <select value={sort} onChange={(event) => changeSort(event.target.value as LocationSort)}>
              {SORT_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          </label>
        </div>

        {loading ? (
          <LoadingState label="Loading fishing locations…" />
        ) : error !== null ? (
          <ErrorState error={error} title="Could not load fishing locations" onRetry={() => { setLoading(true); setRevision((value) => value + 1) }} />
        ) : !result || result.data.length === 0 ? (
          <EmptyState title="No fishing locations found" description="Try changing your search or clearing some filters." />
        ) : (
          <>
            <div className="locations-grid">
              {result.data.map((location) => <LocationCard key={location.id} location={location} />)}
            </div>
            {result.meta.pages > 1 && (
              <nav className="locations-pagination" aria-label="Location result pages">
                <button type="button" className="location-button" disabled={page <= 1 || loading} onClick={() => { setLoading(true); setPage((value) => Math.max(1, value - 1)) }}>Previous</button>
                <span aria-live="polite">Page {result.meta.page} of {result.meta.pages}</span>
                <button type="button" className="location-button" disabled={page >= result.meta.pages || loading} onClick={() => { setLoading(true); setPage((value) => Math.min(result.meta.pages, value + 1)) }}>Next</button>
              </nav>
            )}
          </>
        )}
      </section>
    </main>
  )
}
