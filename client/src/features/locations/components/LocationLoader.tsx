import { useEffect, useState, type ReactNode } from 'react'
import { EmptyState } from '../../../components/EmptyState'
import { ErrorState } from '../../../components/ErrorState'
import { LoadingState } from '../../../components/LoadingState'
import { ApiRequestError } from '../../../services/apiClient'
import type { FishingLocation } from '../../../types/location'
import { getLocation } from '../api'

type DetailsState =
  | { id: number; status: 'loading' }
  | { id: number; status: 'success'; location: FishingLocation }
  | { id: number; status: 'error'; error: unknown }

interface Props {
  id: number | null
  children: (location: FishingLocation) => ReactNode
}

export function LocationLoader({ id, children }: Props) {
  const [retry, setRetry] = useState(0)
  const [state, setState] = useState<DetailsState>({ id: 0, status: 'loading' })

  useEffect(() => {
    if (id === null) return

    const controller = new AbortController()
    getLocation(id, controller.signal)
      .then((location) => {
        if (!controller.signal.aborted) setState({ id, status: 'success', location })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ id, status: 'error', error })
      })

    return () => controller.abort()
  }, [id, retry])

  function retryRequest() {
    if (id === null) return
    setState({ id, status: 'loading' })
    setRetry((value) => value + 1)
  }

  const currentState = id !== null && state.id === id ? state : null
  const notFound = currentState?.status === 'error'
    && currentState.error instanceof ApiRequestError
    && currentState.error.status === 404

  if (id === null) return <EmptyState title="Invalid location ID" description="The location ID must be a positive whole number." />
  if (!currentState || currentState.status === 'loading') return <LoadingState label="Loading location details…" />
  if (notFound) return <EmptyState title="Location not found" description="This location may have been removed or the address may be incorrect." />
  if (currentState.status === 'error') {
    if (currentState.error instanceof ApiRequestError && [401, 403].includes(currentState.error.status ?? 0))
      return <EmptyState title="Access denied" description="Check your session and permissions." />
    return <ErrorState error={currentState.error} title="Could not load location details" onRetry={retryRequest} />
  }
  return children(currentState.location)
}
