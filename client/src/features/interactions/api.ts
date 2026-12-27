import { apiClient } from '../../services/apiClient'
import type { APIResponse, PaginatedResponse } from '../../types/api'
import type { Comment, CommentInput, CommentPatch, Favorite, Rating } from '../../types/location'
import { mutationConfig } from '../locations/locationSession'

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
  const response = await apiClient.put<APIResponse<Rating>>(`/locations/${id}/ratings/me`, { score }, mutationConfig())
  return response.data.data
}

export async function removeRating(id: number) {
  await apiClient.delete<void>(`/locations/${id}/ratings/me`, mutationConfig())
}

export async function getComments(id: number, page: number, signal: AbortSignal) {
  const response = await apiClient.get<PaginatedResponse<Comment>>(
    `/locations/${id}/comments`, { params: { page, per_page: 5 }, signal },
  )
  return response.data
}

export async function createComment(locationId: number, input: CommentInput) {
  const response = await apiClient.post<APIResponse<Comment>>(
    `/locations/${locationId}/comments`, input, mutationConfig(),
  )
  return response.data.data
}

export async function updateComment(id: number, changes: CommentPatch) {
  const response = await apiClient.patch<APIResponse<Comment>>(`/comments/${id}`, changes, mutationConfig())
  return response.data.data
}

export async function deleteComment(id: number) {
  await apiClient.delete<void>(`/comments/${id}`, mutationConfig())
}

export async function getFavorites(page: number, perPage: number, signal: AbortSignal) {
  const response = await apiClient.get<PaginatedResponse<Favorite>>('/users/me/favorites', {
    ...mutationConfig(), params: { page, per_page: perPage }, signal,
  })
  return response.data
}

export async function getFavoriteStatuses(locationIds: number[], signal: AbortSignal) {
  if (!locationIds.length) return {}
  const response = await apiClient.get<APIResponse<Record<string, boolean>>>('/users/me/favorites/status', {
    ...mutationConfig(), params: { location_ids: locationIds.join(',') }, signal,
  })
  return response.data.data
}

export async function addFavorite(locationId: number) {
  await apiClient.put<void>(`/locations/${locationId}/favorite`, undefined, mutationConfig())
}

export async function removeFavorite(locationId: number) {
  await apiClient.delete<void>(`/locations/${locationId}/favorite`, mutationConfig())
}
