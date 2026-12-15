/**
 * Shared API envelope types (docs/API.md, docs/openapi.yaml).
 * JSON field names are snake_case, exactly as the Engine sends them.
 */

/** Successful response: `{ "data": ..., "meta"?: ... }`. */
export interface APIResponse<T> {
  data: T
  meta?: PaginationMeta
}

export interface PaginationMeta {
  page: number
  per_page: number
  total: number
  pages: number
}

/** List endpoints: `?page=1&per_page=20` (max 100). */
export interface PaginatedResponse<T> {
  data: T[]
  meta: PaginationMeta
}

export interface PaginationParams {
  page?: number
  per_page?: number
}

/** Field name → list of messages (only for code VALIDATION_ERROR). */
export type ValidationErrorDetails = Record<string, string[]>

/** The `error` object of every failed request. */
export interface APIError {
  code: APIErrorCode | (string & {})
  message: string
  details?: ValidationErrorDetails | Record<string, unknown>
}

/** Failed response body: `{ "error": { code, message, details? } }`. */
export interface APIErrorResponse {
  error: APIError
}

export type APIErrorCode =
  | 'BAD_REQUEST'
  | 'VALIDATION_ERROR'
  | 'AUTHORIZATION_REQUIRED'
  | 'INVALID_TOKEN'
  | 'TOKEN_EXPIRED'
  | 'TOKEN_REVOKED'
  | 'INVALID_CREDENTIALS'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'METHOD_NOT_ALLOWED'
  | 'CONFLICT'
  | 'TOO_MANY_REQUESTS'
  | 'INTERNAL_SERVER_ERROR'
  | 'DEPENDENCY_UNAVAILABLE'

/** Body returned by the /api/health* endpoints (implemented). */
export interface HealthResponse {
  status: 'ok' | 'error'
  service: string
  timestamp: string
  details?: Record<string, unknown>
  error?: APIError
}
