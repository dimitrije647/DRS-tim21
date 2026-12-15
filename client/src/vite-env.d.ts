/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Flask Engine, e.g. http://localhost:5000 (no trailing slash). */
  readonly VITE_API_URL?: string
  /** Socket.IO server URL. Defaults to VITE_API_URL when empty. */
  readonly VITE_SOCKET_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
