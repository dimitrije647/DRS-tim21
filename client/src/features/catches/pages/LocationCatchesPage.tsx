import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import type {
  FishingLocation,
} from '../../../types/location'

import { getLocationOptions } from '../api'
import { LocationCatches } from '../components/LocationCatches'

import { LoadingState } from '../../../components/LoadingState'
import { ErrorState } from '../../../components/ErrorState'

import '../catches.css'


export function LocationCatchesPage() {

  const { locationId } = useParams()

  const navigate = useNavigate()

  const [locations, setLocations] =
    useState<FishingLocation[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)


  useEffect(() => {

    let active = true

    getLocationOptions()
      .then((data) => {
        if (active) setLocations(data)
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


  const selected = locations.find(
    (location) => String(location.id) === locationId,
  )


  return (
    <main className="page catch-page">

      <nav className="catch-nav">

        <Link className="catch-link" to="/">
          Home
        </Link>

        <Link className="catch-link" to="/catches">
          My diary
        </Link>

        <Link className="catch-link" to="/catches/records">
          Record catches
        </Link>

      </nav>

      <header className="catch-page__header">

        <div>
          <h1 className="page__title">
            Location Catches
          </h1>

          <p className="page__subtitle">
            Discover catches recorded at fishing locations.
          </p>
        </div>

      </header>


      {loading ? (
        <LoadingState />

      ) : error !== null ? (
        <ErrorState error={error} />

      ) : (

        <>

          <section className="catch-toolbar">

            <label>
              Fishing location

              <select
                value={selected?.id ?? ''}
                onChange={(event) => {

                  const value = event.target.value

                  navigate(
                    value
                      ? `/catches/locations/${value}`
                      : '/catches/locations',
                  )

                }}
              >

                <option value="">
                  Select location
                </option>

                {locations.map((location) => (

                  <option
                    key={location.id}
                    value={location.id}
                  >
                    {location.name}
                  </option>

                ))}

              </select>
            </label>

          </section>

          {selected ? (

            <LocationCatches
              key={selected.id}
              locationId={selected.id}
            />

          ) : locationId ? (

            <p className="catch-error">
              Fishing location not found.
            </p>

          ) : (

            <p className="catch-muted">
              Select a location to see its catches.
            </p>

          )}

        </>

      )}

    </main>
  )
}