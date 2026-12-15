"""Basic logging to stderr (collected by `docker compose logs`; keeps CLI stdout clean)."""

import logging
import sys

from flask import Flask

LOG_FORMAT = "%(asctime)s %(levelname)-8s [%(name)s] %(message)s"


def configure_logging(app: Flask) -> None:
    level = getattr(logging, app.config["LOG_LEVEL"], logging.INFO)

    root = logging.getLogger()
    if not any(getattr(h, "_drstim21", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        handler._drstim21 = True  # avoid duplicate handlers when the factory runs twice
        root.addHandler(handler)
    root.setLevel(level)

    # Flask adds its own handler to app.logger; let records go to the root handler only.
    app.logger.handlers.clear()
    app.logger.setLevel(level)
    app.logger.propagate = True

    # Keep noisy libraries at WARNING unless debugging.
    for name in ("engineio.server", "socketio.server", "urllib3"):
        logging.getLogger(name).setLevel(max(level, logging.WARNING))
