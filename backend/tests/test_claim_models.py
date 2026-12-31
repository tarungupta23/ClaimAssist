from decimal import Decimal
from io import StringIO
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, UniqueConstraint
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateTable

from app.core.migration_review import ACCOUNTS, BUSINESS, inventory, operation, verify_schema
from app.core.migration_target import CLAIMS, INITIAL, TEST, TargetError
from app.models import Claim, ClaimDocument, Policy, User
from tests.test_migrations import INI


@pytest.mark.parametrize("model,unique,checks", [
    (Policy, {("version",), ("storage_key",)}, [
        "version > 0", "valid_to >= valid_from", "jsonb_typeof(rules_json) = 'object'",
        "verified_by IS NULL", "verified_at IS NULL", "embedding_model IS NULL",
        "dimension > 0", "index_status <> 'ready'", "octet_length(source_hash) = 32",
        "size_bytes BETWEEN 1 AND 5000000", "'indexing','ready','failed','retired'"]),
    (Claim, {("scope_id","id")}, [
        "reviewer_id <> applicant_id", "revision > 0", "treatment_end >= treatment_start",
        "treatment_start IS NULL", "treatment_end IS NULL", "submitted_at IS NOT NULL",
        "requested_amount IS NOT NULL", "status NOT IN ('verified','settled','declined')",
        "reviewer_id IS NOT NULL", "'needs_information','under_review'", "reason_code IN"]),
    (ClaimDocument, {("storage_key",)}, [
        "kind IN ('claim_form','hospital_bill','discharge_summary')", "revision > 0",
        "octet_length(sha256) = 32", "size_bytes BETWEEN 1 AND 5000000", "invoice_normalized ~"]),
])
def test_contract(model, unique, checks):
    table = model.__table__
    sql = str(CreateTable(table).compile(dialect=dialect()))
    assert table.c.id.default.arg(None).version == 4
    assert table.c.created_at.type.timezone
    assert all(check in sql for check in checks)
    assert {tuple(c.columns.keys()) for c in table.constraints if isinstance(c, UniqueConstraint)} == unique
    for fk in table.foreign_key_constraints:
        assert fk.ondelete == fk.onupdate == "RESTRICT"
        if "scope_id" in fk.columns:
            assert fk.elements[0].column.name == "scope_id"
    if model != ClaimDocument:
        amount = table.c.limit_amount if model == Policy else table.c.requested_amount
        assert amount.type.python_type is Decimal
        assert (amount.type.precision, amount.type.scale) == (14, 2)
        assert f"{amount.name} > 0 AND {amount.name} < 'Infinity'::numeric" in sql
        assert table.c.updated_at.type.timezone


@pytest.mark.parametrize("model,name,parent", [
    (Policy, "verifier", User), (Claim, "policy", Policy), (Claim, "applicant", User),
    (Claim, "reviewer", User), (ClaimDocument, "claim", Claim),
])
def test_navigation(model, name, parent):
    relation = inspect(model).relationships[name]
    assert relation.mapper.class_ == parent and relation.viewonly
    reverse = inspect(parent).relationships[relation.back_populates]
    assert reverse.viewonly and "delete" not in reverse.cascade
    if name in ("claim", "applicant", "reviewer"):
        assert ("scope_id","scope_id") in [(a.name,b.name) for a,b in relation.local_remote_pairs]


def test_incremental_sql():
    inventory()
    output = StringIO()
    command.upgrade(Config(INI, output_buffer=output), INITIAL+":"+CLAIMS, sql=True)
    sql = output.getvalue()
    assert sql.count("CREATE TABLE") == 3 and sql.count("CREATE INDEX") == 9
    assert not any(word in sql.replace("ON DELETE RESTRICT", "") for word in ("DROP ", "ALTER ", "TRUNCATE", "DELETE ", "CASCADE"))
    assert operation(list(TEST), "upgrade", CLAIMS) == INITIAL
    assert operation(list(TEST), "downgrade", INITIAL) == CLAIMS


@pytest.mark.parametrize("target,action,revision", [
    ("development","downgrade",INITIAL), ("production","current",None),
    ("migration-test","downgrade","base"), ("migration-test","upgrade","head"),
    ("migration-test","stamp",CLAIMS), ("migration-test","upgrade",INITIAL),
])
def test_block_other_steps(target, action, revision):
    with pytest.raises(TargetError):
        operation(["target="+target], action, revision)


@pytest.mark.parametrize("revision", [INITIAL, CLAIMS])
@pytest.mark.parametrize("problem", ["dependency", "revision", "relation", "retained", "invalid_index",
                                     "fingerprint"])
def test_guard_refuses_unexpected_state(revision, problem):
    db = MagicMock()
    names = ACCOUNTS + (BUSINESS if revision == CLAIMS else ())

    def result(sql):
        response = MagicMock()
        if "current_schema()" in sql:
            response.scalar_one.return_value = problem != "dependency"
        elif "SELECT version_num" in sql:
            response.scalars.return_value = ["unknown" if problem == "revision" else revision]
        elif "SELECT relname FROM pg_class" in sql:
            response.scalars.return_value = [*names, "alembic_version"]
            if problem == "relation":
                response.scalars.return_value.append("unreviewed")
        elif sql.startswith("SELECT EXISTS"):
            assert all("FROM "+name in sql for name in names)
            response.scalar_one.return_value = problem == "retained"
        elif "pg_rewrite" in sql:
            response.scalar_one.return_value = problem == "invalid_index"
        elif "pg_get_constraintdef" in sql:
            response.all.return_value = []
        return response

    db.exec_driver_sql.side_effect = result
    with pytest.raises(TargetError):
        verify_schema(db, revision, lock=True)
    db.commit.assert_not_called()
    if problem != "dependency":
        lock = next(call.args[0] for call in db.exec_driver_sql.call_args_list
                    if call.args[0].startswith("LOCK TABLE"))
        assert all(name in lock for name in names)
        assert "ACCESS EXCLUSIVE" in lock
