"""Real PostgreSQL checks. The outer transaction is never committed."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, insert, update
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.migration_target import HISTORY, verified_connection
from app.models import AuditLog, AuthSession, User


def live_arguments(target):
    if target != "migration-test":
        pytest.skip("Requires --live-target=migration-test")
    return ["target=migration-test"]


@pytest.fixture(scope="module")
def target(request):
    return live_arguments(request.config.getoption("--live-target"))


def assert_empty(connection):
    assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == HISTORY
    assert tuple(connection.exec_driver_sql("""
        SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM auth_sessions),
               (SELECT count(*) FROM audit_logs), (SELECT count(*) FROM policies),
               (SELECT count(*) FROM claims), (SELECT count(*) FROM claim_documents),
               (SELECT count(*) FROM business_events), (SELECT count(*) FROM claim_revisions)
    """).one()) == (0,)*8


def account(scope):
    return dict(id=uuid4(), scope_id=scope, email=f"{uuid4()}@example.test",
                password_hash="synthetic-nonlogin-marker")


@pytest.fixture(scope="module")
def records(target):
    with verified_connection(target, Settings()) as connection:
        assert_empty(connection)
        scope = uuid4()
        applicant = account(scope)
        reviewer = dict(account(scope), role="reviewer")
        admin = dict(account(scope), role="admin")
        other = dict(account(uuid4()), email=applicant["email"])
        for row in (applicant, reviewer, admin, other):
            result = connection.execute(insert(User).values(**row).returning(
                User.role, User.active, User.created_at, User.updated_at
            )).one()
            assert result.role == row.get("role", "applicant") and result.active is True
            assert result.created_at.tzinfo and result.updated_at.tzinfo
        now = datetime.now(timezone.utc)
        session = dict(scope_id=scope, user_id=applicant["id"], created_at=now,
                       expires_at=now + timedelta(minutes=15), csrf_digest=bytes(32))
        for _ in range(2):
            connection.execute(insert(AuthSession).values(**session))
        audit = dict(scope_id=scope, actor_id=admin["id"], subject_user_id=reviewer["id"],
                     event_code="role_changed", reason_code="admin_action")
        connection.execute(insert(AuditLog).values(**audit))
        connection.execute(insert(AuditLog).values(scope_id=scope, subject_user_id=admin["id"],
                                                  event_code="admin_provisioned"))
        yield connection, applicant, other, session, audit
        connection.rollback()
    with verified_connection(target, Settings(), read_only=True) as independent:
        assert_empty(independent)


def test_valid_rows_and_defaults(records):
    connection = records[0]
    assert tuple(connection.exec_driver_sql("""
        SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM auth_sessions),
               (SELECT count(*) FROM audit_logs)
    """).one()) == (4, 2, 2)


@pytest.mark.parametrize("case,state,constraint", [
    ("duplicate", "23505", "uq_users_scope_id_email"),
    ("uppercase", "23514", "ck_users_normalized_email"),
    ("space", "23514", "ck_users_normalized_email"),
    ("blank", "23514", "ck_users_normalized_email"),
    ("hash", "23514", "ck_users_nonblank_hash"),
    ("role", "23514", "ck_users_role"),
    ("missing", "23503", "fk_auth_sessions_scope_id_user_id_users"),
    ("cross_session", "23503", "fk_auth_sessions_scope_id_user_id_users"),
    ("before", "23514", "ck_auth_sessions_expiry"),
    ("equal", "23514", "ck_auth_sessions_expiry"),
    ("revocation", "23514", "ck_auth_sessions_revocation"),
    ("digest", "23514", "ck_auth_sessions_digest_length"),
    ("actor", "23503", "fk_audit_logs_scope_id_actor_id_users"),
    ("subject", "23503", "fk_audit_logs_scope_id_subject_user_id_users"),
    ("event", "23514", "ck_audit_logs_event"),
    ("reason", "23514", "ck_audit_logs_reason"),
    ("missing_actor", "23514", "ck_audit_logs_actor"),
    ("delete", "23001", "fk_auth_sessions_scope_id_user_id_users"),
    ("update", "23001", "fk_auth_sessions_scope_id_user_id_users"),
])
def test_rejection(records, case, state, constraint):
    connection, applicant, other, session, audit = records
    user = insert(User).values(**account(applicant["scope_id"]))
    grant = insert(AuthSession).values(**session)
    log = insert(AuditLog).values(**audit)
    early = session["created_at"] - timedelta(seconds=1)
    owner = User.id == applicant["id"]
    statement = {
        "duplicate": user.values(email=applicant["email"]),
        "uppercase": user.values(email="A@example.test"),
        "space": user.values(email="a b@example.test"),
        "blank": user.values(email=""),
        "hash": user.values(password_hash="   "),
        "role": user.values(role="invalid"),
        "missing": grant.values(user_id=uuid4()),
        "cross_session": grant.values(user_id=other["id"]),
        "before": grant.values(expires_at=early),
        "equal": grant.values(expires_at=session["created_at"]),
        "revocation": grant.values(revoked_at=early),
        "digest": grant.values(csrf_digest=bytes(31)),
        "actor": log.values(actor_id=other["id"]),
        "subject": log.values(subject_user_id=other["id"]),
        "event": log.values(event_code="invalid"),
        "reason": log.values(reason_code="invalid"),
        "missing_actor": log.values(actor_id=None),
        "delete": delete(User).where(owner),
        "update": update(User).where(owner).values(id=uuid4()),
    }[case]
    with pytest.raises(IntegrityError) as failure:
        with connection.begin_nested():
            connection.execute(statement)
    assert failure.value.orig.sqlstate == state
    assert failure.value.orig.diag.constraint_name == constraint


def test_failed_unit_rolls_back(target):
    row = account(uuid4())
    with verified_connection(target, Settings()) as connection:
        connection.execute(insert(User).values(**row))
        with pytest.raises(IntegrityError) as failure:
            connection.execute(insert(AuthSession).values(
                scope_id=row["scope_id"], user_id=row["id"], csrf_digest=bytes(31),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=15)
            ))
        assert failure.value.orig.sqlstate == "23514"
        assert failure.value.orig.diag.constraint_name == "ck_auth_sessions_digest_length"
        connection.rollback()
    with verified_connection(target, Settings(), read_only=True) as independent:
        assert independent.execute(User.__table__.select().where(User.id == row["id"])).first() is None
        assert independent.exec_driver_sql("SELECT count(*) FROM auth_sessions").scalar_one() == 0
