"""Offline contract checks only. No database or DDL execution."""
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import Boolean, DateTime, LargeBinary, Text, UniqueConstraint, Uuid, inspect
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.database import Base
from app.models import AuditLog, AuthSession, User

pytestmark = pytest.mark.filterwarnings("error::sqlalchemy.exc.SAWarning")
pg = dialect()


def test_alembic_discovery_in_clean_interpreter():
    # Replace Alembic's context so no migration operation can run.
    script = """
from unittest.mock import MagicMock, patch
import runpy
context = MagicMock()
context.is_offline_mode.return_value = True
with patch('alembic.context', context):
    env = runpy.run_path('alembic/env.py')
target_metadata = context.configure.call_args.kwargs['target_metadata']
assert target_metadata is env['Base'].metadata
assert set(target_metadata.tables) == {'users', 'auth_sessions', 'audit_logs', 'policies', 'claims', 'claim_documents', 'business_events', 'claim_revisions', 'policy_chunks', 'claim_extractions', 'claim_checks', 'check_citations'}
"""
    subprocess.run([sys.executable, "-B", "-c", script], check=True,
                   cwd=Path(__file__).resolve().parents[1])


@pytest.mark.parametrize("model,extra,optional", [
    (User, dict(email=Text, password_hash=Text, role=Text, active=Boolean,
                updated_at=DateTime), set()),
    (AuthSession, dict(user_id=Uuid, expires_at=DateTime, revoked_at=DateTime,
                       csrf_digest=LargeBinary), {"revoked_at"}),
    (AuditLog, dict(actor_id=Uuid, subject_user_id=Uuid, event_code=Text,
                    reason_code=Text), {"actor_id", "reason_code"}),
])
def test_exact_columns(model, extra, optional):
    table = model.__table__
    assert Base.metadata.tables[table.name] is table
    expected = dict(id=Uuid, scope_id=Uuid, created_at=DateTime, **extra)
    assert set(table.c.keys()) == set(expected)
    assert table.primary_key.columns.keys() == ["id"]
    assert table.c.id.default.arg(None).version == 4
    assert str(table.c.created_at.server_default.arg) == "now()"
    for column in table.c:
        assert isinstance(column.type, expected[column.name])
        assert column.nullable == (column.name in optional)
        if isinstance(column.type, DateTime):
            assert column.type.timezone


def test_users():
    table = User.__table__
    assert {tuple(c.columns.keys()) for c in table.constraints
            if isinstance(c, UniqueConstraint)} == {("scope_id", "email"), ("scope_id", "id")}
    sql = str(CreateTable(table).compile(dialect=pg))
    assert "role IN ('applicant', 'reviewer', 'admin')" in sql
    assert "DEFAULT 'applicant'" in sql and "DEFAULT true" in sql
    assert "email = lower(trim(email))" in sql and "email <> ''" in sql
    assert "email !~ '[[:space:]]'" in sql and "password_hash ~ '[^[:space:]]'" in sql
    assert str(table.c.updated_at.onupdate.arg) == "now()"


def test_session_and_audit_checks():
    sql = str(CreateTable(AuthSession.__table__).compile(dialect=pg))
    assert "expires_at > created_at" in sql
    assert "revoked_at IS NULL OR revoked_at >= created_at" in sql
    assert "octet_length(csrf_digest) = 32" in sql
    audit = str(CreateTable(AuditLog.__table__).compile(dialect=pg))
    assert "actor_id IS NOT NULL OR event_code IN" in audit
    assert "reason_code IN" in audit and "event_code IN ('account_created'" in audit


@pytest.mark.parametrize("model,link,key,reverse", [
    (AuthSession, "user", "user_id", "sessions"),
    (AuditLog, "actor", "actor_id", "audit_actions"),
    (AuditLog, "subject", "subject_user_id", "audit_subjects"),
])
def test_scoped_relationships(model, link, key, reverse):
    configure_mappers()
    relation = inspect(model).relationships[link]
    assert relation.mapper.class_ is User and relation.back_populates == reverse
    assert {(a.name, b.name) for a, b in relation.local_remote_pairs} == {
        ("scope_id", "scope_id"), (key, "id")
    }
    parent = inspect(User).relationships[reverse]
    assert parent.uselist and "delete" not in parent.cascade
    assert parent.viewonly == relation.viewonly == (model is AuditLog)
    fk, = [c for c in model.__table__.foreign_key_constraints if key in c.columns]
    assert fk.columns.keys() == ["scope_id", key]
    assert [e.target_fullname for e in fk.elements] == ["users.scope_id", "users.id"]
    assert fk.ondelete == fk.onupdate == "RESTRICT"


def test_postgres_names_and_indexes():
    names = set()
    indexes = {}
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=pg))
        for c in table.constraints:
            kind = {"primary_key_constraint": "pk", "unique_constraint": "uq",
                    "foreign_key_constraint": "fk", "table_or_column_check_constraint": "ck"}
            assert c.name.startswith(f"{kind[c.__visit_name__]}_{table.name}")
            assert c.name in ddl and c.name not in names
            names.add(c.name)
        for index in table.indexes:
            assert index.name == f"ix_{table.name}_{'_'.join(index.columns.keys())}"
            indexes[index.name] = str(CreateIndex(index).compile(dialect=pg))
    assert set(indexes) == {
        "ix_claim_extractions_claim_id", "ix_claim_extractions_status_created_at",
        "ix_policy_chunks_policy_id_page", "ix_policy_chunks_search_vector",
        "ix_claim_revisions_scope_id_owner_id", "ix_business_events_scope_id_actor_id",
        "ix_business_events_scope_id_claim_id_created_at", "ix_business_events_policy_id_created_at",
        "ix_users_scope_id_role_active", "ix_auth_sessions_scope_id_user_id",
        "ix_auth_sessions_user_id_expires_at", "ix_auth_sessions_expires_at",
        "ix_audit_logs_scope_id_actor_id", "ix_audit_logs_scope_id_subject_user_id",
        "ix_audit_logs_scope_id_created_at",
        "ix_policies_index_status_version", "ix_policies_verified_by", "ix_claims_policy_id",
        "ix_claims_scope_id_applicant_id_created_at", "ix_claims_scope_id_status_created_at",
        "ix_claims_scope_id_reviewer_id_status_created_at",
        "ix_claim_documents_scope_id_claim_id_revision_kind",
        "ix_claim_documents_scope_id_invoice_normalized", "ix_claim_documents_scope_id_sha256",
    }
    assert "WHERE revoked_at IS NULL" in indexes["ix_auth_sessions_user_id_expires_at"]


def test_private_fields_absent_from_repr():
    assert "marker" not in repr(User(password_hash="marker", email="marker"))
    assert "marker" not in repr(AuthSession(csrf_digest=b"marker"))
