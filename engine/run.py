"""Engine entry point.

    python run.py                                  # development server (Socket.IO enabled)
    celery -A run:celery_app worker --loglevel=INFO  # background worker
    flask --app run db upgrade                     # database migrations
"""

import os

from app import create_app
from app.extensions import socketio

app = create_app()
celery_app = app.extensions["celery"]


if __name__ == "__main__":
    debug = app.config["DEBUG"]
    socketio.run(
        app,
        host=os.environ.get("ENGINE_HOST", "0.0.0.0"),
        port=int(os.environ.get("ENGINE_PORT", "5000")),
        debug=debug,
        use_reloader=debug,
        # Errors are returned as JSON and logged; the interactive Werkzeug debugger
        # would expose a remote console on 0.0.0.0, so it stays off.
        use_debugger=False,
        # The Werkzeug server is for development only; Socket.IO refuses it otherwise.
        allow_unsafe_werkzeug=True,
    )
