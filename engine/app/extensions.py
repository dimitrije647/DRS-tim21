"""Flask extension instances, created once and bound in the application factory."""

from celery import Celery, Task
from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy
from redis import Redis
from sqlalchemy import MetaData

# Deterministic constraint names, so later migrations can alter or drop them reliably.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

db = SQLAlchemy(metadata=MetaData(naming_convention=NAMING_CONVENTION))
migrate = Migrate()
jwt = JWTManager()
cors = CORS()
socketio = SocketIO()


class RedisClient:
    """Small wrapper so `redis_client` can be imported before the app exists."""

    def __init__(self) -> None:
        self._client: Redis | None = None

    def init_app(self, app: Flask) -> None:
        timeout = app.config["REDIS_TIMEOUT_SECONDS"]
        self._client = Redis.from_url(
            app.config["REDIS_URL"],
            socket_connect_timeout=timeout,
            socket_timeout=timeout,
            decode_responses=True,
        )
        app.extensions["redis"] = self._client

    @property
    def client(self) -> Redis:
        if self._client is None:
            raise RuntimeError("Redis client is not initialised; call init_app() first.")
        return self._client


redis_client = RedisClient()


def init_celery(app: Flask) -> Celery:
    """Create the Celery app; every task runs inside a Flask application context."""

    class FlaskTask(Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_app = Celery(app.import_name, task_cls=FlaskTask)
    celery_app.config_from_object(app.config["CELERY"])
    celery_app.set_default()
    app.extensions["celery"] = celery_app
    return celery_app
