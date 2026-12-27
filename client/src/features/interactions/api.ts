import { apiClient } from '../../services/apiClient'
import { tokenStore } from '../../services/authToken'
import type { APIResponse, PaginatedResponse } from '../../types/api'
import type { Comment, CommentInput, CommentPatch, Rating } from '../../types/location'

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

export async function getComments(id: number, page: number, signal: AbortSignal) {
  const response = await apiClient.get<PaginatedResponse<Comment>>(
    `/locations/${id}/comments`, { params: { page, per_page: 5 }, signal },
  )
  return response.data
}

// Capture the submitting session before Axios runs its asynchronous interceptor.
function commentWriteConfig() {
  const token = tokenStore.getToken()
  return { headers: { Authorization: token ? `Bearer ${token}` : null } }
}

export async function createComment(locationId: number, input: CommentInput) {
  const response = await apiClient.post<APIResponse<Comment>>(
    `/locations/${locationId}/comments`, input, commentWriteConfig(),
  )
  return response.data.data
}

export async function updateComment(id: number, changes: CommentPatch) {
  const response = await apiClient.patch<APIResponse<Comment>>(`/comments/${id}`, changes, commentWriteConfig())
  return response.data.data
}

export async function deleteComment(id: number) {
  await apiClient.delete<void>(`/comments/${id}`, commentWriteConfig())
}
