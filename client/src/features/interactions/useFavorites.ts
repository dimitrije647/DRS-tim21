import { useEffect, useState, useSyncExternalStore } from 'react'
import { ApiRequestError, getErrorMessage } from '../../services/apiClient'
import { tokenStore } from '../../services/authToken'
import { useLocationAccess } from '../locations/hooks/useLocationAccess'
import { readSession } from '../locations/locationSession'
import { addFavorite, getFavoriteStatuses, removeFavorite } from './api'

type Change = { version: number; value: boolean }
type Snapshot = {
  epoch: number
  pending: Set<number>
  changes: Map<number, Change>
  version: number
  recheck: number
  successId: number
  notice: string
  warnings: Map<number, { name: string; message: string; uncertain: boolean }>
}

function initial(): Snapshot {
  return {
    epoch: 0, pending: new Set(), changes: new Map(), version: 0, recheck: 0,
    successId: 0, notice: '', warnings: new Map(),
  }
}

// A write can outlive the page that submitted it. Keep its lock and result across navigation.
let state = initial()
const listeners = new Set<() => void>()
function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
function publish(next: Partial<Snapshot>) {
  state = { ...state, ...next }
  listeners.forEach(notify => notify())
}

// Only in-flight locks survive token changes, including a temporary logout.
const writes = new Map<number, Set<number>>()
let session = tokenStore.getToken()
tokenStore.subscribe(token => {
  if (session === token) return
  session = token
  const userId = readSession(token)?.userId
  publish({
    ...initial(), epoch: state.epoch + 1, successId: state.successId,
    pending: new Set(userId ? writes.get(userId) : undefined),
  })
})

export function rejectFavoriteToken(error: unknown, token: string | null) {
  if (error instanceof ApiRequestError && error.status === 401 && token && tokenStore.getToken() === token) {
    tokenStore.setToken(null)
  }
}

function reconcile() {
  return { version: state.version + 1, recheck: state.recheck + 1 }
}

function withoutWarning(id: number) {
  const warnings = new Map(state.warnings)
  warnings.delete(id)
  return warnings
}

async function change(userId: number, id: number, name: string, value: boolean) {
  const pending = writes.get(userId) ?? new Set<number>()
  if (pending.has(id)) return
  pending.add(id)
  writes.set(userId, pending)
  const epoch = state.epoch
  const token = session
  let refresh = false
  publish({ pending: new Set(pending), notice: '' })
  try {
    await (value ? addFavorite(id) : removeFavorite(id))
    refresh = true
    if (epoch !== state.epoch) return
    const version = state.version + 1
    publish({
      version, changes: new Map(state.changes).set(id, { version, value }),
      successId: state.successId + 1,
      warnings: withoutWarning(id),
      notice: value ? `Added ${name} to favorites.` : `Removed ${name} from favorites.`,
    })
  } catch (error) {
    const status = error instanceof ApiRequestError ? error.status : null
    const uncertain = !status || status >= 500
    refresh = uncertain || status === 404 || status === 409
    if (epoch !== state.epoch) return
    rejectFavoriteToken(error, token)
    if (epoch !== state.epoch) return
    const message = status === 404 ? 'Location no longer available.' : getErrorMessage(error)
    publish({
      warnings: new Map(state.warnings).set(id, { name, message, uncertain }),
      ...(refresh && reconcile()),
    })
  } finally {
    pending.delete(id)
    if (!pending.size) writes.delete(userId)
    const active = readSession(session)
    if (active?.userId === userId) {
      // A replacement session can trust a fresh read, never the old response.
      publish({
        pending: new Set(pending),
        ...(epoch !== state.epoch && refresh && active.expires > Date.now() && reconcile()),
      })
    }
  }
}

export function useFavorites() {
  const access = useLocationAccess()
  const current = useSyncExternalStore(subscribe, () => state)
  const [initialSuccess] = useState(current.successId)
  return {
    ...current, access,
    ...(current.successId === initialSuccess && { notice: '' }),
    dismiss(id: number) {
      if (current.epoch === state.epoch) publish({ warnings: withoutWarning(id) })
    },
    checkAgain() {
      if (!access.isCurrent?.()) return
      publish(reconcile())
    },
    toggle(id: number, name: string, value: boolean) {
      if (access.userId && access.isCurrent?.()) void change(access.userId, id, name, value)
    },
  }
}

type Batch = { key: string; version: number; values?: Record<string, boolean>; error?: unknown }

export function useFavoriteStatuses(ids: number[], refresh = 0) {
  const favorites = useFavorites()
  const [batch, setBatch] = useState<Batch>()
  const [retry, setRetry] = useState(0)
  const csv = ids.join(',')
  const sessionId = favorites.access.sessionId
  const key = JSON.stringify([favorites.epoch, sessionId, csv, retry, favorites.recheck, refresh])

  useEffect(() => {
    if (!sessionId || !csv) return
    const controller = new AbortController()
    const token = session
    const version = state.version
    getFavoriteStatuses(csv.split(',').map(Number), controller.signal).then(values => {
      if (!controller.signal.aborted && session === token) setBatch({ key, version, values })
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return
      rejectFavoriteToken(error, token)
      if (session === token) setBatch({ key, version, error })
    })
    return () => controller.abort()
  }, [csv, key, sessionId])

  const result = batch?.key === key ? batch : undefined
  return {
    ...favorites, loading: !!sessionId && !!csv && !result,
    loadError: result?.error, retry: () => setRetry(n => n + 1),
    status(id: number) {
      const saved = favorites.changes.get(id)
      // A read started before a completed write cannot supersede that write.
      if (result && saved && saved.version > result.version) return saved.value
      return result?.values?.[id]
    },
  }
}
