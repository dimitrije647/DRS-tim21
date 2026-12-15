import { useCallback, useEffect, useState } from 'react'
import { ApiRequestError } from '../services/apiClient'
import { fetchHealth, type HealthTarget } from '../services/healthService'
import type { HealthResponse } from '../types/api'
import type { ServiceStatus } from '../types/status'

const TARGETS: HealthTarget[] = ['engine', 'database', 'redis', 'worker']

type HealthStatuses = Record<HealthTarget, ServiceStatus>

function allChecking(): HealthStatuses {
  const checking: ServiceStatus = { state: 'checking', detail: 'Checking…' }
  return { engine: checking, database: checking, redis: checking, worker: checking }
}

function describeSuccess(target: HealthTarget, body: HealthResponse, roundTripMs: number): string {
  const details = body.details ?? {}
  switch (target) {
    case 'engine':
      return `Responded in ${roundTripMs} ms · ${String(details.environment ?? 'unknown')} environment`
    case 'database':
      return `SELECT 1 succeeded in ${String(details.latency_ms)} ms (${String(details.database)})`
    case 'redis':
      return `PING → ${String(details.response)} in ${String(details.latency_ms)} ms`
    case 'worker':
      return `Test task executed by ${String(details.worker)} in ${String(details.latency_ms)} ms`
  }
}

async function checkTarget(target: HealthTarget): Promise<ServiceStatus> {
  const startedAt = performance.now()
  try {
    const body = await fetchHealth(target)
    const roundTripMs = Math.round(performance.now() - startedAt)
    return {
      state: body.status === 'ok' ? 'online' : 'offline',
      detail: describeSuccess(target, body, roundTripMs),
      checkedAt: new Date().toISOString(),
    }
  } catch (error) {
    const detail =
      error instanceof ApiRequestError
        ? `${error.message}${error.status ? ` (HTTP ${error.status})` : ''}`
        : 'Unexpected error while checking'
    return { state: 'offline', detail, checkedAt: new Date().toISOString() }
  }
}

/**
 * Polls the Engine health endpoints. Every status comes from a real HTTP call;
 * nothing is assumed to be online.
 */
export function useHealthChecks(intervalMs = 15_000) {
  const [statuses, setStatuses] = useState<HealthStatuses>(allChecking)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let cancelled = false

    const runAll = () => {
      for (const target of TARGETS) {
        void checkTarget(target).then((status) => {
          if (!cancelled) {
            setStatuses((previous) => ({ ...previous, [target]: status }))
          }
        })
      }
    }

    runAll()
    const timer = window.setInterval(runAll, intervalMs)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [intervalMs, refreshKey])

  const refresh = useCallback(() => {
    setStatuses(allChecking())
    setRefreshKey((key) => key + 1)
  }, [])

  return { statuses, refresh }
}
