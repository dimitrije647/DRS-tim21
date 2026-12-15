"""Application factory for the DRS Tim 21 Engine."""

from pathlib import Path

from flask import Flask

from app.config import get_config
from app.extensions import cors, db, init_celery, jwt, migrate, redis_client, socketio

# Imported for their side effects: models register with SQLAlchemy metadata (for
# Flask-Migrate), socket handlers register with Socket.IO, tasks register with Celery.
# Each package imports all of its modules automatically (app/utils/discovery.py).
from app import models, sockets, tasks  # noqa: E402,F401  isort: skip
from app.cli import register_cli
from app.routes import register_blueprints
from app.utils.auth import register_jwt_callbacks
from app.utils.errors import register_error_handlers, register_jwt_handlers
from app.utils.logging import configure_logging

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))
    app.json.sort_keys = False

    configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))
    jwt.init_app(app)
    redis_client.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    socketio.init_app(
        app,
        cors_allowed_origins=app.config["CORS_ORIGINS"],
        message_queue=app.config["SOCKETIO_MESSAGE_QUEUE"],
        async_mode="threading",
    )
    init_celery(app)

    register_blueprints(app)
    register_error_handlers(app)
    register_jwt_handlers(jwt)
    register_jwt_callbacks(jwt)
    register_cli(app)

    app.logger.info("Engine started (environment=%s)", app.config["ENV_NAME"])
    return app
