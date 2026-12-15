import pytest

from tests.conftest import (
    UNREACHABLE_DATABASE_URL,
    UNREACHABLE_REDIS_URL,
    requires_postgres,
    requires_redis,
)


def test_engine_health(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["service"] == "engine"
    assert body["details"]["environment"] == "testing"
    assert "timestamp" in body


def test_database_health_runs_real_query(client):
    # Uses SQLite locally, or PostgreSQL when TEST_DATABASE_URL is set.
    response = client.get("/api/health/db")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["service"] == "database"
    assert body["details"]["latency_ms"] >= 0


@pytest.mark.integration
@requires_postgres
def test_database_health_against_postgres(client):
    body = client.get("/api/health/db").get_json()

    assert body["details"]["database"] == "postgresql"


def test_database_health_returns_503_when_unreachable(make_app):
    app = make_app(SQLALCHEMY_DATABASE_URI=UNREACHABLE_DATABASE_URL)

    response = app.test_client().get("/api/health/db")

    assert response.status_code == 503
    body = response.get_json()
    assert body["status"] == "error"
    assert body["error"] == {
        "code": "DEPENDENCY_UNAVAILABLE",
        "message": "Database is unreachable",
    }
    # Connection details must not leak to clients.
    assert "127.0.0.1" not in response.get_data(as_text=True)


@pytest.mark.integration
@requires_redis
def test_redis_health_against_redis(client):
    response = client.get("/api/health/redis")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["details"]["response"] == "PONG"


def test_redis_health_returns_503_when_unreachable(make_app):
    app = make_app(REDIS_URL=UNREACHABLE_REDIS_URL)

    response = app.test_client().get("/api/health/redis")

    assert response.status_code == 503
    body = response.get_json()
    assert body["service"] == "redis"
    assert body["error"]["code"] == "DEPENDENCY_UNAVAILABLE"
