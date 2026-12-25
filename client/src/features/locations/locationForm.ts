import {
  DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES,
  type FishingLocation, type FishingLocationInput, type FishSpecies,
} from '../../types/location'
import type { ValidationErrorDetails } from '../../types/api'

export type LocationDraft = {
  [K in keyof FishingLocationInput]-?: K extends 'fish_species_ids' ? number[] : string
}

export const emptyLocation: LocationDraft = {
  name: '', description: '', latitude: '', longitude: '', water_type: '',
  fish_species_ids: [], recommended_season: '', recommended_time_of_day: '',
  recommended_duration_hours: '', difficulty: '', recommended_anglers: '',
  equipment_and_bait: '', fishing_technique: '', image_url: '', tags: '',
}

export function toLocationDraft(location: FishingLocation): LocationDraft {
  return {
    name: location.name,
    description: location.description ?? '',
    latitude: String(location.latitude),
    longitude: String(location.longitude),
    water_type: location.water_type,
    fish_species_ids: location.fish_species.map(item => item.id),
    recommended_season: location.recommended_season,
    recommended_time_of_day: location.recommended_time_of_day,
    recommended_duration_hours: String(location.recommended_duration_hours),
    difficulty: location.difficulty,
    recommended_anglers: String(location.recommended_anglers),
    equipment_and_bait: location.equipment_and_bait ?? '',
    fishing_technique: location.fishing_technique ?? '',
    image_url: location.image_url ?? '',
    tags: location.tags.join('\n'),
  }
}

// Compare only the validated writable keys. Omitted fields stay untouched on PATCH.
export function changedFields(input: FishingLocationInput, location: FishingLocation) {
  const { fish_species_ids, tags, ...fields } = input
  const changes: Partial<FishingLocationInput> = Object.fromEntries(
    Object.entries(fields).filter(([key, value]) => location[key as keyof typeof fields] !== value),
  )
  const original = new Set(location.fish_species.map(item => item.id))
  if (original.size !== fish_species_ids.length || fish_species_ids.some(id => !original.has(id)))
    changes.fish_species_ids = fish_species_ids
  if (tags && (tags.length !== location.tags.length || tags.some((tag, i) => tag !== location.tags[i])))
    changes.tags = tags
  return changes
}

export function validateLocation(draft: LocationDraft, species: FishSpecies[], initial?: LocationDraft):
  { errors: ValidationErrorDetails } | { input: FishingLocationInput } {
  const errors: ValidationErrorDetails = {}
  const invalidText = (text: string) => text.includes('\0') || /[\uD800-\uDFFF]/u.test(text)

  function text(field: Exclude<keyof LocationDraft, 'fish_species_ids'>, limit?: number) {
    const value = draft[field].trim()
    if (invalidText(value)) errors[field] = ['Enter valid text without null characters.']
    else if (limit && [...value].length > limit) errors[field] = [`Use at most ${limit} characters.`]
    return value
  }

  function choice<T extends string>(field: keyof LocationDraft, options: readonly T[]) {
    const selected = options.find(option => option === draft[field])
    if (!selected) errors[field] = ['Select an option.']
    return selected
  }

  function number(field: 'latitude' | 'longitude' | 'recommended_duration_hours' | 'recommended_anglers',
                  min: number, max: number, scale: number) {
    const raw = draft[field].trim()
    const value = Number(raw)
    // Check decimal digits before conversion can hide excess precision.
    const fraction = raw.split('.')[1]?.replace(/0+$/, '') ?? ''
    if (!raw) errors[field] = ['This field is required.']
    else if (!/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(raw) || !Number.isFinite(value))
      errors[field] = ['Enter a decimal number.']
    else if (fraction.length > scale)
      errors[field] = [scale ? `Use at most ${scale} decimal place${scale === 1 ? '' : 's'}.` : 'Enter a whole number.']
    else if (value < min || value > max) errors[field] = [`Enter a value between ${min} and ${max}.`]
    return value
  }

  const name = text('name', 120)
  if (!name) errors.name = ['Enter a location name.']
  const water_type = choice('water_type', WATER_TYPES)
  const recommended_season = choice('recommended_season', SEASONS)
  const recommended_time_of_day = choice('recommended_time_of_day', TIMES_OF_DAY)
  const difficulty = choice('difficulty', DIFFICULTIES)
  const latitude = number('latitude', -90, 90, 6)
  const longitude = number('longitude', -180, 180, 6)
  const recommended_duration_hours = number('recommended_duration_hours', 0.1, 720, 1)
  const recommended_anglers = number('recommended_anglers', 1, 50, 0)
  const description = text('description') || null
  const equipment_and_bait = text('equipment_and_bait') || null
  const fishing_technique = text('fishing_technique', 200) || null
  const image_url = text('image_url', 500) || null
  // UI restriction only. The engine stores arbitrary valid text up to 500 characters.
  if (image_url && image_url !== initial?.image_url && !errors.image_url) {
    if (!URL.canParse(image_url) || !['http:', 'https:'].includes(new URL(image_url).protocol))
      errors.image_url = ['Enter a valid HTTP or HTTPS image URL.']
  }

  const fish_species_ids = [...new Set(draft.fish_species_ids)]
  const available = new Set(species.map(item => item.id))
  if (!fish_species_ids.length || fish_species_ids.some(id =>
    !Number.isInteger(id) || id < 1 || id > 2147483647 || !available.has(id)))
    errors.fish_species_ids = ['Select at least one available species.']

  // Preserve raw lines for the engine's count and length checks before normalization.
  const tags = draft.tags ? draft.tags.split(/\r?\n/) : []
  if (tags.length > 10) errors.tags = ['Enter at most 10 tags, including blank lines.']
  else if (tags.some(tag => invalidText(tag) || [...tag].length > 40 ||
    [...tag.trim().replace(/\s+/g, ' ').toLowerCase()].length > 40))
    errors.tags = ['Each tag must be valid text of at most 40 characters.']

  if (!water_type || !recommended_season || !recommended_time_of_day || !difficulty ||
      Object.keys(errors).length) return { errors }

  return { input: {
    name, description, latitude, longitude, water_type, fish_species_ids, recommended_season,
    recommended_time_of_day, recommended_duration_hours, difficulty, recommended_anglers,
    equipment_and_bait, fishing_technique, image_url, tags,
  } }
}
