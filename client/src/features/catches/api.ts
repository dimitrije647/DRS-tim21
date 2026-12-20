import { apiClient } from '../../services/apiClient'

import type {
  APIResponse,
  PaginatedResponse,
  PaginationParams,
} from '../../types/api'

import type {
  CatchRecord,
  CatchRecordInput,
  RecordCatch,
} from '../../types/catch'

import type {
  FishingLocation,
  FishSpecies,
} from '../../types/location'


export interface CatchFilters extends PaginationParams {
  location_id?: number
  fish_species_id?: number
  from?: string
  to?: string
  sort?: 'caught_at' | '-caught_at' | 'weight_kg' | '-weight_kg'
}


export interface RecordFilters {
  location_id?: number
  fish_species_id?: number
  limit?: number
}


export interface LocationCatch extends RecordCatch {
  image_url: string | null
}


// Get the current user's catches.
export async function getCatches(
  params: CatchFilters = {},
) {
  const response = await apiClient.get<
    PaginatedResponse<CatchRecord>
  >('/catches', { params })

  return response.data
}


// Get a single catch.
export async function getCatch(id: number) {
  const response = await apiClient.get<
    APIResponse<CatchRecord>
  >(`/catches/${id}`)

  return response.data.data
}


// Create a catch.
export async function createCatch(
  input: CatchRecordInput,
) {
  const response = await apiClient.post<
    APIResponse<CatchRecord>
  >('/catches', input)

  return response.data.data
}


// Update an existing catch.
export async function updateCatch(
  id: number,
  input: Partial<CatchRecordInput>,
) {
  const response = await apiClient.patch<
    APIResponse<CatchRecord>
  >(`/catches/${id}`, input)

  return response.data.data
}


// Delete a catch.
export async function deleteCatch(id: number) {
  await apiClient.delete(`/catches/${id}`)
}


// Get public record catches.
export async function getRecordCatches(
  params: RecordFilters = {},
) {
  const response = await apiClient.get<
    APIResponse<RecordCatch[]>
  >('/catches/records', { params })

  return response.data.data
}


// Get catches for a fishing location.
export async function getLocationCatches(
  locationId: number,
  params: PaginationParams = {},
) {
  const response = await apiClient.get<
    PaginatedResponse<LocationCatch>
  >(`/locations/${locationId}/catches`, { params })

  return response.data
}


// Get all locations for the catch form.
export async function getLocationOptions() {
  const locations: FishingLocation[] = []

  let page = 1

  while (true) {
    const response = await apiClient.get<
      PaginatedResponse<FishingLocation>
    >('/locations', {
      params: {
        page,
        per_page: 100,
      },
    })

    locations.push(...response.data.data)

    if (page >= response.data.meta.pages) {
      break
    }

    page += 1
  }

  return locations
}


// Get available fish species.
export async function getFishSpecies() {
  const response = await apiClient.get<
    APIResponse<FishSpecies[]>
  >('/fish-species')

  return response.data.data
}