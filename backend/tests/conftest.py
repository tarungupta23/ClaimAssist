import psycopg
import pytest


@pytest.fixture(autouse=True)
def offline_connection_guard(request, monkeypatch):
    """A missed mock must never open a PostgreSQL connection in an ordinary test."""
    if request.config.getoption("--live-target") == "migration-test" and request.path.name.endswith("_live.py"):
        return

    def forbidden(*args, **kwargs):
        pytest.fail("Database connection blocked outside the explicit isolated suite")

    monkeypatch.setattr(psycopg, "connect", forbidden)


def pytest_addoption(parser):
    parser.addoption(
        "--live-target", choices=["migration-test"], default=None,
        help="Explicitly enable the isolated PostgreSQL rehearsal tests.",
    )
