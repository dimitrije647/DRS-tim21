import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// File-system events from Windows bind mounts do not reach Docker containers,
// so the dev server falls back to polling when CHOKIDAR_USEPOLLING=true.
const usePolling = process.env.CHOKIDAR_USEPOLLING === 'true'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    watch: usePolling ? { usePolling: true, interval: 300 } : undefined,
  },
  preview: {
    host: true,
    port: 4173,
  },
})
