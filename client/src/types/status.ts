/**
 * online   – the check succeeded
 * degraded – reachable, but not in the expected mode (e.g. Socket.IO without WebSocket)
 * offline  – the check failed
 */
export type ConnectionState = 'checking' | 'online' | 'degraded' | 'offline'

export interface ServiceStatus {
  state: ConnectionState
  /** Short human-readable detail, e.g. latency or the reason for a failure. */
  detail: string
  /** ISO timestamp of the last completed check. */
  checkedAt?: string
}
