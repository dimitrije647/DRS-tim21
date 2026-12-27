/** Fishing locations, fish species and interactions (owner: Milos). */

import type { PublicUser } from './user'

export const WATER_TYPES = ['RIVER', 'LAKE', 'RESERVOIR', 'POND', 'CANAL', 'SEA'] as const
export type WaterType = (typeof WATER_TYPES)[number]

export const DIFFICULTIES = ['EASY', 'MEDIUM', 'HARD'] as const
export type Difficulty = (typeof DIFFICULTIES)[number]

export const SEASONS = ['SPRING', 'SUMMER', 'AUTUMN', 'WINTER', 'ALL_YEAR'] as const
export type Season = (typeof SEASONS)[number]

export const TIMES_OF_DAY = ['DAWN', 'MORNING', 'AFTERNOON', 'EVENING', 'NIGHT', 'ANY_TIME'] as const
export type TimeOfDay = (typeof TIMES_OF_DAY)[number]

export interface FishSpecies {
  id: number
  name: string
  scientific_name: string | null
}

export interface FishingLocation {
  id: number
  author: PublicUser
  name: string
  description: string | null
  latitude: number
  longitude: number
  water_type: WaterType
  fish_species: FishSpecies[]
  recommended_season: Season
  recommended_time_of_day: TimeOfDay
  recommended_duration_hours: number
  difficulty: Difficulty
  recommended_anglers: number
  equipment_and_bait: string | null
  fishing_technique: string | null
  image_url: string | null
  tags: string[]
  average_rating: number | null
  rating_count: number
  created_at: string
  updated_at: string
}

/** Compact reference used inside catches and notifications. */
export interface LocationSummary {
  id: number
  name: string
  latitude: number
  longitude: number
}

/** Body of POST /api/locations and PATCH /api/locations/{id} (all fields optional on PATCH). */
export interface FishingLocationInput {
  name: string
  description?: string | null
  latitude: number
  longitude: number
  water_type: WaterType
  fish_species_ids: number[]
  recommended_season: Season
  recommended_time_of_day: TimeOfDay
  recommended_duration_hours: number
  difficulty: Difficulty
  recommended_anglers: number
  equipment_and_bait?: string | null
  fishing_technique?: string | null
  image_url?: string | null
  tags?: string[]
}

/** One user's 1–5 rating of a location (one per user and location). */
export interface Rating {
  id: number
  location_id: number
  user_id: number
  user: PublicUser
  score: number
  created_at: string
  updated_at: string
}

export interface Comment {
  id: number
  location_id: number
  user_id: number
  user: PublicUser
  title: string
  content: string
  image_url: string | null
  created_at: string
  updated_at: string
}

export interface CommentInput {
  title: string
  content: string
  image_url?: string | null
}

export type CommentPatch = Partial<CommentInput>

export interface Favorite {
  location: FishingLocation
  created_at: string
}
