"""Real connectivity checks for the Engine's dependencies.

Each check returns a dict of details on success and raises DependencyUnavailable
on failure. Low-level error messages are logged, never returned to clients.
"""

import time

from flask import current_app
from sqlalchemy import text

from app.extensions import db, redis_client
from app.tasks.health import ping


class DependencyUnavailable(Exception):
    def __init__(self, service: str, message: str) -> None:
        super().__init__(message)
        self.service = service
        self.message = message


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def check_database() -> dict:
    started = time.perf_counter()
    try:
        db.session.execute(text("SELECT 1")).scalar_one()
    except Exception:
        current_app.logger.exception("Database health check failed")
        db.session.rollback()
        raise DependencyUnavailable("database", "Database is unreachable") from None
    finally:
        db.session.remove()
    return {"database": db.engine.dialect.name, "latency_ms": _elapsed_ms(started)}


def check_redis() -> dict:
    started = time.perf_counter()
    try:
        response = redis_client.client.ping()
    except Exception:
        current_app.logger.exception("Redis health check failed")
        raise DependencyUnavailable("redis", "Redis is unreachable") from None
    if response is not True:
        raise DependencyUnavailable("redis", "Redis did not answer PING")
    return {"response": "PONG", "latency_ms": _elapsed_ms(started)}


def check_worker() -> dict:
    """Queue the test task and wait for a worker to execute it."""
    timeout = current_app.config["CELERY_HEALTH_TIMEOUT_SECONDS"]
    celery_app = current_app.extensions["celery"]
    started = time.perf_counter()
    try:
        # Kombu retries broker connections forever by default; bound it so an
        # unreachable broker produces a quick 503 instead of a hanging request.
        with celery_app.connection_for_write() as connection:
            connection.ensure_connection(max_retries=1, interval_start=0, timeout=3)
            async_result = ping.apply_async(connection=connection, retry=False)
    except Exception:
        current_app.logger.exception("Could not queue the Celery test task")
        raise DependencyUnavailable("worker", "Task broker is unreachable") from None
    try:
        payload = async_result.get(timeout=timeout)
    except Exception:
        current_app.logger.warning("Celery test task did not complete within %ss", timeout)
        raise DependencyUnavailable(
            "worker", f"No worker completed the test task within {timeout:g} s"
        ) from None
    finally:
        try:
            async_result.forget()
        except Exception:  # result backend may already be gone
            pass
    return {
        "task_id": async_result.id,
        "result": payload["result"],
        "worker": payload["worker"],
        "latency_ms": _elapsed_ms(started),
    }
