from secrets import token_urlsafe
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.migration_target import TargetError
from app.management import create_admin as cli
from app.schemas.auth import RegistrationRequest
from app.services import admin_service as service


@pytest.mark.parametrize("case", ["terminal", "weak", "mismatch", "target", "cancel",
                                  "arguments", "bootstrap", "recover", "failure"])
def test_console(case, monkeypatch, capsys):
    fake = MagicMock()
    action = "recover" if case == "recover" else "bootstrap"
    fake.argv = ["tool", action, "--development"]
    if case == "arguments":
        fake.argv.append("unexpected")
    fake.stdin.isatty.return_value = case != "terminal"
    monkeypatch.setattr(cli, "sys", fake)
    password = "a" if case == "weak" else token_urlsafe(25)
    email = "admin@example.test"
    monkeypatch.setattr(cli, "getpass", MagicMock(side_effect=[
        email, password, "" if case == "mismatch" else password]))
    monkeypatch.setattr(cli, "input", lambda _: "" if case == "cancel" else action.upper()+" DEVELOPMENT",
                        raising=False)
    monkeypatch.setattr(cli, "Settings", MagicMock())
    verify = MagicMock()
    if case == "target":
        verify.side_effect = TargetError()
    monkeypatch.setattr(cli, "verified_connection", verify)
    monkeypatch.setattr(cli, "Session", MagicMock())
    run = MagicMock(side_effect=RuntimeError() if case == "failure" else None)
    monkeypatch.setattr(cli, "provision", run)
    success = case in ("bootstrap", "recover")
    assert (cli.main() == 0) == success
    assert verify.return_value.__enter__.return_value.commit.called == success
    assert run.called == (success or case == "failure")
    if success:
        assert run.call_args.kwargs["recover"] == (case == "recover")
        assert verify.call_args.args[0] == ["target=development"]
    output = capsys.readouterr().out
    assert email not in output and (case == "weak" or password not in output)


def test_lock_before_check(monkeypatch):
    monkeypatch.setattr(service.security, "hash_password", MagicMock())
    db = MagicMock()
    db.execute.return_value.scalar_one.return_value = "read committed"
    db.scalar.side_effect = [None, uuid4()]
    data = RegistrationRequest(email="admin@example.test", password=token_urlsafe(24))
    with pytest.raises(service.Refused):
        service.provision(db, uuid4(), data, recover=False)
    assert "pg_advisory_xact_lock" in str(db.execute.call_args.args[0])
    assert [c[0] for c in db.method_calls][:3] == ["begin", "execute", "scalar"]
    db.add.assert_not_called()
