/** Catch records, location following, statistics and reports (owner: Dusan). */

import type { FishingLocation, FishSpecies, LocationSummary } from './location'
import type { PublicUser, UserRole } from './user'

export interface CatchRecord {
  id: number
  user_id: number
  /** null when the location was deleted or the catch was made elsewhere. */
  location: LocationSummary | null
  fish_species: FishSpecies
  weight_kg: number
  length_cm: number | null
  caught_at: string
  notes: string | null
  image_url: string | null
  created_at: string
  updated_at: string
}

export interface CatchRecordInput {
  location_id?: number | null
  fish_species_id: number
  weight_kg: number
  length_cm?: number | null
  caught_at: string
  notes?: string | null
  image_url?: string | null
}

/** Public "record catch" (heaviest catch per species). Private notes are not included. */
export interface RecordCatch {
  catch_id: number
  fish_species: FishSpecies
  weight_kg: number
  length_cm: number | null
  caught_at: string
  angler: PublicUser
  location: LocationSummary | null
}

export interface LocationFollow {
  location: FishingLocation
  created_at: string
}

export interface AdminStatistics {
  users_by_role: Record<UserRole, number>
  total_locations: number
  total_catches: number
  catches_last_30_days: number
  top_locations: { location: LocationSummary; catch_count: number }[]
  generated_at: string
}

export const REPORT_TYPES = ['USERS', 'LOCATIONS', 'CATCHES'] as const
export type ReportType = (typeof REPORT_TYPES)[number]

export const REPORT_STATUSES = ['PENDING', 'RUNNING', 'COMPLETED', 'FAILED'] as const
export type ReportStatus = (typeof REPORT_STATUSES)[number]

/** A PDF report generated in the background by the Celery worker. */
export interface Report {
  id: string
  type: ReportType
  status: ReportStatus
  requested_at: string
  completed_at: string | null
  download_url: string | null
  error: string | null
}
