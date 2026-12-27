import { ApiRequestError } from '../../services/apiClient'
import { tokenStore } from '../../services/authToken'
import { USER_ROLES } from '../../types/user'

function decode(part: string) {
  const bytes = atob(part.replace(/-/g, '+').replace(/_/g, '/'))
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(
    Uint8Array.from(bytes, c => c.charCodeAt(0)),
  ))
}

// Temporary presentation hints until shared frontend auth is available.
// Only the engine verifies signatures, revocation and the user's current database role.
export function readSession(token: string | null) {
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

// Bind the write before the asynchronous Axios interceptor can observe a new login.
export function mutationConfig() {
  const token = tokenStore.getToken()
  const session = readSession(token)
  if (!session || session.expires <= Date.now()) {
    throw new ApiRequestError('Sign in again to make changes.', 401, 'AUTHORIZATION_REQUIRED')
  }
  return { headers: { Authorization: `Bearer ${token}` } }
}
