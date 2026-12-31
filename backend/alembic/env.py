"""Offline SQL, isolated rehearsal and a single bounded development upgrade."""
from alembic import context
from alembic.util import CommandError

from app import models  # noqa: F401 - register all mappings
from app.core.config import Settings
from app.core.database import Base
from app.core.development_upgrade import apply_development
from app.core.migration_review import inventory, operation, verify_schema
from app.core.migration_target import DEVELOPMENT, TargetError, verified_connection

target_metadata = Base.metadata


def run_online() -> None:
    arguments = context.get_x_argument()
    options = context.config.cmd_opts
    action = options.cmd[0].__name__ if options and options.cmd else ""
    revision = getattr(options, "revision", None)
    expected = operation(arguments, action, revision)
    inventory()
    settings = Settings()

    def migrate(connection):
        context.configure(connection=connection, target_metadata=target_metadata,
                          compare_server_default=True)
        with context.begin_transaction():
            context.run_migrations()

    if tuple(arguments) == DEVELOPMENT:
        apply_development(settings, migrate)
        return
    with verified_connection(arguments, settings, read_only=expected is None) as connection:
        verify_schema(connection, expected, lock=expected is not None)
        migrate(connection)
        if expected:
            verify_schema(connection, revision)
            connection.commit()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    try:
        run_online()
    except TargetError as error:
        raise CommandError(str(error)) from None
    except Exception:
        raise CommandError("Migration failed. Check target and schema.") from None
