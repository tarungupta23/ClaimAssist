"""No network or development originals. All connections are fakes."""
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.core import history_preservation as guard
from app.core.migration_review import operation
from app.core.migration_target import CLAIMS, DEVELOPMENT, HISTORY, TargetError


@pytest.fixture
def confirmed(tmp_path):
    return guard.Recovery("fresh-copy", datetime.now(timezone.utc), tmp_path/"original",
                          tmp_path/"backup", True, True, True)


@pytest.mark.parametrize("bad", [
    {"checkpoint": ""}, {"checkpoint":"development"}, {"writes_stopped":False},
    {"backup_confirmed":False}, {"parent_confirmed":False},
    {"captured_at":datetime.now(timezone.utc)-timedelta(days=2)},
    {"captured_at":datetime.now(timezone.utc)+timedelta(days=1)},
])
def test_confirmation(confirmed, bad):
    with pytest.raises(TargetError):
        replace(confirmed, **bad).require()


def test_backup_and_disabled_cli(confirmed):
    confirmed.require()
    for backup in (confirmed.uploads, confirmed.uploads/"copy"):
        with pytest.raises(TargetError):
            replace(confirmed, backup=backup).require()
    with pytest.raises(TargetError):
        operation(list(DEVELOPMENT),"upgrade",HISTORY)


@pytest.mark.parametrize("stage", ["ok", "pooled", "locked", "migration", "snapshot", "after", "commit"])
def test_transaction(confirmed, monkeypatch, stage):
    conn = MagicMock()
    tx = conn.get_transaction.return_value
    connect = MagicMock(side_effect=lambda *args, **kw: nullcontext(conn))
    monkeypatch.setattr(guard,"verified_connection",connect)
    before = object()
    results = [before]*5
    if stage in ("pooled","locked","snapshot","after"):
        results[{"pooled":1,"locked":2,"snapshot":3,"after":4}[stage]]=object()
    inspect = MagicMock(side_effect=results)
    monkeypatch.setattr(guard,"evidence",inspect)
    migration = MagicMock()
    if stage=="migration":
        migration.side_effect = RuntimeError()
    if stage=="commit":
        tx.commit.side_effect = RuntimeError()
    if stage=="ok":
        guard.guarded_step(None,confirmed,migration)
        assert [call.args[2] for call in inspect.call_args_list]==[CLAIMS]*3+[HISTORY]*2
        assert inspect.call_args_list[2].args[-1] is True
        assert connect.call_args_list[-1].kwargs=={"read_only":True}
    else:
        with pytest.raises((RuntimeError,TargetError)):
            guard.guarded_step(None,confirmed,migration)
    assert all(c.args[0]==list(DEVELOPMENT) for c in connect.call_args_list)
    assert connect.call_args_list[1].kwargs=={"read_only":True,"pooled":True}
    assert tx.rollback.called == (stage in ("locked","migration","snapshot"))
    assert tx.commit.called == (stage in ("ok","after","commit"))


@pytest.mark.parametrize("bad", ["missing","mismatch","assignment","snapshot","backup","policy",None])
def test_evidence(confirmed,monkeypatch,bad):
    db=MagicMock()
    monkeypatch.setattr(guard,"verify_schema",MagicMock())
    monkeypatch.setattr(guard,"capture",lambda _: "accounts")
    monkeypatch.setattr(guard,"approved",lambda _: bad!="policy")
    monkeypatch.setattr(guard,"Session",MagicMock())
    inspect=MagicMock(side_effect=[{"ok":10,"missing":0},
                                   {"missing":1} if bad=="backup" else {"ok":10,"missing":0}])
    monkeypatch.setattr(guard,"inspect_database",inspect)
    def sql(query,*params):
        result=MagicMock()
        if "sha256" in query:
            count=1 if "policies" in query else 3 if "claims " in query else 9
            if count==9 and bad=="missing":
                count=8
            result.scalars.return_value=[b"changed" if bad=="mismatch" else b"same"]*count
        else:
            result.scalar_one.return_value=bad==("snapshot" if "EXCEPT ALL" in query else "assignment")
        return result
    db.exec_driver_sql.side_effect=sql
    if bad in (None,"mismatch"):
        evidence=guard.evidence(db,confirmed,HISTORY)
        expected=tuple(tuple([b"same"]*n) for n in (1,3,9))
        assert (evidence.business==expected)==(bad is None)
        assert inspect.call_count==2
    else:
        with pytest.raises(TargetError):
            guard.evidence(db,confirmed,HISTORY)
