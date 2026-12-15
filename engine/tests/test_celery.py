import time

from app.config import TestingConfig
from app.tasks.health import ping
from tests.conftest import UNREACHABLE_REDIS_URL


def test_ping_task_returns_pong(app):
    result = ping.delay().get(timeout=5)

    assert result["result"] == "pong"
    assert result["worker"]


def test_worker_health_endpoint(client):
    # TestingConfig runs tasks eagerly, so no worker process is needed here.
    response = client.get("/api/health/worker")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["details"]["result"] == "pong"


def test_worker_health_returns_503_quickly_when_broker_unreachable(make_app):
    app = make_app(
        CELERY={
            **TestingConfig.CELERY,
            "task_always_eager": False,
            "broker_url": UNREACHABLE_REDIS_URL,
        }
    )

    started = time.perf_counter()
    response = app.test_client().get("/api/health/worker")

    assert response.status_code == 503
    assert response.get_json()["error"]["message"] == "Task broker is unreachable"
    assert time.perf_counter() - started < 10
