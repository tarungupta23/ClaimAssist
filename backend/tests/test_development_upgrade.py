"""No network access. Simulate the protected development transaction."""
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from app.core import development_upgrade as dev
from app.core import migration_review as review
from app.core.migration_target import CLAIMS, DEVELOPMENT, INITIAL, TEST, TargetError


def test_unexpected_file(monkeypatch):
    original = review.Path.glob

    def files(path, pattern):
        yield from original(path, pattern)
        yield review.Path(__file__)

    monkeypatch.setattr(review.Path, "glob", files)
    with pytest.raises(TargetError):
        review.inventory()


def test_pooled_mismatch_stops_before_write(monkeypatch):
    connections = MagicMock(return_value=nullcontext(MagicMock()))
    monkeypatch.setattr(dev, "verified_connection", connections)
    monkeypatch.setattr(dev, "inspect_development", lambda *_: dev.Baseline((), "direct", "vector"))
    monkeypatch.setattr(dev, "capture", lambda *_: dev.Baseline((), "different", "vector"))
    migration = MagicMock()
    with pytest.raises(TargetError):
        dev.apply_development(MagicMock(), migration)
    migration.assert_not_called()
    assert connections.call_count == 2
    assert all(call.kwargs["read_only"] for call in connections.call_args_list)


def test_direct_step_only():
    for revision in (CLAIMS, review.HISTORY):
        with pytest.raises(TargetError):
            review.operation(list(DEVELOPMENT), "upgrade", revision)
    assert review.operation(list(TEST), "downgrade", INITIAL) == CLAIMS


@pytest.mark.parametrize("action,target", [
    ("upgrade", INITIAL), ("upgrade", "head"), ("upgrade", "unknown"),
    ("downgrade", INITIAL), ("stamp", CLAIMS), ("reset", None), ("upgrade", None),
])
def test_forbidden(action, target):
    with pytest.raises(TargetError):
        review.operation(list(DEVELOPMENT), action, target)


@pytest.mark.parametrize("key", [INITIAL, CLAIMS, "third"])
def test_inventory_rejection(key, monkeypatch):
    monkeypatch.setitem(review.FILES, key, "different")
    with pytest.raises(TargetError):
        review.inventory()


@pytest.mark.parametrize("case", ["wrong_revision", "missing", "extra", "dependency", "retained"])
def test_predecessor(case):
    db = MagicMock()

    def result(sql):
        response = MagicMock()
        if "current_schema" in sql:
            response.scalar_one.return_value = case != "dependency"
        elif "SELECT version_num" in sql:
            response.scalars.return_value = [CLAIMS if case == "wrong_revision" else INITIAL]
        elif "SELECT relname" in sql:
            tables = {*review.ACCOUNTS, "alembic_version"}
            if case == "missing":
                tables.remove("users")
            if case == "extra":
                tables.add("policies")
            response.scalars.return_value = tables
        elif sql.startswith("SELECT EXISTS"):
            response.scalar_one.return_value = True
        else:
            response.scalar_one.return_value = False
        return response

    db.exec_driver_sql.side_effect = result
    with pytest.raises(TargetError):
        review.verify_schema(db, INITIAL, development=case != "retained")
    db.commit.assert_not_called()


@pytest.mark.parametrize("problem", ["role", "scope", "identity", "disabled", "count", None])
def test_account_baseline(problem):
    db = MagicMock()
    users = [(email, role, True, dev.DEVELOPMENT_SCOPE) for email, role in dev.EXPECTED.items()]
    email, role, _, scope = users[0]
    users[0] = ("unknown" if problem == "identity" else email,
                "admin" if problem == "role" else role, problem != "disabled",
                None if problem == "scope" else scope)
    db.exec_driver_sql.return_value.all.return_value = users[1:] if problem == "count" else users
    if problem:
        with pytest.raises(TargetError):
            dev.capture(db)
    else:
        db.exec_driver_sql.return_value.scalars.return_value = [b"private"] * 4
        snapshot = dev.capture(db)
        assert snapshot.counts["users"] == 4 and "private" not in repr(snapshot)


@pytest.mark.parametrize("case", ["same", "before", "users", "sessions", "audit", "ddl", "after"])
def test_locked_preservation(case, monkeypatch):
    db = MagicMock()
    transaction = db.get_transaction.return_value
    monkeypatch.setattr(dev, "verified_connection", lambda *a, **kw: nullcontext(db))
    baseline = dev.Baseline(((b"user",), (b"audit",), (b"session",)), "schema", "vector")
    monkeypatch.setattr(dev, "preflight", lambda settings: baseline)
    rows = list(baseline.rows)
    rows[{"audit": 1, "sessions": 2}.get(case, 0)] = (b"changed",)
    different = dev.Baseline(tuple(rows), "schema", "vector")
    inspect = MagicMock(side_effect=[
        different if case == "before" else baseline,
        different if case in ("users", "sessions", "audit") else baseline,
        different if case == "after" else baseline])
    monkeypatch.setattr(dev, "inspect_development", inspect)
    migrate = MagicMock(side_effect=RuntimeError() if case == "ddl" else None)
    if case == "same":
        dev.apply_development(MagicMock(), migrate)
    else:
        with pytest.raises(RuntimeError if case == "ddl" else TargetError):
            dev.apply_development(MagicMock(), migrate)
    assert transaction.commit.called == (case in ("same", "after"))
    assert migrate.called == (case != "before")
    assert inspect.call_args_list[0].kwargs == {"lock": True}
