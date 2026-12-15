const DEFAULT_ENGINE_URL = 'http://localhost:5000'

function normalizeUrl(value: string | undefined, fallback: string): string {
  const trimmed = value?.trim()
  return (trimmed ? trimmed : fallback).replace(/\/+$/, '')
}

const engineUrl = normalizeUrl(import.meta.env.VITE_API_URL, DEFAULT_ENGINE_URL)

/** Runtime configuration resolved from Vite environment variables. */
export const env = {
  /** Flask Engine origin. */
  engineUrl,
  /** Base URL for REST calls (all Engine routes live under /api). */
  apiBaseUrl: `${engineUrl}/api`,
  /** Socket.IO server origin. */
  socketUrl: normalizeUrl(import.meta.env.VITE_SOCKET_URL, engineUrl),
  mode: import.meta.env.MODE,
} as const
