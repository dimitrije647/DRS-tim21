"""Exercise destructive fixture boundaries without connecting to synthetic targets."""

from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError

from app.extensions import db
from tests import conftest as fixtures


def identity(actual):
    connection = Mock()
    connection.exec_driver_sql.return_value.scalar_one.return_value = actual
    return connection


def test_preflight_requires_test_suffix(monkeypatch):
    monkeypatch.setattr(fixtures, "TEST_DATABASE_URI", "postgresql+psycopg://localhost/example")
    with pytest.raises(pytest.exit.Exception, match="TEST_DATABASE_URL"):
        fixtures._assert_is_test_database()


@pytest.mark.parametrize("actual", ["example", "other_test", "", None, "query failed"])
def test_unverified_connection_never_truncates(monkeypatch, actual):
    monkeypatch.setattr(fixtures, "TEST_DATABASE_URI", "postgresql+psycopg://localhost/example_test")
    connection = identity(actual)
    if actual == "query failed":
        connection.exec_driver_sql.side_effect = OperationalError("private-url", {}, None)
    session = Mock()
    session.connection.return_value = connection
    monkeypatch.setattr(fixtures.db, "session", session)
    with pytest.raises(pytest.exit.Exception) as failure:
        fixtures._truncate_all_tables()
    assert "private-url" not in str(failure.value)
    connection.exec_driver_sql.assert_called_once_with("SELECT current_database()")
    connection.execute.assert_not_called()
    session.execute.assert_not_called()
    session.commit.assert_not_called()


def test_dbname_override_cannot_bypass_preflight(monkeypatch):
    url = "postgresql+psycopg://localhost/example_test?dbname=example_other"
    monkeypatch.setattr(fixtures, "TEST_DATABASE_URI", url)
    engine = create_engine(url)  # generate driver arguments only, never connect
    actual = engine.dialect.create_connect_args(engine.url)[1]["dbname"]
    expected = fixtures._assert_is_test_database()
    assert expected == "example_test" and actual == "example_other"
    with pytest.raises(pytest.exit.Exception, match="does not match"):
        fixtures._verify_test_connection(identity(actual), expected)


@pytest.mark.parametrize("actual", ["other_test", "example", "example_test"])
def test_migration_checks_connection_opened_inside_upgrade(monkeypatch, actual):
    # A local stand-in lets the real SQLAlchemy engine_connect event run
    # before the migration body without issuing any PostgreSQL DDL.
    engine = create_engine("sqlite://")
    migration = Mock()
    checks = []

    @event.listens_for(engine, "connect")
    def install_identity(connection, record):
        connection.create_function("current_database", 0, lambda: actual)

    @event.listens_for(engine, "before_cursor_execute")
    def record_query(connection, cursor, statement, *args):
        checks.append((connection, statement))

    def upgrade():
        with engine.connect() as connection:
            assert not connection.in_transaction()
            migration(connection)

    monkeypatch.setattr(fixtures.flask_migrate, "upgrade", upgrade)
    try:
        if actual == "example_test":
            fixtures._upgrade_test_database(engine, "example_test")
            migration.assert_called_once_with(checks[0][0])
        else:
            with pytest.raises(pytest.exit.Exception, match="does not match"):
                fixtures._upgrade_test_database(engine, "example_test")
            migration.assert_not_called()
        # Listener is scoped to upgrade even when verification fails.
        with engine.connect():
            pass
        assert [statement for _, statement in checks] == ["SELECT current_database()"]
    finally:
        engine.dispose()


@fixtures.requires_postgres
def test_live_database_identity(app):
    expected = fixtures._assert_is_test_database()
    with app.app_context(), db.engine.connect() as connection:
        fixtures._verify_test_connection(connection, expected)
        assert connection.exec_driver_sql("SELECT current_database()").scalar_one() == expected
