"""Opt-in registration checks. Never commit the outer verified transaction."""
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import DatabaseUnavailable
from app.core.migration_target import verified_connection
from app.core.security import verify_password
from app.models import AuditLog, User
from app.schemas.auth import RegistrationRequest
from app.services.auth_service import RegistrationLimiter, register_applicant
from tests.test_postgres_live import assert_empty, live_arguments


@pytest.fixture
def sandbox(request):
    target = live_arguments(request.config.getoption("--live-target"))
    with verified_connection(target, Settings()) as outer:
        assert_empty(outer)
        assert outer.in_transaction()
        yield outer, target
        outer.rollback()
    with verified_connection(target, Settings(), read_only=True) as check:
        assert_empty(check)


def submit(connection, scope, data, *, break_audit=False):
    # db.begin() may only release its savepoint. Connection close rolls back the parent.
    assert connection.in_transaction()
    with Session(connection, join_transaction_mode="create_savepoint") as db:
        if break_audit:
            @event.listens_for(db, "before_flush")
            def invalidate_audit(session, *_):
                for obj in session.new:
                    if isinstance(obj, AuditLog):
                        obj.reason_code = "invalid"
        register_applicant(db, data, ip="127.0.0.1", scope=scope, limiter=RegistrationLimiter())


def synthetic():
    return RegistrationRequest(email=f"{uuid4()}@example.test", password="Stars above a quiet hill")


def test_registration_duplicate_and_isolation(sandbox):
    connection, _ = sandbox
    scope, data = uuid4(), synthetic()
    submit(connection, scope, data)
    user = connection.execute(select(User)).one()
    assert user.role == "applicant" and user.active and user.scope_id == scope
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(data.password.get_secret_value(), user.password_hash)
    audit = connection.execute(select(AuditLog)).one()
    assert (audit.subject_user_id, audit.scope_id, audit.actor_id) == (user.id, scope, None)
    assert (audit.event_code, audit.reason_code) == ("account_created", "registration")
    duplicate = RegistrationRequest(email=data.email.upper(), password="Another synthetic password!")
    submit(connection, scope, duplicate)
    assert connection.execute(select(User)).one() == user
    assert connection.execute(select(AuditLog)).one() == audit
    submit(connection, uuid4(), duplicate)
    assert connection.scalar(select(func.count()).select_from(User)) == 2
    assert connection.scalar(select(func.count()).select_from(AuditLog)) == 2


def test_audit_error_is_atomic(sandbox):
    connection, _ = sandbox
    with pytest.raises(DatabaseUnavailable) as exc:
        submit(connection, uuid4(), synthetic(), break_audit=True)
    assert exc.value.__context__.orig.diag.constraint_name == "ck_audit_logs_reason"
    assert_empty(connection)


def test_competing_insert_waits_for_owner(sandbox):
    first, target = sandbox
    scope, data = uuid4(), synthetic()
    submit(first, scope, data)
    with verified_connection(target, Settings()) as second:
        second.exec_driver_sql("SET LOCAL lock_timeout = '750ms'")
        with pytest.raises(DatabaseUnavailable) as exc:
            submit(second, scope, data)
        assert exc.value.__context__.orig.sqlstate == "55P03"
        assert_empty(second)
        first.rollback()
        submit(second, scope, data)
        assert second.scalar(select(func.count()).select_from(User)) == 1
        second.rollback()
