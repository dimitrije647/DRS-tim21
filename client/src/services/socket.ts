import { io, type Socket } from 'socket.io-client'
import { tokenStore } from './authToken'
import { env } from './env'

/**
 * Shared Socket.IO client connected to the Flask-SocketIO server.
 * autoConnect is disabled so components decide when to open the connection.
 *
 * The access token (if any) is sent on every (re)connect in the `auth` payload;
 * the server then joins the user's private rooms (docs/WEBSOCKET.md). After
 * login or logout, reconnect so the server sees the new identity:
 *   socket.disconnect().connect()
 */
export const socket: Socket = io(env.socketUrl, {
  autoConnect: false,
  reconnectionDelayMax: 10_000,
  timeout: 5_000,
  auth: (callback) => {
    const token = tokenStore.getToken()
    callback(token ? { token } : {})
  },
})
