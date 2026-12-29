import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { apiClient } from '../../services/apiClient'
import type { FishingLocation } from '../../types/location'
import type { AuthorProfile } from '../../types/user'
import { object, validAuthor, validList, validLocation } from '../../utils/publicResponses'

async function ranking<T extends FishingLocation | AuthorProfile>(
  path: string, limit: number, signal: AbortSignal | undefined, valid: (item: unknown) => item is T,
): Promise<T[]> {
  const { data: body } = await apiClient.get<unknown>(path, { params: { limit }, signal })
  if (!object(body) || !validList(body.data, valid)) throw new Error('The server returned invalid ranking data.')
  return body.data
}

export function getPopularLocations(limit = 10, signal?: AbortSignal): Promise<FishingLocation[]> {
  return ranking('/locations/popular', limit, signal, validLocation)
}

export function getTopAuthors(limit = 10, signal?: AbortSignal): Promise<AuthorProfile[]> {
  return ranking('/authors/top', limit, signal,
    (item): item is AuthorProfile => validAuthor(item) && item.location_count > 0)
}

// Each section owns its last successful response, including an empty array.
export function useRanking<T>(
  load: (limit: number, signal: AbortSignal) => Promise<T[]>, refresh: number, successId = 0,
) {
  const [retry, setRetry] = useState(0)
  const request = [refresh, successId, retry].join(':')
  const [result, setResult] = useState<{ request: string; refresh: number; items?: T[]; error?: unknown }>()
  const heading = useRef<HTMLHeadingElement>(null)
  const focused = useRef<Element | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    load(10, controller.signal).then(items => {
      if (controller.signal.aborted) return
      const active = document.activeElement
      focused.current = heading.current?.closest('section')?.contains(active) ? active : null
      setResult({ request, refresh, items })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult(previous => ({ request, refresh, items: previous?.items, error }))
    })
    return () => controller.abort()
  }, [load, request, refresh])

  useLayoutEffect(() => {
    const active = focused.current
    focused.current = null
    if (active && !active.isConnected && document.activeElement === document.body) heading.current?.focus()
  }, [result])

  const pending = result?.request !== request
  return {
    heading, items: result?.items, settledRefresh: result?.refresh, pending, error: pending ? undefined : result?.error,
    retry: () => { heading.current?.focus(); setRetry(n => n + 1) },
  }
}
