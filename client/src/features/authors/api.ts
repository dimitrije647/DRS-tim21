import { apiClient } from '../../services/apiClient'
import type { PaginatedResponse, PaginationMeta } from '../../types/api'
import type { FishingLocation } from '../../types/location'
import { object, validAuthor, validList, validLocation } from '../../utils/publicResponses'

export async function getAuthorProfile(userId: number, signal?: AbortSignal) {
  const { data: body } = await apiClient.get<unknown>(`/authors/${userId}`, { signal })
  if (!object(body) || !validAuthor(body.data) || body.data.id !== userId) {
    throw new Error('The server returned invalid author data.')
  }
  return body.data
}

function validMeta(meta: unknown, page: number, perPage: number): meta is PaginationMeta {
  return object(meta) && meta.page === page && meta.per_page === perPage
    && typeof meta.total === 'number' && Number.isSafeInteger(meta.total) && meta.total >= 0
    && meta.pages === Math.ceil(meta.total / perPage)
}

export async function getAuthorLocations(
  userId: number, page: number, perPage: number, signal?: AbortSignal,
): Promise<PaginatedResponse<FishingLocation>> {
  const { data: body } = await apiClient.get<unknown>(`/authors/${userId}/locations`, {
    params: { page, per_page: perPage }, signal,
  })
  if (!object(body) || !validMeta(body.meta, page, perPage) || !validList(body.data, validLocation)
    || body.data.some(location => location.author.id !== userId)
    || body.data.length > perPage) {
    throw new Error('The server returned invalid published locations.')
  }
  return { data: body.data, meta: body.meta }
}
