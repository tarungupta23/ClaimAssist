"""Development migration controls with synthetic settings and no network access."""
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from app.core import migration_target as guard
from app.core.config import Settings
from tests.test_migrations import synthetic

DEV = ["target=development"]


@pytest.fixture
def settings(monkeypatch):
    for key in ("PGHOST", "PGHOSTADDR", "PGOPTIONS", "PGSERVICE"):
        monkeypatch.delenv(key, raising=False)
    return Settings(_env_file=None, app_env="development",
                    database_url=synthetic("primary-pooler"),
                    direct_database_url=synthetic("primary"),
                    migration_test_database_url=synthetic("isolated"),
                    migration_test_branch_id=SecretStr("isolated-id"),
                    development_branch_id=SecretStr("private-dev-marker"))


def test_direct_only(settings):
    assert guard.migration_url(DEV, settings) is settings.direct_database_url
    assert guard.migration_url(["target=migration-test"], settings) is settings.migration_test_database_url
    assert "private-dev-marker" not in repr(settings)


@pytest.mark.parametrize("arguments", [[], DEV * 2, ["target=production"],
                                      DEV + ["target=migration-test"], ["target=unknown"]])
def test_explicit(arguments, settings):
    with pytest.raises(guard.TargetError):
        guard.migration_url(arguments, settings)


@pytest.mark.parametrize("field,value", [
    ("development_branch_id", None),
    ("development_branch_id", SecretStr("isolated-id")),
    ("migration_test_branch_id", None),
    ("direct_database_url", synthetic("primary-pooler")),
    ("direct_database_url", synthetic("different")),
    ("migration_test_database_url", synthetic("primary")),
    ("app_env", "production"),
])
def test_invalid_mapping(settings, field, value):
    setattr(settings, field, value)
    with pytest.raises(guard.TargetError):
        guard.migration_url(DEV, settings)


@pytest.mark.parametrize("action,revision", [
    ("downgrade", "base"), ("stamp", None), ("revision", None), ("ensure_version", None),
    ("upgrade", "head"), ("upgrade", "different"), ("upgrade", None), ("", None),
])
def test_refuse_operation(action, revision):
    with pytest.raises(guard.TargetError):
        guard.development_operation(action, revision)


@pytest.mark.parametrize("action,revision", [
    ("upgrade", guard.INITIAL), ("downgrade", guard.INITIAL), ("current", None), ("check", None)
])
def test_development_other_operations_blocked(action, revision):
    with pytest.raises(guard.TargetError):
        guard.development_operation(action, revision)


@pytest.mark.parametrize("identity", [None, "isolated-id", "wrong"])
def test_development_mismatch(settings, monkeypatch, identity):
    engine = MagicMock()
    monkeypatch.setattr(guard, "build_engine", engine)
    db = engine.return_value.connect.return_value.__enter__.return_value
    db.exec_driver_sql.return_value.scalar_one.return_value = identity
    with pytest.raises(guard.TargetError) as failure:
        with guard.verified_connection(DEV, settings):
            pytest.fail("Released unverified connection")
    assert "private-dev-marker" not in str(failure.value)
    db.commit.assert_not_called()
