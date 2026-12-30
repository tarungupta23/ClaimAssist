import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pydantic import SecretStr
from sqlalchemy import Engine, MetaData, create_engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

# Driver and pool diagnostics can contain private connection details.
for name in ("psycopg", "sqlalchemy.pool", "sqlalchemy.engine"):
    logging.getLogger(name).setLevel(logging.CRITICAL + 1)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    })


class DatabaseUnavailable(Exception):
    """Safe boundary for configuration and driver failures."""


def build_engine(secret: SecretStr | None, *, direct: bool = False) -> Engine:
    if not secret:
        raise DatabaseUnavailable()
    try:
        url = make_url(secret.get_secret_value())
        if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.host:
            raise ValueError
        options = (
            dict(poolclass=NullPool) if direct else
            dict(pool_size=2, max_overflow=0, pool_timeout=5, pool_pre_ping=True)
        )
        return create_engine(
            url.set(drivername="postgresql+psycopg"),
            connect_args={"connect_timeout": 10},
            hide_parameters=True,
            **options,
        )
    except (ValueError, TypeError, SQLAlchemyError):
        raise DatabaseUnavailable() from None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = None
    app.state.sessions = None
    try:
        engine = build_engine(app.state.database_url)
        app.state.sessions = sessionmaker(engine, expire_on_commit=False)
    except DatabaseUnavailable:
        pass  # Liveness remains available even with incomplete configuration.
    try:
        yield
    finally:
        app.state.sessions = None
        if engine is not None:
            engine.dispose()


def get_db(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] | None = request.app.state.sessions
    if factory is None:
        raise DatabaseUnavailable()
    try:
        with factory() as session:
            yield session
    except SQLAlchemyError:
        raise DatabaseUnavailable() from None
