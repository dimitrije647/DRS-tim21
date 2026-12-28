import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { apiClient } from '../../services/apiClient'
import type { APIResponse } from '../../types/api'
import { DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES, type FishingLocation } from '../../types/location'
import { USER_ROLES, type AuthorProfile } from '../../types/user'

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

const text = (value: unknown) => typeof value === 'string'
const nullableText = (value: unknown) => value === null || text(value)
const id = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value) && value > 0
const oneOf = (choices: readonly string[], value: unknown) => text(value) && choices.includes(value)

function identity(value: unknown) {
  return object(value) && id(value.id) && text(value.first_name) && text(value.last_name)
    && oneOf(USER_ROLES, value.role) && nullableText(value.profile_image_url)
}

function species(value: unknown) {
  return object(value) && id(value.id) && text(value.name) && nullableText(value.scientific_name)
}

function validLocation(item: FishingLocation) {
  return text(item.name) && identity(item.author) && nullableText(item.image_url)
    && nullableText(item.description) && nullableText(item.equipment_and_bait)
    && nullableText(item.fishing_technique) && text(item.updated_at)
    && Number.isFinite(item.latitude) && Number.isFinite(item.longitude)
    && Number.isFinite(item.recommended_duration_hours) && Number.isInteger(item.recommended_anglers)
    && oneOf(WATER_TYPES, item.water_type) && oneOf(DIFFICULTIES, item.difficulty)
    && oneOf(SEASONS, item.recommended_season) && oneOf(TIMES_OF_DAY, item.recommended_time_of_day)
    && Array.isArray(item.fish_species) && item.fish_species.every(species)
    && Array.isArray(item.tags) && item.tags.every(text)
}

function validAuthor(item: AuthorProfile) {
  if (!identity(item) || !id(item.location_count) || !['AUTHOR', 'ADMIN'].includes(item.role)) return false
  const record = item.largest_catch
  if (record === null) return true
  if (!object(record)) return false
  const place = record.location
  return id(record.catch_id) && identity(record.angler) && species(record.fish_species)
    && Number.isFinite(record.weight_kg) && (record.length_cm === null || Number.isFinite(record.length_cm))
    && text(record.caught_at) && (place === null || (object(place) && id(place.id) && text(place.name)
      && Number.isFinite(place.latitude) && Number.isFinite(place.longitude)))
}

async function ranking<T extends FishingLocation | AuthorProfile>(
  path: string, limit: number, signal: AbortSignal | undefined, valid: (item: T) => boolean,
): Promise<T[]> {
  const { data: body } = await apiClient.get<APIResponse<T[]>>(path, { params: { limit }, signal })
  const seen = new Set<number>()
  const invalid = new Error('The server returned invalid ranking data.')
  if (!object(body) || !Array.isArray(body.data)) throw invalid
  for (const item of body.data) {
    if (!object(item) || !id(item.id) || seen.has(item.id) || !text(item.created_at)
      || !Number.isSafeInteger(item.rating_count) || item.rating_count < 0
      || !(item.average_rating === null || (Number.isFinite(item.average_rating)
        && item.average_rating >= 1 && item.average_rating <= 5))
      || !valid(item)) throw invalid
    seen.add(item.id)
  }
  return body.data
}

export function getPopularLocations(limit = 10, signal?: AbortSignal): Promise<FishingLocation[]> {
  return ranking('/locations/popular', limit, signal, validLocation)
}

export function getTopAuthors(limit = 10, signal?: AbortSignal): Promise<AuthorProfile[]> {
  return ranking('/authors/top', limit, signal, validAuthor)
}

// Each section owns its last successful response, including an empty array.
export function useRanking<T>(
  load: (limit: number, signal: AbortSignal) => Promise<T[]>, refresh: number, successId = 0,
) {
  const [retry, setRetry] = useState(0)
  const request = [refresh, successId, retry].join(':')
  const [result, setResult] = useState<{ request: string; items?: T[]; error?: unknown }>()
  const heading = useRef<HTMLHeadingElement>(null)
  const focused = useRef<Element | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    load(10, controller.signal).then(items => {
      if (controller.signal.aborted) return
      const active = document.activeElement
      focused.current = heading.current?.closest('section')?.contains(active) ? active : null
      setResult({ request, items })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult(previous => ({ request, items: previous?.items, error }))
    })
    return () => controller.abort()
  }, [load, request])

  useLayoutEffect(() => {
    const active = focused.current
    focused.current = null
    if (active && !active.isConnected && document.activeElement === document.body) heading.current?.focus()
  }, [result])

  const pending = result?.request !== request
  return {
    heading, items: result?.items, pending, error: pending ? undefined : result?.error,
    retry: () => { heading.current?.focus(); setRetry(n => n + 1) },
  }
}
