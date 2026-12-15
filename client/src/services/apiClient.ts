import axios, { AxiosError } from 'axios'
import type { APIError, APIErrorResponse, ValidationErrorDetails } from '../types/api'
import { tokenStore } from './authToken'
import { env } from './env'

/** Normalised error thrown by the API client for every failed request. */
export class ApiRequestError extends Error {
  /** HTTP status, or null when the Engine could not be reached. */
  readonly status: number | null
  /** API error code (docs/API.md), or NETWORK_ERROR / TIMEOUT / HTTP_ERROR. */
  readonly code: string
  readonly details: APIError['details']

  constructor(message: string, status: number | null, code: string, details?: APIError['details']) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
    this.details = details
  }
}

function isAPIErrorResponse(value: unknown): value is APIErrorResponse {
  return (
    typeof value === 'object' &&
    value !== null &&
    'error' in value &&
    typeof (value as APIErrorResponse).error?.message === 'string'
  )
}

/** Shared Axios instance for all Engine REST calls (base URL already ends in /api). */
export const apiClient = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: 10_000,
  headers: { Accept: 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  const token = tokenStore.getToken()
  if (token && !config.headers.has('Authorization')) {
    config.headers.set('Authorization', `Bearer ${token}`)
  }
  return config
})

type UnauthorizedHandler = (error: ApiRequestError) => void
const unauthorizedHandlers = new Set<UnauthorizedHandler>()

/**
 * Register a handler for 401 responses (e.g. the auth feature clears the token
 * and redirects to the login page). Returns an unsubscribe function.
 */
export function onUnauthorized(handler: UnauthorizedHandler): () => void {
  unauthorizedHandlers.add(handler)
  return () => unauthorizedHandlers.delete(handler)
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    let normalised: ApiRequestError
    if (error.response) {
      const body = error.response.data
      normalised = isAPIErrorResponse(body)
        ? new ApiRequestError(body.error.message, error.response.status, body.error.code, body.error.details)
        : new ApiRequestError(
            `Request failed with status ${error.response.status}`,
            error.response.status,
            'HTTP_ERROR',
          )
      if (normalised.status === 401) {
        unauthorizedHandlers.forEach((handler) => handler(normalised))
      }
    } else if (error.code === AxiosError.ECONNABORTED) {
      normalised = new ApiRequestError('Request timed out', null, 'TIMEOUT')
    } else {
      normalised = new ApiRequestError('Engine is unreachable', null, 'NETWORK_ERROR')
    }
    return Promise.reject(normalised)
  },
)

/** A user-facing message for any error thrown by API calls or components. */
export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) return error.message
  if (error instanceof Error) return error.message
  return 'Something went wrong.'
}

/** Per-field messages of a VALIDATION_ERROR, for showing next to form inputs. */
export function getFieldErrors(error: unknown): ValidationErrorDetails {
  if (error instanceof ApiRequestError && error.code === 'VALIDATION_ERROR' && error.details) {
    return error.details as ValidationErrorDetails
  }
  return {}
}
