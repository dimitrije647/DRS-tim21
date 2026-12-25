import { useCallback, useMemo, useSyncExternalStore } from 'react'
import { tokenStore } from '../../../services/authToken'
import { USER_ROLES } from '../../../types/user'

function decode(part: string) {
  const bytes = atob(part.replace(/-/g, '+').replace(/_/g, '/'))
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(
    Uint8Array.from(bytes, c => c.charCodeAt(0)),
  ))
}

// Temporary presentation hints until shared frontend auth is available.
// Only the engine verifies signatures, revocation and the user's current database role.
function readSession(token: string | null) {
  if (!token || !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) return null
  try {
    const [header, payload, signature] = token.split('.')
    const { alg } = decode(header)
    const { role, exp, sub, type, jti } = decode(payload)
    const knownRole = USER_ROLES.find(value => value === role)
    if (!knownRole || typeof alg !== 'string' || !alg || alg === 'none' ||
        signature.length % 4 === 1 || type !== 'access' || typeof sub !== 'string' ||
        !/^[1-9]\d*$/.test(sub) || typeof jti !== 'string' || !jti ||
        !Number.isSafeInteger(exp) || !Number.isSafeInteger(exp * 1000)) return null
    const userId = Number(sub)
    if (!Number.isSafeInteger(userId)) return null
    return { userId, role: knownRole, expires: exp * 1000, id: jti as string }
  } catch {
    return null
  }
}

export function useLocationAccess() {
  const token = useSyncExternalStore(tokenStore.subscribe, tokenStore.getToken)
  const session = useMemo(() => readSession(token), [token])
  const expires = session?.expires ?? 0
  const subscribe = useCallback((notify: () => void) => {
    let timer: number
    function checkExpiry() {
      const remaining = expires - Date.now()
      if (remaining <= 0) notify()
      else timer = window.setTimeout(checkExpiry, Math.min(remaining, 2147483647))
    }
    if (expires > Date.now()) checkExpiry()
    return () => window.clearTimeout(timer)
  }, [expires])
  const expired = useSyncExternalStore(subscribe, () => expires <= Date.now())

  if (!session) return { message: token ? 'Invalid session' : 'Sign in required' }
  if (expired) return { message: 'Session expired' }
  return {
    userId: session.userId,
    canCreate: session.role === 'AUTHOR',
    sessionId: session.id,
    isCurrent: () => tokenStore.getToken() === token && session.expires > Date.now(),
  }
}
