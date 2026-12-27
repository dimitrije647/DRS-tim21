import { useCallback, useMemo, useSyncExternalStore } from 'react'
import { tokenStore } from '../../../services/authToken'
import { readSession } from '../locationSession'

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
