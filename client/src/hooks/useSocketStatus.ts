import { useEffect, useState } from 'react'
import { socket } from '../services/socket'
import type { ServiceStatus } from '../types/status'

const ACK_TIMEOUT_MS = 5_000

interface PingAck {
  status: string
  sid?: string
}

/**
 * Opens the Socket.IO connection and periodically sends a `health:ping` event
 * that the Engine must acknowledge. Online only when the round trip succeeds
 * over the WebSocket transport.
 */
export function useSocketStatus(pingIntervalMs = 10_000): ServiceStatus {
  const [status, setStatus] = useState<ServiceStatus>({
    state: 'checking',
    detail: 'Connecting…',
  })

  useEffect(() => {
    const ping = async () => {
      if (!socket.connected) return
      const startedAt = performance.now()
      try {
        const ack = (await socket
          .timeout(ACK_TIMEOUT_MS)
          .emitWithAck('health:ping', { sentAt: new Date().toISOString() })) as PingAck
        const roundTripMs = Math.round(performance.now() - startedAt)
        const transport = socket.io.engine?.transport.name ?? 'unknown'
        const isWebSocket = transport === 'websocket'
        setStatus({
          state: ack.status === 'ok' && isWebSocket ? 'online' : 'degraded',
          detail: isWebSocket
            ? `Ack in ${roundTripMs} ms over WebSocket`
            : `Ack in ${roundTripMs} ms over ${transport} (waiting for WebSocket upgrade)`,
          checkedAt: new Date().toISOString(),
        })
      } catch {
        setStatus({
          state: 'offline',
          detail: 'Connected, but the server did not acknowledge the ping',
          checkedAt: new Date().toISOString(),
        })
      }
    }

    const onConnect = () => {
      // Engine.IO starts with HTTP long-polling and then upgrades; re-check after the upgrade.
      socket.io.engine?.once('upgrade', () => void ping())
      void ping()
    }
    const onDisconnect = (reason: string) => {
      setStatus({ state: 'offline', detail: `Disconnected (${reason})`, checkedAt: new Date().toISOString() })
    }
    const onConnectError = (error: Error) => {
      setStatus({
        state: 'offline',
        detail: `Connection failed: ${error.message}`,
        checkedAt: new Date().toISOString(),
      })
    }

    socket.on('connect', onConnect)
    socket.on('disconnect', onDisconnect)
    socket.on('connect_error', onConnectError)
    socket.connect()
    const timer = window.setInterval(() => void ping(), pingIntervalMs)

    return () => {
      window.clearInterval(timer)
      socket.off('connect', onConnect)
      socket.off('disconnect', onDisconnect)
      socket.off('connect_error', onConnectError)
      socket.disconnect()
    }
  }, [pingIntervalMs])

  return status
}
