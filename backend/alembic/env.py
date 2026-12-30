"""Load migration metadata without putting a URL in Alembic configuration."""
from hashlib import sha256
from pathlib import Path

from alembic import context
from alembic.util import CommandError
from sqlalchemy import Connection

from app.core.config import Settings
from app.core.database import Base
from app.core.migration_target import (
    DEVELOPMENT, INITIAL, TargetError, development_operation, verified_connection,
)

from app import models  # noqa: F401 - register mappings on the shared Base

target_metadata = Base.metadata


def guard_test_rehearsal(connection: Connection, action: str) -> None:
    """Allow the initial rehearsal only on an empty, known schema."""
    if action not in ("upgrade", "downgrade"):
        return
    if not connection.exec_driver_sql("SELECT current_schema() = 'public'").scalar_one():
        raise TargetError("Unexpected migration schema.")
    tables = set(connection.exec_driver_sql("""
        SELECT relname FROM pg_class JOIN pg_namespace ON relnamespace = pg_namespace.oid
        WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
        AND relkind NOT IN ('i', 'I')
    """).scalars())
    tracking = {"alembic_version"}
    if action == "upgrade" and tables in (set(), tracking):
        if tables and connection.exec_driver_sql("SELECT count(*) FROM alembic_version").scalar_one():
            raise TargetError("Unexpected revision history.")
        return
    if tables != tracking | {"users", "audit_logs", "auth_sessions"}:
        raise TargetError("Unexpected objects before migration.")
    connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    connection.exec_driver_sql(
        "LOCK TABLE users, audit_logs, auth_sessions, alembic_version IN ACCESS EXCLUSIVE MODE"
    )
    if list(connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()) != [
        "eb06819c63cc"
    ]:
        raise TargetError("Unexpected revision before migration.")
    if connection.exec_driver_sql("""
        SELECT EXISTS (SELECT FROM users) OR EXISTS (SELECT FROM audit_logs)
            OR EXISTS (SELECT FROM auth_sessions)
    """).scalar_one():
        raise TargetError("Refusing migration with retained records.")
    if action == "downgrade":
        # Refuse extra dependencies even when PostgreSQL would remove them implicitly.
        counts = connection.exec_driver_sql("""
            SELECT count(*) FILTER (WHERE contype='f'), count(*) FILTER (WHERE contype='c'),
                   count(*) FILTER (WHERE contype='p'), count(*) FILTER (WHERE contype='u')
            FROM pg_constraint WHERE connamespace='public'::regnamespace
        """).one()
        if tuple(counts) != (3, 9, 4, 2) or connection.exec_driver_sql("""
            SELECT EXISTS (SELECT FROM pg_trigger WHERE NOT tgisinternal)
                OR EXISTS (SELECT FROM pg_event_trigger)
                OR EXISTS (SELECT FROM pg_policy)
                OR EXISTS (SELECT FROM pg_rewrite WHERE ev_class IN
                    ('users'::regclass, 'audit_logs'::regclass, 'auth_sessions'::regclass))
        """).scalar_one():
            raise TargetError("Unexpected dependencies before downgrade.")


def guard_development_upgrade(connection: Connection) -> None:
    # Normalize line endings so a Windows checkout can use the reviewed file.
    revisions = list((Path(__file__).parent / "versions").glob("*.py"))
    if len(revisions) != 1 or not revisions[0].name.startswith(INITIAL + "_"):
        raise TargetError("Unexpected revision inventory.")
    digest = sha256(revisions[0].read_text(encoding="utf8").encode()).hexdigest()
    if digest != "743dcee30879f502c0f8a44ec8ee91be43b5b501f549a15589a0deeceb6eb0bd":
        raise TargetError("Initial revision differs from the reviewed file.")
    if not connection.exec_driver_sql("""
        SELECT current_schema() = 'public'
          AND has_schema_privilege('public', 'USAGE')
          AND has_schema_privilege('public', 'CREATE')
          AND EXISTS (SELECT FROM pg_extension WHERE extname='vector')
          AND NOT EXISTS (SELECT FROM pg_extension WHERE extname NOT IN ('vector','plpgsql'))
          AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname !~ '^pg_'
                          AND nspname NOT IN ('public','information_schema'))
          AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace)
          AND NOT EXISTS (SELECT FROM pg_constraint WHERE connamespace='public'::regnamespace)
          AND NOT EXISTS (SELECT FROM pg_event_trigger)
          AND NOT EXISTS (SELECT FROM pg_default_acl
                          WHERE defaclnamespace='public'::regnamespace
                            AND defaclrole=current_user::regrole)
          AND NOT EXISTS (
              SELECT FROM pg_depend d
              WHERE d.refclassid='pg_namespace'::regclass AND d.refobjid='public'::regnamespace
                AND d.classid NOT IN ('pg_default_acl'::regclass, 'pg_extension'::regclass)
                AND NOT EXISTS (SELECT FROM pg_depend e WHERE e.classid=d.classid
                                AND e.objid=d.objid AND e.deptype='e')
          )
    """).scalar_one():
        raise TargetError("Development must have an empty, authorized public schema.")


def run_online() -> None:
    arguments = context.get_x_argument()
    options = context.config.cmd_opts
    action = options.cmd[0].__name__ if options and options.cmd else ""
    development = tuple(arguments) == DEVELOPMENT
    if development:
        development_operation(action, getattr(options, "revision", None))
    inspection = action in ("current", "check")
    with verified_connection(arguments, Settings(), read_only=inspection) as connection:
        if development:
            if action == "upgrade":
                guard_development_upgrade(connection)
        else:
            guard_test_rehearsal(connection, action)
        # Identity lookup already began this transaction. Commit only after success.
        context.configure(connection=connection, target_metadata=target_metadata,
                          compare_server_default=True)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=target_metadata,
                      literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    try:
        run_online()
    except TargetError as error:
        raise CommandError(str(error)) from None
    except Exception:
        raise CommandError("Migration failed. Check direct access and revision settings.") from None
