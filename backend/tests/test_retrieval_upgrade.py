from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from app.core import history_preservation as history
from app.core import retrieval_preservation as guard
from app.core.migration_target import HISTORY, SEARCH, TargetError


@pytest.mark.parametrize("fault", ["pooled", "locked", "precommit", "postcommit", "commit", None])
def test_search_guard(monkeypatch, fault):
    db = MagicMock()
    tx = db.get_transaction.return_value
    connect = MagicMock(side_effect=lambda *args, **kwargs: nullcontext(db))
    monkeypatch.setattr(history, "verified_connection", connect)
    stages = ["pooled", "locked", "precommit", "postcommit"]
    states = [1] + [int(stage != fault) for stage in stages]
    if fault == "commit":
        tx.commit.side_effect = RuntimeError()
        db.exec_driver_sql.return_value.scalar_one.return_value = SEARCH
    check = MagicMock(side_effect=states)
    def apply():
        return history.guarded_step(None, MagicMock(), MagicMock(), verify_files=MagicMock(),
                                    search_check=check)
    if fault:
        with pytest.raises(TargetError):
            apply()
    else:
        assert apply() == 1
        assert [call.args[2] for call in check.call_args_list] == [HISTORY]*3+[SEARCH]*2
    assert tx.commit.called == (fault in ("postcommit", "commit", None))
    assert tx.rollback.called == (fault in ("precommit", "locked"))
    if fault != "pooled":
        assert connect.call_args.kwargs == {"read_only": True}


def test_pinned_sql(monkeypatch):
    from alembic.migration import MigrationContext
    from sqlalchemy.dialects.postgresql import dialect
    db = MagicMock()
    db.dialect = dialect()
    monkeypatch.setattr(MigrationContext, "get_current_heads", lambda self: (HISTORY,))
    db.exec_driver_sql.return_value.scalars.return_value.all.return_value = [SEARCH]
    history._pinned_step(db, HISTORY, SEARCH)
    statements = [str(c.args[0]) for c in db.execute.call_args_list]
    assert len(statements) == 3 and "VECTOR(384)" in statements[0]
    assert db.exec_driver_sql.call_args.args[1] == (SEARCH, HISTORY)
    db.commit.assert_not_called()
    with pytest.raises(TargetError):
        history._pinned_step(db, SEARCH, HISTORY)


def test_wrong_schema():
    db = MagicMock()
    db.exec_driver_sql.return_value.scalar_one.return_value = False
    with pytest.raises(TargetError):
        guard.verify_index_schema(db)
    # psycopg interprets raw percent signs as placeholders even in SQL literals.
    sql = db.exec_driver_sql.call_args.args[0]
    assert "%" not in sql and "USING gin" in sql and "english" in sql
