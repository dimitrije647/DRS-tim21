/**
 * Access-token handling interface, shared by the Axios client and the Socket.IO
 * client. The auth feature (Luka) calls `tokenStore.setToken()` after login and
 * `tokenStore.setToken(null)` after logout; everything else just reads it.
 *
 * Default storage: sessionStorage (survives a page reload, cleared when the tab
 * closes, not shared between tabs). The auth feature may replace the store with
 * `setTokenStore()` if the team chooses a different strategy.
 */

export interface TokenStore {
  getToken(): string | null
  setToken(token: string | null): void
}

type TokenListener = (token: string | null) => void

const STORAGE_KEY = 'drstim21.access_token'

function createSessionTokenStore(): TokenStore {
  let memoryToken: string | null = null
  const storage = typeof window !== 'undefined' ? window.sessionStorage : undefined

  return {
    getToken() {
      return memoryToken ?? storage?.getItem(STORAGE_KEY) ?? null
    },
    setToken(token) {
      memoryToken = token
      if (token) storage?.setItem(STORAGE_KEY, token)
      else storage?.removeItem(STORAGE_KEY)
    },
  }
}

let activeStore: TokenStore = createSessionTokenStore()
const listeners = new Set<TokenListener>()

export const tokenStore = {
  getToken: (): string | null => activeStore.getToken(),
  setToken(token: string | null): void {
    activeStore.setToken(token)
    listeners.forEach((listener) => listener(token))
  },
  /** Called with the new token on every change (login, logout, refresh). */
  subscribe(listener: TokenListener): () => void {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },
}

/** Replace the storage strategy (e.g. in-memory only). */
export function setTokenStore(store: TokenStore): void {
  activeStore = store
}
