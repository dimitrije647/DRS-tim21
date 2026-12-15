/** Weather forecasts and fishing suitability (owner: Dimitrije). */

export interface WeatherConditions {
  time: string
  temperature_c: number
  pressure_hpa: number
  wind_speed_kmh: number
  wind_direction_deg: number
  precipitation_mm: number
  cloud_cover_pct: number
  humidity_pct: number
}

export interface WeatherForecast {
  location_id: number
  source: string
  fetched_at: string
  /** true when the provider was unavailable and the last known forecast is served. */
  is_stale: boolean
  current: WeatherConditions
  hourly: WeatherConditions[]
}

export const SUITABILITY_LEVELS = ['POOR', 'FAIR', 'GOOD', 'EXCELLENT'] as const
export type SuitabilityLevel = (typeof SUITABILITY_LEVELS)[number]

export interface SuitabilityFactor {
  name: string
  /** 0–100 */
  score: number
  /** 0–1, weights sum to 1 */
  weight: number
  description: string
}

export interface FishingSuitability {
  location_id: number
  /** 0–100 */
  score: number
  level: SuitabilityLevel
  factors: SuitabilityFactor[]
  calculated_at: string
  forecast_fetched_at: string
  /** true when calculated from a last-known (stale) forecast. */
  is_stale: boolean
}
