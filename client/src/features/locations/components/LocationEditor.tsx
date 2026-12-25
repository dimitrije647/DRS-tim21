import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { EmptyState } from '../../../components/EmptyState'
import { ErrorState } from '../../../components/ErrorState'
import { LoadingState } from '../../../components/LoadingState'
import { ApiRequestError } from '../../../services/apiClient'
import type { FishingLocation, FishingLocationInput, FishSpecies } from '../../../types/location'
import { createLocation, getFishSpecies, updateLocation } from '../api'
import { LocationForm } from './LocationForm'
import { changedFields, toLocationDraft } from '../locationForm'

interface Props {
  isCurrent: () => boolean
  location?: FishingLocation
}

export function LocationEditor({ isCurrent, location }: Props) {
  const navigate = useNavigate()
  const active = useRef(false)
  const [attempt, setAttempt] = useState(0)
  const [species, setSpecies] = useState<FishSpecies[]>()
  const [failure, setFailure] = useState<unknown>()
  const [denied, setDenied] = useState('')

  useLayoutEffect(() => {
    active.current = true
    return () => { active.current = false }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    getFishSpecies(controller.signal).then(
      data => { if (!controller.signal.aborted) setSpecies(data) },
      error => { if (!controller.signal.aborted) setFailure(error) },
    )
    return () => controller.abort()
  }, [attempt])

  async function submit(input: FishingLocationInput) {
    if (!isCurrent()) return
    try {
      const saved = location
        ? await updateLocation(location.id, changedFields(input, location))
        : await createLocation(input)
      if (active.current && isCurrent()) navigate(`/locations/${saved.id}`, { replace: true })
    } catch (error) {
      if (!active.current || !isCurrent()) return
      if (error instanceof ApiRequestError && error.status === 401)
        setDenied('Your session is no longer valid. Sign in again to save changes.')
      else if (error instanceof ApiRequestError && error.status === 403)
        setDenied('Your account does not have permission to save this location.')
      else if (error instanceof ApiRequestError && error.status === 404)
        setDenied('This location no longer exists.')
      else throw error
    }
  }

  if (denied) return <p role="alert">{denied}</p>
  if (failure) return <ErrorState error={failure} title="Could not load fish species" onRetry={() => {
    setFailure(undefined)
    setAttempt(value => value + 1)
  }} />
  if (!species) return <LoadingState label="Loading fish species…" />
  if (!species.length) return <EmptyState title="No fish species available" description="A location needs at least one species. Try again later." />
  return (
    <LocationForm
      species={species}
      initialValues={location && toLocationDraft(location)}
      cancelTo={location ? `/locations/${location.id}` : '/locations'}
      onSubmit={submit}
      submitLabel={location ? 'Save changes' : 'Create location'}
    />
  )
}
