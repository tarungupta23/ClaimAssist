"""Offline refusal and migration planner tests."""
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from tests import acceptance as runner


@pytest.mark.parametrize("name", ["development", "migration-test", "ca_accept_bad", "ca_accept_"+"f"*32])
def test_protect_existing_names(name):
    with pytest.raises(runner.TargetError):
        runner.validate_name(name, {"ca_accept_"+"f"*32})


def test_no_permission_no_ddl(monkeypatch):
    conn = MagicMock()
    conn.exec_driver_sql.return_value.scalar_one.return_value = False
    connect = MagicMock(return_value=nullcontext(conn))
    monkeypatch.setattr(runner, "verified_connection", connect)
    with pytest.raises(runner.TargetError):
        runner.run(None)
    assert connect.call_args.args[0] == ["target=migration-test"]
    assert all(call.args[0].startswith("SELECT") for call in conn.exec_driver_sql.call_args_list)


def test_no_unknown_objects():
    conn = MagicMock()
    conn.exec_driver_sql.return_value.scalar_one.return_value = False
    with pytest.raises(runner.TargetError):
        runner.empty_database(conn)


def test_upgrade_plan(monkeypatch):
    env = MagicMock()
    monkeypatch.setattr(runner, "EnvironmentContext", env)
    runner.upgrade(MagicMock(), True)
    plan = env.call_args.kwargs["fn"]
    assert [step.revision.revision for step in plan((), None)] == [
        runner.INITIAL, runner.CLAIMS, runner.HISTORY]
    runner.upgrade(MagicMock(), False)
    plan = env.call_args.kwargs["fn"]
    assert plan((runner.HISTORY,), None) == []
    with pytest.raises(runner.TargetError):
        plan((runner.INITIAL,), None)
