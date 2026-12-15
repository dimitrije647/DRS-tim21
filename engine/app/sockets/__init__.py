"""Socket.IO event handlers.

Every module in this package is imported automatically, so handlers registered
with ``@socketio.on(...)`` in a new module (e.g. sockets/catches.py) work
without editing this file. Event and room conventions: docs/WEBSOCKET.md.
"""

from app.utils.discovery import import_submodules

import_submodules(__name__)
