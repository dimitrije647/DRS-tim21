"""Health check endpoints.

GET /api/health         Engine is running
GET /api/health/db      Real PostgreSQL query (SELECT 1)
GET /api/health/redis   Real Redis PING
GET /api/health/worker  Celery test task executed by a worker
"""

from collections.abc import Callable

from flask import Blueprint, current_app

from app.services import health_service
from app.services.health_service import DependencyUnavailable
from app.utils.responses import health_response

bp = Blueprint("health", __name__, url_prefix="/api/health")


def _run_check(service: str, check: Callable[[], dict]):
    try:
        details = check()
    except DependencyUnavailable as exc:
        return health_response(
            service, ok=False, error_code="DEPENDENCY_UNAVAILABLE", message=exc.message
        )
    return health_response(service, ok=True, details=details)


@bp.get("")
def engine_health():
    return health_response(
        "engine",
        ok=True,
        details={
            "name": current_app.config["APP_NAME"],
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["ENV_NAME"],
        },
    )


@bp.get("/db")
def database_health():
    return _run_check("database", health_service.check_database)


@bp.get("/redis")
def redis_health():
    return _run_check("redis", health_service.check_redis)


@bp.get("/worker")
def worker_health():
    return _run_check("worker", health_service.check_worker)
