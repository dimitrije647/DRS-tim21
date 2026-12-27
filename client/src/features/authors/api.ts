import { apiClient } from '../../services/apiClient'
import type { APIResponse, PaginatedResponse } from '../../types/api'
import type { FishingLocation } from '../../types/location'
import type { AuthorProfile } from '../../types/user'

export async function getAuthorProfile(userId: number, signal?: AbortSignal) {
  const response = await apiClient.get<APIResponse<AuthorProfile>>(`/authors/${userId}`, { signal })
  return response.data.data
}

export async function getAuthorLocations(userId: number, page: number, perPage: number, signal?: AbortSignal) {
  const response = await apiClient.get<PaginatedResponse<FishingLocation>>(`/authors/${userId}/locations`, {
    params: { page, per_page: perPage }, signal,
  })
  return response.data
}
