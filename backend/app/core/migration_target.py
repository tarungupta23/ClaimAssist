"""Explicit, verified Neon targets for Alembic and isolated tests."""
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager

from pydantic import SecretStr
from sqlalchemy import Connection, make_url

from app.core.config import Settings
from app.core.database import build_engine

DEVELOPMENT = ("target=development",)
TEST = ("target=migration-test",)
INITIAL = "eb06819c63cc"
CLAIMS = "ae636941ade2"
HISTORY = "b741ec68d309"
SEARCH = "d4b32790ac61"
EXTRACTION = "f630c47db291"
VERIFICATION = "a65be47209cf"


class TargetError(ValueError):
    """Safe to display without any driver or URL diagnostics."""


def _endpoint(secret: SecretStr | None, *, direct: bool = False) -> str:
    if not secret:
        raise TargetError("Missing migration or comparison setting.")
    try:
        url = make_url(secret.get_secret_value())
        host = (url.host or "").lower()
        label = host.split(".")[0]
        if (
            url.drivername not in {"postgresql", "postgresql+psycopg"}
            or not re.fullmatch(r"ep-[a-z0-9-]+(?:\.[a-z0-9-]+)+\.neon\.tech", host)
            or not (url.username and url.password and url.database)
            or url.port not in (None, 5432)
            or url.query.keys() - {"sslmode", "channel_binding"}
            or url.query.get("sslmode") not in ("require", "verify-ca", "verify-full")
            or url.query.get("channel_binding", "prefer") not in ("require", "prefer")
            or (direct and label.endswith("-pooler"))
        ):
            raise ValueError
        return label.removesuffix("-pooler")
    except Exception:
        raise TargetError("Invalid Neon configuration. Check TLS and direct access.") from None


def migration_url(arguments: list[str], settings: Settings) -> SecretStr:
    if tuple(arguments) not in (DEVELOPMENT, TEST):
        raise TargetError("Specify exactly one supported migration target.")
    if any(os.getenv(key) for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGHOST")):
        raise TargetError("Clear external database routing overrides.")
    test = settings.migration_test_database_url
    endpoint = _endpoint(test, direct=True)
    development = {_endpoint(settings.database_url), _endpoint(settings.direct_database_url)}
    if endpoint in development:
        raise TargetError("Test endpoint conflicts with development.")
    if tuple(arguments) == DEVELOPMENT:
        if settings.app_env != "development" or "app_env" not in settings.model_fields_set:
            raise TargetError("Explicit development environment required.")
        direct = settings.direct_database_url
        pooled = settings.database_url
        _endpoint(direct, direct=True)
        assert direct and pooled
        app = make_url(pooled.get_secret_value())
        if (len(development) != 1 or not app.host.split(".")[0].endswith("-pooler")
                or app.database != make_url(direct.get_secret_value()).database):
            raise TargetError("Development connection mapping is inconsistent.")
        expected_branch(arguments, settings)
        return direct
    assert test is not None
    return test


def expected_branch(arguments: list[str], settings: Settings) -> SecretStr:
    dev = settings.development_branch_id
    test = settings.migration_test_branch_id
    if any(not value or not value.get_secret_value().strip() for value in (dev, test)):
        raise TargetError("Both expected branch identities are required.")
    if dev == test:
        raise TargetError("Branch identities must be distinct.")
    assert dev and test
    return dev if tuple(arguments) == DEVELOPMENT else test


def development_operation(action: str, revision: str | None) -> None:
    if (action, revision) != ("upgrade", CLAIMS):
        raise TargetError("Only the reviewed incremental development upgrade is permitted.")


@contextmanager
def verified_connection(arguments: list[str], settings: Settings, *,
                        read_only: bool = False, pooled: bool = False,
                        consistent: bool = False) -> Iterator[Connection]:
    """Check the server on the very transaction used by the caller. Roll back by default."""
    secret = migration_url(arguments, settings)
    if pooled:
        if tuple(arguments) != DEVELOPMENT or not read_only or not settings.database_url:
            raise TargetError("Pooled verification is limited to read-only development checks.")
        secret = settings.database_url
    expected = expected_branch(arguments, settings)
    engine = build_engine(secret, direct=True)
    try:
        with engine.connect() as connection:
            if read_only:
                connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                                           if consistent else "SET TRANSACTION READ ONLY")
            try:
                actual = connection.exec_driver_sql(
                    "SELECT pg_catalog.current_setting('neon.branch_id', true)"
                ).scalar_one()
            except Exception:
                raise TargetError("Server branch identity unavailable.") from None
            if not actual or actual != expected.get_secret_value():
                raise TargetError("Server branch identity missing or mismatched.")
            database = connection.exec_driver_sql("SELECT current_database()").scalar_one()
            if database != make_url(secret.get_secret_value()).database:
                raise TargetError("Unexpected logical database.")
            yield connection
    finally:
        engine.dispose()
