import { DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES, type FishingLocation } from '../types/location'
import { USER_ROLES, type AuthorProfile } from '../types/user'
import { stripWhitespace } from './imageUrl'

export function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

const text = (value: unknown) => typeof value === 'string'
const locationName = (value: unknown) => text(value) && stripWhitespace(value).length > 0

const dateTime = /^(?!0000)\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/

export function timestamp(value: unknown) {
  if (!text(value) || !dateTime.test(value) || !Number.isFinite(Date.parse(value))) return false
  // Check the local calendar date independently of the timestamp's UTC offset.
  const date = value.slice(0, 10)
  return new Date(date).toISOString().slice(0, 10) === date
}
const positive = (value: unknown) => typeof value === 'number' && Number.isFinite(value) && value > 0
const coordinate = (value: unknown, max: number) => typeof value === 'number' && Math.abs(value) <= max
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

const count = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0

function ratedItem(item: unknown): item is Record<string, unknown> {
  if (!object(item) || !id(item.id) || !timestamp(item.created_at) || !count(item.rating_count)) return false
  const average = item.average_rating
  return item.rating_count === 0
    ? average === null
    : typeof average === 'number' && Number.isFinite(average) && average >= 1 && average <= 5
}

export function validLocation(item: unknown): item is FishingLocation {
  return ratedItem(item) && locationName(item.name) && identity(item.author) && nullableText(item.image_url)
    && nullableText(item.description) && nullableText(item.equipment_and_bait)
    && nullableText(item.fishing_technique) && timestamp(item.updated_at)
    && coordinate(item.latitude, 90) && coordinate(item.longitude, 180)
    && positive(item.recommended_duration_hours) && id(item.recommended_anglers)
    && oneOf(WATER_TYPES, item.water_type) && oneOf(DIFFICULTIES, item.difficulty)
    && oneOf(SEASONS, item.recommended_season) && oneOf(TIMES_OF_DAY, item.recommended_time_of_day)
    && Array.isArray(item.fish_species) && item.fish_species.every(species)
    && Array.isArray(item.tags) && item.tags.every(text)
}

export function validAuthor(item: unknown): item is AuthorProfile {
  if (!ratedItem(item) || !identity(item) || !count(item.location_count)
    || !oneOf(['AUTHOR', 'ADMIN'], item.role)) return false
  const record = item.largest_catch
  if (record === null) return true
  if (!object(record)) return false
  const place = record.location
  return id(record.catch_id) && identity(record.angler) && species(record.fish_species)
    && positive(record.weight_kg) && (record.length_cm === null || positive(record.length_cm))
    && timestamp(record.caught_at) && (place === null || (object(place) && id(place.id) && locationName(place.name)
      && coordinate(place.latitude, 90) && coordinate(place.longitude, 180)))
}

export function validList<T extends { id: number }>(
  items: unknown, valid: (item: unknown) => item is T,
): items is T[] {
  if (!Array.isArray(items)) return false
  const seen = new Set<number>()
  for (const item of items) {
    if (!valid(item) || seen.has(item.id)) return false
    seen.add(item.id)
  }
  return true
}
