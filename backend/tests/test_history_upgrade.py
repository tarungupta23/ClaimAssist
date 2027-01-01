"""Exercise the pinned path without live databases or private files."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.core import history_preservation as guard
from app.core import history_recovery as storage
from app.core.migration_target import CLAIMS, HISTORY, TargetError


@pytest.mark.parametrize("head", [CLAIMS, HISTORY, "other"])
def test_pinned_revision(monkeypatch, head):
    from alembic.migration import MigrationContext

    db = MagicMock()
    db.dialect = postgresql.dialect()
    monkeypatch.setattr(MigrationContext, "get_current_heads", lambda self: (head,))
    db.exec_driver_sql.return_value.scalars.return_value.all.return_value = [HISTORY]
    if head != CLAIMS:
        with pytest.raises(TargetError):
            guard._apply_revision(db)
        db.execute.assert_not_called()
        db.exec_driver_sql.assert_not_called()
        return
    guard._apply_revision(db)
    statements = [str(call.args[0]) for call in db.execute.call_args_list]
    assert sum("CREATE TABLE" in sql for sql in statements) == 2
    assert sum("CREATE INDEX" in sql for sql in statements) == 4
    assert "INSERT INTO claim_revisions" in statements[-1]
    assert db.exec_driver_sql.call_args.args[1] == (HISTORY, CLAIMS)
    db.commit.assert_not_called()


@pytest.mark.parametrize("failure", ["permission", "target", "encryption", "checkpoint", None])
def test_operator_checks(monkeypatch, tmp_path, failure):
    root = Path(guard.__file__).resolve().parents[2] / "uploads/claimassist-private"
    recovery = guard.Recovery("other" if failure == "checkpoint" else "backup-before-history-v3",
                              datetime.now(timezone.utc), root, tmp_path, True, True, True)
    monkeypatch.setattr(storage, "manifest", lambda path: {})
    monkeypatch.setattr(storage, "private_acl", MagicMock(
        side_effect=TargetError() if failure == "permission" else None))
    monkeypatch.setattr(storage, "restore_test", MagicMock())
    run = MagicMock()
    monkeypatch.setattr(guard, "guarded_step", run)
    approval = "other" if failure == "target" else "development:ae636941ade2->b741ec68d309"

    def apply():
        guard.upgrade_history(None, recovery, authorization=approval, encrypted=failure != "encryption")

    if failure:
        with pytest.raises(TargetError):
            apply()
        run.assert_not_called()
    else:
        apply()
        storage.restore_test.assert_called_once()
        assert run.call_args.args[2] is guard._apply_revision


def test_changed_account_history_blocks_before_write(monkeypatch):
    connect = MagicMock()
    monkeypatch.setattr(guard, "verified_connection", connect)
    baseline = MagicMock()
    baseline.accounts.counts = {"users": 4, "auth_sessions": 11, "audit_logs": 12}
    monkeypatch.setattr(guard, "evidence", lambda *_: baseline)
    migrate = MagicMock()
    with pytest.raises(TargetError, match="Account history"):
        guard.guarded_step(None, MagicMock(), migrate, verify_files=MagicMock())
    assert connect.call_count == 1 and connect.call_args.kwargs["read_only"]
    migrate.assert_not_called()


def test_file_inventory(tmp_path):
    for name, count in [("policy", 1), ("claim", 9), ("validation", 0)]:
        (tmp_path / name).mkdir()
        for i in range(count):
            (tmp_path / name / f"{i:032x}").write_bytes(b"sample")
    assert len(storage.manifest(tmp_path)) == 10
    (tmp_path / "validation" / "test.pending").touch()
    with pytest.raises(TargetError):
        storage.manifest(tmp_path)
