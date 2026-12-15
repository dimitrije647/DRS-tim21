import type { HealthResponse } from '../types/api'
import { apiClient } from './apiClient'

export type HealthTarget = 'engine' | 'database' | 'redis' | 'worker'

const HEALTH_PATHS: Record<HealthTarget, string> = {
  engine: '/health',
  database: '/health/db',
  redis: '/health/redis',
  worker: '/health/worker',
}

/** Calls one Engine health endpoint. Rejects with ApiRequestError when the check fails. */
export async function fetchHealth(target: HealthTarget): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>(HEALTH_PATHS[target])
  return response.data
}
