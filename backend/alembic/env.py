"""Load migration metadata without putting a URL in Alembic configuration."""
from alembic import context
from alembic.util import CommandError

from app.core.config import Settings
from app.core.database import Base, build_engine

# Import future model modules here to register their tables before autogeneration.
target_metadata = Base.metadata


def run_online() -> None:
    engine = build_engine(Settings().direct_database_url, direct=True)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=target_metadata,
                      literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    try:
        run_online()
    except Exception:
        raise CommandError("Migration failed. Check direct access and revision settings.") from None
