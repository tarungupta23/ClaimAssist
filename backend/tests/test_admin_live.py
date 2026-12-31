"""Run only on a verified empty migration-test branch. Never commit the outer transaction."""
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import tokens
from app.core.config import Settings
from app.core.migration_target import verified_connection
from app.models import AuditLog, AuthSession, User
from app.schemas.auth import RegistrationRequest
from app.services import admin_service as admin, session_service as sessions
from app.services.auth_service import RegistrationLimiter, register_applicant
from tests.test_auth_core import enabled
from tests.test_postgres_live import assert_empty, live_arguments


def test_admin_workflow(request):
    try:
        run_workflow(request)
    except Exception as error:
        # Avoid rendering SQL parameters, private hostnames or synthetic credentials.
        print(type(error).__name__, getattr(getattr(error, "orig", None), "sqlstate", None))
        pytest.fail("Isolated workflow failed", pytrace=False)


def run_workflow(request):
    target = live_arguments(request.config.getoption("--live-target"))
    scope = uuid4()
    settings = Settings()
    with verified_connection(target, settings) as connection:
        assert_empty(connection)
        outer = connection.get_transaction()
        assert outer and outer.is_active
        with Session(connection, join_transaction_mode="create_savepoint") as db:
            exercise(db, connection, scope, settings, target)
        assert outer.is_active
        outer.rollback()
    with verified_connection(target, settings, read_only=True) as final:
        assert_empty(final)
        print("Final counts", tuple(final.exec_driver_sql("""
            SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM auth_sessions),
                   (SELECT count(*) FROM audit_logs), (SELECT count(*) FROM alembic_version)
        """).one()))


def exercise(db, connection, scope, settings, target):
    def data():
        return RegistrationRequest(email=f"{uuid4()}@example.test", password=token_urlsafe(30))

    manager, staff = data(), data()
    args = dict(scope=scope, ip="127.0.0.1", limiter=RegistrationLimiter())
    admin.provision(db, scope, manager, recover=False)
    with verified_connection(target, settings, read_only=True) as other:
        key = int.from_bytes(scope.bytes[:8], "big", signed=True)
        assert other.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": key}) is False
    with pytest.raises(admin.Refused):
        admin.provision(db, scope, data(), recover=False)
    register_applicant(db, staff, **args)
    other_scope = uuid4()
    register_applicant(db, staff, **dict(args, scope=other_scope))
    foreign = connection.scalar(select(User.id).where(User.scope_id == other_scope))
    access = sessions.login(db, manager, enabled(), **args).access
    old = sessions.login(db, staff, enabled(), **args).access
    args_admin = db, access, scope
    assert tuple(admin.activity(*args_admin, overview=True)["counts"]) == (2, 2, 1, 0, 0)
    row, = admin.accounts(*args_admin, email=staff.email.upper(), role="applicant")["rows"]
    password = manager.password.get_secret_value()
    with pytest.raises(admin.Refused):
        admin.change(*args_admin, foreign, "disable", password, row.updated_at.isoformat())

    def apply(action):
        before = admin.details(*args_admin, row.id, action)
        assert admin.change(*args_admin, row.id, action, password, before.updated_at.isoformat())

    @event.listens_for(db, "before_flush")
    def break_audit(session, *_):
        for obj in session.new:
            if isinstance(obj, AuditLog):
                obj.actor_id = uuid4()  # Missing FK, without introducing unsupported event codes.

    with pytest.raises(IntegrityError) as exc:
        apply("reviewer")
    assert exc.value.orig.sqlstate == "23503"
    event.remove(db, "before_flush", break_audit)
    assert sessions.current(db, old, scope).role == "applicant"
    apply("reviewer")
    with pytest.raises(tokens.InvalidAccess):
        sessions.current(db, old, scope)
    current = sessions.login(db, staff, enabled(), **args).access
    assert sessions.current(db, current, scope).role == "reviewer"
    apply("disable")
    assert not admin.details(*args_admin, row.id, "enable").active
    apply("enable")
    assert admin.details(*args_admin, row.id, "disable").active
    with pytest.raises(tokens.InvalidAccess):
        sessions.current(db, current, scope)
    history = admin.activity(*args_admin)["rows"]
    assert len(history) == 4
    for item in history:
        if item.event_code != "admin_provisioned":
            assert item.actor == manager.email and item.subject == staff.email
    apply("applicant")
    assert admin.details(*args_admin, row.id, "disable").role == "applicant"
    new = RegistrationRequest(email=manager.email, password=token_urlsafe(30))
    admin.provision(db, scope, new, recover=True)
    with pytest.raises(tokens.InvalidAccess):
        sessions.current(db, access, scope)
    fresh = sessions.login(db, new, enabled(), **args).access
    assert len(admin.activity(db, fresh, scope, event="admin_recovered")["rows"]) == 1
    assert connection.scalar(select(AuthSession.revoked_at).where(AuthSession.id == access.session_id))
