import { apiClient } from '../../services/apiClient'
import type { APIResponse, PaginatedResponse, PaginationParams } from '../../types/api'
import type { FishingLocation, FishingLocationInput, FishSpecies } from '../../types/location'
import { mutationConfig } from './locationSession'

export async function createLocation(input: FishingLocationInput) {
  const response = await apiClient.post<APIResponse<FishingLocation>>('/locations', input, mutationConfig())
  return response.data.data
}

export async function updateLocation(id: number, changes: Partial<FishingLocationInput>) {
  const response = await apiClient.patch<APIResponse<FishingLocation>>(`/locations/${id}`, changes, mutationConfig())
  return response.data.data
}

export async function deleteLocation(id: number) {
  await apiClient.delete<void>(`/locations/${id}`, mutationConfig())
}

export type LocationSort = '-created_at' | 'created_at' | 'name' | '-name'

export interface LocationFilters extends PaginationParams {
  q?: string
  water_type?: string
  difficulty?: string
  fish_species_id?: number
  author_id?: number
  tag?: string
  sort?: LocationSort
}

export async function getLocations(
  params: LocationFilters,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<PaginatedResponse<FishingLocation>>(
    '/locations',
    { params, signal },
  )
  return response.data
}

export async function getLocation(id: number, signal?: AbortSignal) {
  const response = await apiClient.get<APIResponse<FishingLocation>>(
    `/locations/${id}`,
    { signal },
  )
  return response.data.data
}

export async function getFishSpecies(signal?: AbortSignal) {
  const response = await apiClient.get<{ data: FishSpecies[] }>(
    '/fish-species',
    { signal },
  )
  return response.data.data
}
