"""Shared pytest fixtures.

Database fixtures need PostgreSQL (TEST_DATABASE_URL, a database whose name ends
with "_test"). The schema is created by running the real Alembic migrations once
per session, and every test starts with empty tables.

Typical use:

    def test_author_can_edit_own_location(client, location, author_user, auth_headers):
        response = client.patch(f"/api/locations/{location.id}", json={...},
                                headers=auth_headers(author_user))
"""

import itertools
import os
from datetime import date
from decimal import Decimal
from uuid import uuid4

import flask_migrate
import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from app.config import TestingConfig
from app.extensions import db, socketio
from app.models.enums import Difficulty, Gender, Season, TimeOfDay, UserRole, WaterType
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.services import ranking_cache
from app.utils.auth import create_access_token_for
from app.utils.redis_keys import redis_key

# Unreachable endpoints (port 1 refuses connections immediately) for failure tests.
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://user:password@127.0.0.1:1/unreachable"
UNREACHABLE_REDIS_URL = "redis://127.0.0.1:1/0"

TEST_PASSWORD = "TestPassword123!"
TEST_DATABASE_URI = TestingConfig.SQLALCHEMY_DATABASE_URI
USES_POSTGRES = TEST_DATABASE_URI.startswith("postgresql")

requires_postgres = pytest.mark.skipif(
    not USES_POSTGRES, reason="TEST_DATABASE_URL is not set (no PostgreSQL available)"
)
requires_redis = pytest.mark.skipif(
    not os.environ.get("TEST_REDIS_URL"),
    reason="TEST_REDIS_URL is not set (no Redis available)",
)


def pytest_configure(config):
    # CI sets REQUIRE_INTEGRATION_TESTS=1 so a missing PostgreSQL/Redis configuration
    # fails the run instead of silently skipping every database and Redis test.
    if os.environ.get("REQUIRE_INTEGRATION_TESTS") == "1":
        missing = [
            name
            for name, ok in (
                ("TEST_DATABASE_URL (PostgreSQL)", USES_POSTGRES),
                ("TEST_REDIS_URL", bool(os.environ.get("TEST_REDIS_URL"))),
            )
            if not ok
        ]
        if missing:
            pytest.exit(
                "REQUIRE_INTEGRATION_TESTS=1 but not configured: " + ", ".join(missing),
                returncode=4,
            )


@pytest.fixture(autouse=True)
def _guard_rankings(monkeypatch):
    """Give every test private keys. Suppress only ranking DEL until explicit opt-in."""
    suffix = uuid4().hex
    for name, namespace, part in (("POPULAR", "locations", "popular"), ("TOP", "authors", "top")):
        key = redis_key(namespace, part, "test", suffix)
        monkeypatch.setattr(ranking_cache, name + "_KEY", key)
        monkeypatch.setattr(ranking_cache, name + "_BUILD", key + ":build")
    original = ranking_cache.invalidate
    monkeypatch.setattr(ranking_cache, "invalidate", lambda *keys: None)
    return original


@pytest.fixture
def real_rankings(app, database, _guard_rankings, monkeypatch):
    """All three ranking integration modules opt into real DB 15 invalidation here."""
    redis = app.extensions["redis"]
    # database verified the live PostgreSQL connection before resetting tables.
    if int(redis.connection_pool.connection_kwargs["db"]) != 15 or redis.client_info()["db"] != 15:
        pytest.exit("Ranking tests require Redis DB 15.", returncode=2)
    assert app.config["POPULAR_LOCATIONS_CACHE_ENABLED"] is False
    assert app.config["TOP_AUTHORS_CACHE_ENABLED"] is False
    keys = (ranking_cache.POPULAR_KEY, ranking_cache.POPULAR_BUILD,
            ranking_cache.TOP_KEY, ranking_cache.TOP_BUILD)
    if not all(":test:" in key for key in keys):
        pytest.exit("Ranking tests require private keys.", returncode=2)
    sentinel = redis_key("authors", "test", uuid4().hex)
    monkeypatch.setattr(ranking_cache, "invalidate", _guard_rankings)
    try:
        redis.set(sentinel, "unchanged", ex=300)
        yield redis, keys
        assert redis.get(sentinel) == "unchanged"
    finally:
        redis.delete(*keys, sentinel)


@pytest.fixture(autouse=True)
def _isolate_celery_from_real_broker(monkeypatch):
    # Celery lets these variables override broker_url/result_backend from the config,
    # and the engine container sets them. Tests must never publish to the real broker.
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_RESULT_BACKEND", raising=False)


@pytest.fixture
def app():
    app = create_app("testing")
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def socket_client(app):
    client = socketio.test_client(app)
    yield client
    if client.is_connected():
        client.disconnect()


@pytest.fixture
def make_app(monkeypatch):
    """Build a testing app with selected config values overridden."""

    def _make(**overrides):
        from app.config import engine_options_for

        for key, value in overrides.items():
            monkeypatch.setattr(TestingConfig, key, value)
        if "SQLALCHEMY_DATABASE_URI" in overrides:
            monkeypatch.setattr(
                TestingConfig,
                "SQLALCHEMY_ENGINE_OPTIONS",
                engine_options_for(overrides["SQLALCHEMY_DATABASE_URI"]),
            )
        return create_app("testing")

    return _make


# --- Database ---------------------------------------------------------------


def _assert_is_test_database() -> str:
    name = make_url(TEST_DATABASE_URI).database or ""
    if not name.endswith("_test"):
        pytest.exit(
            "TEST_DATABASE_URL must point to a database whose name ends with '_test'.",
            returncode=2,
        )
    return name


def _verify_test_connection(connection, expected: str) -> None:
    try:
        actual = connection.exec_driver_sql("SELECT current_database()").scalar_one()
    except SQLAlchemyError:
        pytest.exit("Cannot verify PostgreSQL test database identity.", returncode=2)
    if not isinstance(actual, str) or not actual.endswith("_test") or actual != expected:
        pytest.exit("Connected database does not match the configured test database.", returncode=2)


def _upgrade_test_database(engine, expected: str) -> None:
    # migrations/env.py opens its own connection on this engine. Check every
    # such connection before Alembic can use it, then end the SELECT's autobegin.
    def verify(connection):
        _verify_test_connection(connection, expected)
        connection.rollback()

    event.listen(engine, "engine_connect", verify)
    try:
        flask_migrate.upgrade()
    finally:
        event.remove(engine, "engine_connect", verify)


@pytest.fixture(scope="session")
def _migrated_test_database():
    """Apply all Alembic migrations to the test database once per session."""
    if not USES_POSTGRES:
        pytest.skip("Database tests need PostgreSQL (set TEST_DATABASE_URL).")
    expected = _assert_is_test_database()
    migration_app = create_app("testing")
    with migration_app.app_context():
        try:
            _upgrade_test_database(db.engine, expected)
        finally:
            db.engine.dispose()


def _truncate_all_tables() -> None:
    expected = _assert_is_test_database()
    connection = db.session.connection()
    _verify_test_connection(connection, expected)
    tables = ", ".join(f'"{table.name}"' for table in db.metadata.sorted_tables)
    connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    db.session.commit()


@pytest.fixture
def database(app, _migrated_test_database):
    """Empty, migrated test database inside an application context."""
    with app.app_context():
        try:
            _truncate_all_tables()
            yield db
        finally:
            db.session.rollback()
            db.session.remove()
            db.engine.dispose()


# --- Users, locations and tokens --------------------------------------------


@pytest.fixture
def make_user(database):
    counter = itertools.count(1)

    def _make(role: UserRole = UserRole.ANGLER, password: str = TEST_PASSWORD, **fields) -> User:
        number = next(counter)
        values = {
            "first_name": "Test",
            "last_name": f"{role.value.title()} {number}",
            "email": f"{role.value.lower()}{number}@test.example",
            "date_of_birth": date(1990, 1, 1),
            "gender": Gender.OTHER,
            "country": "Serbia",
            "street": "Test street",
            "street_number": str(number),
            "role": role,
            **fields,
        }
        user = User(**values)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture
def admin_user(make_user) -> User:
    return make_user(UserRole.ADMIN)


@pytest.fixture
def author_user(make_user) -> User:
    return make_user(UserRole.AUTHOR)


@pytest.fixture
def angler_user(make_user) -> User:
    return make_user(UserRole.ANGLER)


@pytest.fixture
def fish_species(database) -> FishSpecies:
    species = FishSpecies(name="Northern pike", scientific_name="Esox lucius")
    db.session.add(species)
    db.session.commit()
    return species


@pytest.fixture
def make_location(database, fish_species):
    counter = itertools.count(1)

    def _make(author: User, **fields) -> FishingLocation:
        number = next(counter)
        values = {
            "author": author,
            "name": f"Test location {number}",
            "latitude": Decimal("44.786600"),
            "longitude": Decimal("20.448900"),
            "water_type": WaterType.RIVER,
            "recommended_season": Season.AUTUMN,
            "recommended_time_of_day": TimeOfDay.MORNING,
            "recommended_duration_hours": Decimal("4.0"),
            "difficulty": Difficulty.MEDIUM,
            "recommended_anglers": 2,
            "fish_species": [fish_species],
            "tags": ["test"],
            **fields,
        }
        location = FishingLocation(**values)
        db.session.add(location)
        db.session.commit()
        return location

    return _make


@pytest.fixture
def location(make_location, author_user) -> FishingLocation:
    """A location owned by `author_user`."""
    return make_location(author_user)


@pytest.fixture
def auth_headers(database):
    """auth_headers(user) -> {"Authorization": "Bearer <token>"} for test requests."""

    def _headers(user: User, **token_kwargs) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token_for(user, **token_kwargs)}"}

    return _headers
