"""Explicit PostgreSQL acceptance runner. Never accepts a database name or URL."""
import re
import sys
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.migration_review import inventory, verify_schema
from app.core.migration_target import (
    CLAIMS, HISTORY, INITIAL, SEARCH, EXTRACTION, VERIFICATION, TEST, TargetError, verified_connection,
)
from app.main import create_app
from app.schemas.auth import RegistrationRequest
from app.services.auth_service import RegistrationLimiter, register_applicant
from tests.test_admin_live import exercise as accounts
from tests.test_intake_live import exercise as intake
from tests.test_postgres_live import assert_empty


def require(ok):
    if not ok:
        raise TargetError("Acceptance invariant failed.")


def validate_name(name, existing):
    require(re.fullmatch(r"ca_accept_[0-9a-f]{32}", name) and name not in existing)


def identity(conn, name):
    return conn.exec_driver_sql("""
        SELECT oid FROM pg_database WHERE datname=%s AND datdba=current_user::regrole
        AND NOT datistemplate
    """, (name,)).scalar_one()


def empty_database(conn):
    require(conn.exec_driver_sql("""
        SELECT NOT EXISTS (SELECT FROM pg_namespace WHERE nspname !~ '^pg_'
            AND nspname NOT IN ('information_schema','public'))
        AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace)
        AND NOT EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace)
        AND NOT EXISTS (SELECT FROM pg_type WHERE typnamespace='public'::regnamespace)
        AND NOT EXISTS (SELECT FROM pg_extension WHERE extname <> 'plpgsql')
        AND NOT EXISTS (SELECT FROM pg_largeobject_metadata)
        AND NOT EXISTS (SELECT FROM pg_event_trigger)
    """).scalar_one())


def upgrade(conn, fresh):
    inventory()
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "alembic"))
    require(scripts.get_heads() == [VERIFICATION])
    require([r.revision for r in scripts.walk_revisions()] == [VERIFICATION, EXTRACTION, SEARCH, HISTORY, CLAIMS, INITIAL])

    def steps(current, context):
        require(current == (() if fresh else (HISTORY,)))
        # Same revision planner used by Alembic's upgrade command.
        return scripts._upgrade_revs(HISTORY, current)

    with EnvironmentContext(Config(), scripts, fn=steps, destination_rev=HISTORY) as env:
        env.configure(connection=conn)
        env.run_migrations()


def seed(conn, scope):
    # The real registration service owns the scoped unique key and account audit.
    data = RegistrationRequest(email="applicant01@example.test", password=token_urlsafe(36))
    with Session(conn, join_transaction_mode="create_savepoint") as db:
        register_applicant(db, data, ip="127.0.0.1", scope=scope, limiter=RegistrationLimiter())
    rows = conn.exec_driver_sql("""
        SELECT sha256(convert_to(to_jsonb(u)::text,'UTF8')),
               sha256(convert_to(to_jsonb(a)::text,'UTF8'))
        FROM users u JOIN audit_logs a ON a.subject_user_id=u.id AND a.scope_id=u.scope_id
        WHERE u.scope_id=%s AND u.email=%s AND u.role='applicant' AND u.active
          AND a.event_code='account_created'
    """, (scope, data.email)).one()
    counts = tuple(conn.exec_driver_sql("""
        SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM audit_logs),
          (SELECT count(*) FROM auth_sessions), (SELECT count(*) FROM policies),
          (SELECT count(*) FROM claims), (SELECT count(*) FROM claim_documents),
          (SELECT count(*) FROM business_events), (SELECT count(*) FROM claim_revisions)
    """).one())
    require(counts == (1, 1, 0, 0, 0, 0, 0, 0))
    print("Seed counts", counts, flush=True)
    return tuple(rows)


def exercise(conn, settings):
    empty_database(conn)
    print("Fresh catalog verified", flush=True)
    conn.exec_driver_sql("CREATE EXTENSION vector")
    upgrade(conn, True)
    verify_schema(conn, HISTORY)
    assert_empty(conn)
    print("Head verified, eight empty tables, vector", conn.exec_driver_sql(
        "SELECT extversion FROM pg_extension WHERE extname='vector'").scalar_one(), flush=True)
    scope = uuid4()
    trial = conn.begin_nested()
    first = seed(conn, scope)
    upgrade(conn, False)
    require(first == seed(conn, scope))
    trial.rollback()
    assert_empty(conn)
    print("Identical rows and seed rollback verified", flush=True)
    with TestClient(create_app(Settings(_env_file=None, auth_enabled=False,
                                       database_url=settings.migration_test_database_url))) as client:
        for route in ("/health", "/health/db"):
            require(client.get(route).status_code == 200)
    print("Startup and health passed", flush=True)
    with Session(conn, join_transaction_mode="create_savepoint") as db:
        accounts(db, conn, uuid4(), settings, list(TEST))
    print("Registration, authentication and administration passed", flush=True)
    with TemporaryDirectory() as folder:
        with Session(conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as db:
            intake(db, Path(folder))
        result = tuple(conn.exec_driver_sql("""
            SELECT (SELECT count(*) FROM policies WHERE verified_at IS NOT NULL),
                   (SELECT count(*) FROM claims WHERE reviewer_id IS NOT NULL),
                   (SELECT count(*) FROM claim_documents),
                   (SELECT count(*) FROM claim_revisions WHERE origin='submission'),
                   (SELECT count(*) FROM business_events WHERE event_code='submitted'),
                   (SELECT count(*) FROM business_events WHERE event_code='assigned')
        """).one())
        print("Policy, assigned claims, documents, revisions, submissions, assignments", result, flush=True)
        require(result == (1, 3, 9, 3, 3, 3))
    require(not Path(folder).exists())
    print("Temporary storage removed", flush=True)


def run(settings, *, scenario=exercise):
    inventory()
    name = "ca_accept_" + uuid4().hex
    with verified_connection(list(TEST), settings) as control:
        existing = set(control.exec_driver_sql("SELECT datname FROM pg_database").scalars())
        validate_name(name, existing)
        require(control.exec_driver_sql(
            "SELECT rolcreatedb FROM pg_roles WHERE rolname=current_user").scalar_one())
        control.rollback()
        control.execution_options(isolation_level="AUTOCOMMIT")
        control.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
        oid = identity(control, name)
    print("Created new logical database", flush=True)
    url = make_url(settings.migration_test_database_url.get_secret_value()).set(database=name)
    temp = settings.model_copy(update={
        "migration_test_database_url": SecretStr(url.render_as_string(hide_password=False))
    })
    try:
        with verified_connection(list(TEST), temp) as conn:
            require(identity(conn, name) == oid)
            outer = conn.get_transaction()
            scenario(conn, temp)
            require(outer.is_active)
            outer.rollback()
    finally:
        with verified_connection(list(TEST), temp, read_only=True) as check:
            require(identity(check, name) == oid)
            empty_database(check)
        with verified_connection(list(TEST), settings) as control:
            validate_name(name, existing)
            require(identity(control, name) == oid)
            require(not control.exec_driver_sql(
                "SELECT EXISTS(SELECT FROM pg_stat_activity WHERE datid=%s)", (oid,)
            ).scalar_one())
            control.rollback()
            control.execution_options(isolation_level="AUTOCOMMIT")
            control.exec_driver_sql(f'DROP DATABASE "{name}"')
            remaining = set(control.exec_driver_sql("SELECT datname FROM pg_database").scalars())
            require(remaining == existing)
        print("Fresh empty catalog rechecked. Temporary database removed. Original database list intact.")


if __name__ == "__main__":
    if sys.argv[1:] != ["--create-temporary-on-migration-test"] or not __debug__:
        raise SystemExit("Explicit isolated acceptance option and assertions required.")
    try:
        run(Settings())
    except Exception as exc:
        import traceback
        lines = [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
                 if Path(f.filename).name in ("acceptance.py", "test_admin_live.py", "test_intake_live.py")]
        print("Stopped", type(exc).__name__, getattr(getattr(exc, "orig", None), "sqlstate", None), lines)
        raise SystemExit(1) from None
