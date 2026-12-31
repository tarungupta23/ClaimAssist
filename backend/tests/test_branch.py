from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from app.core import migration_target as guard
from app.core.config import Settings
from tests.test_migrations import TARGET, synthetic
from tests.test_postgres_live import live_arguments


@pytest.fixture
def guarded(monkeypatch):
    for name in ("PGOPTIONS", "PGHOST", "PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None, database_url=synthetic("primary-pooler"),
                        direct_database_url=synthetic("primary"),
                        migration_test_database_url=synthetic("isolated"),
                        development_branch_id=SecretStr("development-fixture"),
                        migration_test_branch_id=SecretStr("expected"))
    engine = MagicMock()
    monkeypatch.setattr(guard, "build_engine", engine)
    connection = engine.return_value.connect.return_value.__enter__.return_value
    return settings, engine, connection


def test_missing_branch(guarded):
    settings, engine, _ = guarded
    settings.migration_test_branch_id = None
    with pytest.raises(guard.TargetError):
        with guard.verified_connection(TARGET, settings):
            pytest.fail("Unverified connection released")
    engine.assert_not_called()


@pytest.mark.parametrize("identity", [None, "", "wrong", "expected ", RuntimeError("private")])
def test_reject_unverified(guarded, identity):
    settings, engine, connection = guarded
    result = connection.exec_driver_sql.return_value.scalar_one
    if isinstance(identity, Exception):
        result.side_effect = identity
    else:
        result.return_value = identity
    with pytest.raises(guard.TargetError) as error:
        with guard.verified_connection(TARGET, settings) as db:
            db.commit()
    assert "private" not in str(error.value)
    connection.commit.assert_not_called()
    connection.exec_driver_sql.assert_called_once()
    engine.return_value.dispose.assert_called_once()


def test_checked_connection_is_used(guarded):
    settings, engine, connection = guarded
    connection.exec_driver_sql.return_value.scalar_one.side_effect = ["expected", "fixture"]
    with guard.verified_connection(TARGET, settings) as db:
        assert db is connection
    branch, database = connection.exec_driver_sql.call_args_list
    assert "neon.branch_id" in branch.args[0]
    assert "current_database()" in database.args[0]
    engine.return_value.connect.assert_called_once()


def test_wrong_logical_database(guarded):
    settings, _, connection = guarded
    connection.exec_driver_sql.return_value.scalar_one.side_effect = ["expected", "wrong"]
    with pytest.raises(guard.TargetError):
        with guard.verified_connection(TARGET, settings):
            pytest.fail("Wrong logical database accepted")
    connection.commit.assert_not_called()


def test_offline_driver_guard():
    import psycopg
    with pytest.raises(pytest.fail.Exception, match="Database connection blocked"):
        psycopg.connect("invalid-test-dsn")


def test_live_requires_explicit_target():
    with pytest.raises(pytest.skip.Exception):
        live_arguments(None)
    assert live_arguments("migration-test") == TARGET
