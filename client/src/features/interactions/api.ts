import { apiClient } from '../../services/apiClient'
import type { APIResponse, PaginatedResponse } from '../../types/api'
import type { Rating } from '../../types/location'

export async function getRatings(id: number, page: number, signal: AbortSignal) {
  const response = await apiClient.get<PaginatedResponse<Rating>>(
    `/locations/${id}/ratings`, { params: { page, per_page: 5 }, signal },
  )
  return response.data
}

export async function getMyRating(id: number, signal: AbortSignal) {
  const response = await apiClient.get<APIResponse<Rating | null>>(
    `/locations/${id}/ratings/me`, { signal },
  )
  return response.data.data
}

export async function saveRating(id: number, score: number) {
  const response = await apiClient.put<APIResponse<Rating>>(`/locations/${id}/ratings/me`, { score })
  return response.data.data
}

export async function removeRating(id: number) {
  await apiClient.delete<void>(`/locations/${id}/ratings/me`)
}
