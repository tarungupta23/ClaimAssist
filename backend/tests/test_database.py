from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.database import build_engine
from app.main import create_app

FAILURE = {"status": "unhealthy", "database": "unavailable"}


def offline_app(value=None):
    return create_app(Settings(_env_file=None, database_url=value, direct_database_url=None))


@pytest.mark.parametrize("value", [None, "invalid-private-marker"])
def test_missing_or_invalid_url(value, caplog):
    with TestClient(offline_app(value)) as client:
        response = client.get("/health/db")
        assert response.status_code == 503
        assert response.json() == FAILURE
        assert client.get("/health").status_code == 200
    assert "private-marker" not in caplog.text


@pytest.mark.parametrize("failure", [False, True])
def test_readiness_and_cleanup(failure, caplog):
    engine = MagicMock()
    session = MagicMock()
    if failure:
        session.scalar.side_effect = OperationalError(None, None, Exception("private-marker"))
    else:
        session.scalar.return_value = 1
    with patch("app.core.database.build_engine", return_value=engine), patch(
        "app.core.database.sessionmaker"
    ) as factory:
        context = factory.return_value.return_value
        context.__enter__.return_value = session
        with TestClient(offline_app()) as client:
            assert client.get("/health").status_code == 200
            factory.return_value.assert_not_called()
            response = client.get("/health/db")
            assert response.status_code == (503 if failure else 200)
            expected = FAILURE if failure else {"status": "healthy", "database": "connected"}
            assert response.json() == expected
            assert str(session.scalar.call_args.args[0]) == "SELECT 1"
            context.__exit__.assert_called_once()
        engine.dispose.assert_called_once()
    assert "private-marker" not in caplog.text


def test_driver_and_options_without_connecting():
    from sqlalchemy import URL

    params = {"sslmode": "require", "channel_binding": "require"}
    url = URL.create("postgresql", host="invalid", query=params)
    engine = build_engine(SecretStr(str(url)), direct=True)
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.query == params
        assert isinstance(engine.pool, NullPool)
    finally:
        engine.dispose()
