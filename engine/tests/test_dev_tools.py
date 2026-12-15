"""Development seed command, dev-token command and production restrictions."""

import pytest
from flask_jwt_extended import decode_token
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app import create_app
from app.config import ProductionConfig
from app.extensions import db
from app.models.enums import UserRole
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.services.dev_seed import DEV_PASSWORD
from tests.conftest import TEST_DATABASE_URI, requires_postgres


def _counts() -> dict[str, int]:
    return {
        "users": db.session.scalar(select(func.count()).select_from(User)),
        "species": db.session.scalar(select(func.count()).select_from(FishSpecies)),
        "locations": db.session.scalar(select(func.count()).select_from(FishingLocation)),
    }


@requires_postgres
def test_tests_use_the_separate_test_database(database):
    name = db.session.scalar(select(func.current_database()))
    assert name.endswith("_test")
    assert make_url(TEST_DATABASE_URI).database == name


@requires_postgres
def test_seed_creates_expected_data(app, database):
    result = app.test_cli_runner().invoke(args=["seed-dev"])

    assert result.exit_code == 0, result.output
    roles = db.session.scalars(select(User.role)).all()
    assert roles.count(UserRole.ADMIN) == 1
    assert roles.count(UserRole.AUTHOR) == 2
    assert roles.count(UserRole.ANGLER) == 3
    counts = _counts()
    assert counts["locations"] >= 6
    assert counts["species"] >= 5

    locations = db.session.scalars(select(FishingLocation)).all()
    assert {location.author.role for location in locations} >= {UserRole.AUTHOR, UserRole.ADMIN}
    assert len({location.water_type for location in locations}) >= 3
    assert len({location.difficulty for location in locations}) == 3
    assert all(location.fish_species for location in locations)


@requires_postgres
def test_seed_is_idempotent(app, database):
    runner = app.test_cli_runner()
    runner.invoke(args=["seed-dev"])
    first = _counts()

    second_run = runner.invoke(args=["seed-dev"])

    assert second_run.exit_code == 0, second_run.output
    assert _counts() == first
    assert "users         created: 0" in second_run.output


@requires_postgres
def test_seed_preserves_existing_data(app, database, make_user):
    own_user = make_user(email="my.own@test.example")
    runner = app.test_cli_runner()
    runner.invoke(args=["seed-dev"])

    # A developer edits a seeded record; reseeding must not overwrite it.
    marko = db.session.scalar(select(User).where(User.email == "marko.author@example.com"))
    marko.first_name = "Changed"
    db.session.commit()
    runner.invoke(args=["seed-dev"])

    db.session.expire_all()
    assert db.session.get(User, own_user.id) is not None
    assert db.session.get(User, marko.id).first_name == "Changed"


@requires_postgres
def test_seeded_passwords_are_hashed(app, database):
    app.test_cli_runner().invoke(args=["seed-dev"])

    for user in db.session.scalars(select(User)):
        assert user.password_hash != DEV_PASSWORD
        assert user.check_password(DEV_PASSWORD)


@requires_postgres
def test_dev_token_for_seeded_user(app, database):
    runner = app.test_cli_runner()
    runner.invoke(args=["seed-dev"])

    result = runner.invoke(args=["dev-token", "MARKO.author@example.com", "--minutes", "15"])

    assert result.exit_code == 0, result.output
    payload = decode_token(result.output.strip())
    marko = db.session.scalar(select(User).where(User.email == "marko.author@example.com"))
    assert payload["sub"] == str(marko.id)
    assert payload["exp"] - payload["iat"] == 15 * 60


@requires_postgres
def test_dev_token_rejects_unknown_user_and_long_lifetime(app, database, angler_user):
    runner = app.test_cli_runner()

    unknown = runner.invoke(args=["dev-token", "nobody@test.example"])
    too_long = runner.invoke(args=["dev-token", angler_user.email, "--minutes", "600"])

    assert unknown.exit_code != 0
    assert "No user with email" in unknown.output
    assert too_long.exit_code != 0


@pytest.fixture
def production_app(monkeypatch):
    for name, value in {
        "SECRET_KEY": "test-production-secret",
        "JWT_SECRET_KEY": "test-production-jwt-secret",
        "DATABASE_URL": "postgresql+psycopg://user:pass@127.0.0.1:1/never_used",
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }.items():
        monkeypatch.setenv(name, value)
    # The Socket.IO object is shared by every app in this process; keep the Redis
    # message queue out of it so later tests can still use the Socket.IO test client.
    monkeypatch.setattr(ProductionConfig, "SOCKETIO_MESSAGE_QUEUE", None)
    return create_app("production")


@pytest.mark.parametrize("command", [["seed-dev"], ["dev-token", "admin@example.com"]])
def test_production_rejects_development_tools(production_app, command):
    result = production_app.test_cli_runner().invoke(args=command)

    assert result.exit_code != 0
    assert "development-only command" in result.output
    assert production_app.config["DEV_TOOLS_ENABLED"] is False


def test_production_requires_secrets(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")
