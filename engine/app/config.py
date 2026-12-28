"""Environment-based configuration.

Every value can be overridden with an environment variable (see .env.example).
The defaults are only suitable for local development.
"""

import os


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _positive_seconds(name: str, default: int) -> int:
    digits = os.environ.get(name, str(default)).strip().lstrip("0")
    if len(digits) <= 5 and digits.isascii() and digits.isdecimal() and int(digits) <= 86400:
        return int(digits)
    raise ValueError(f"{name} must be an integer from 1 through 86400 seconds")


def _env_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def engine_options_for(database_url: str) -> dict:
    """SQLAlchemy engine options; connection timeouts only apply to PostgreSQL."""
    options: dict = {"pool_pre_ping": True}
    if database_url.startswith("postgresql"):
        options["connect_args"] = {"connect_timeout": 3}
    return options


class BaseConfig:
    APP_NAME = "DRS Tim 21 Engine"
    APP_VERSION = "0.1.0"
    ENV_NAME = "base"

    DEBUG = False
    TESTING = False
    # Development-only tooling (flask seed-dev, flask dev-token). Never enabled in production.
    DEV_TOOLS_ENABLED = False

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-insecure-secret-key")
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

    # PostgreSQL
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://drstim21:drstim21@localhost:5432/drstim21"
    )
    SQLALCHEMY_ENGINE_OPTIONS = engine_options_for(SQLALCHEMY_DATABASE_URI)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Redis (cache, rate limiting, JWT blacklist, Socket.IO message queue)
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    REDIS_TIMEOUT_SECONDS = float(os.environ.get("REDIS_TIMEOUT_SECONDS", "2"))
    POPULAR_LOCATIONS_CACHE_ENABLED = _env_bool("POPULAR_LOCATIONS_CACHE_ENABLED")
    POPULAR_LOCATIONS_CACHE_TTL_SECONDS = _positive_seconds("POPULAR_LOCATIONS_CACHE_TTL_SECONDS", 600)
    TOP_AUTHORS_CACHE_ENABLED = _env_bool("TOP_AUTHORS_CACHE_ENABLED")
    TOP_AUTHORS_CACHE_TTL_SECONDS = _positive_seconds("TOP_AUTHORS_CACHE_TTL_SECONDS", 600)

    # JWT (the authentication feature builds on top of this)
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-insecure-jwt-secret-key")
    JWT_ACCESS_TOKEN_EXPIRES = int(os.environ.get("JWT_ACCESS_TOKEN_EXPIRES_SECONDS", "3600"))
    # Upper bound for `flask dev-token --minutes` (development-only test tokens).
    DEV_TOKEN_MAX_MINUTES = 120

    # CORS / Socket.IO allowed browser origins
    CORS_ORIGINS = _env_list("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    # Lets the Celery worker (a separate process) emit Socket.IO events through Redis.
    SOCKETIO_MESSAGE_QUEUE = os.environ.get("SOCKETIO_MESSAGE_QUEUE", REDIS_URL) or None

    # Celery
    CELERY = {
        "broker_url": os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1"),
        "result_backend": os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/2"),
        "task_ignore_result": False,
        "result_expires": 3600,
        "broker_connection_retry_on_startup": True,
        "broker_connection_timeout": 3,
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "timezone": "UTC",
        "enable_utc": True,
    }
    CELERY_HEALTH_TIMEOUT_SECONDS = float(os.environ.get("CELERY_HEALTH_TIMEOUT_SECONDS", "5"))

    MAIL_BACKEND = os.environ.get("MAIL_BACKEND", "console")
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "notifications@example.invalid")
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"
    DEBUG = True
    DEV_TOOLS_ENABLED = True


class TestingConfig(BaseConfig):
    """Automated tests.

    Database tests need PostgreSQL: set TEST_DATABASE_URL to a dedicated test
    database whose name ends with "_test" (CI and the engine container do this).
    Without it only tests that need no database run (SQLite fallback).
    TEST_REDIS_URL enables the Redis integration tests. Celery runs eagerly.
    """

    ENV_NAME = "testing"
    TESTING = True
    MAIL_BACKEND = "console"
    DEV_TOOLS_ENABLED = True
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS = engine_options_for(SQLALCHEMY_DATABASE_URI)
    REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
    POPULAR_LOCATIONS_CACHE_ENABLED = False
    TOP_AUTHORS_CACHE_ENABLED = False
    SOCKETIO_MESSAGE_QUEUE = None
    CELERY = {
        **BaseConfig.CELERY,
        "broker_url": "memory://",
        "result_backend": "cache+memory://",
        "task_always_eager": True,
        "task_eager_propagates": True,
    }


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"
    SESSION_COOKIE_SECURE = True

    @classmethod
    def validate(cls) -> None:
        missing = [
            name
            for name in ("SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL", "REDIS_URL")
            if not os.environ.get(name)
        ]
        if missing:
            raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None) -> type[BaseConfig]:
    env_name = (name or os.environ.get("APP_ENV", "development")).lower()
    try:
        config = CONFIGS[env_name]
    except KeyError as exc:
        raise RuntimeError(
            f"Unknown APP_ENV '{env_name}'. Use one of: {', '.join(CONFIGS)}"
        ) from exc
    if config is ProductionConfig:
        ProductionConfig.validate()
    return config
