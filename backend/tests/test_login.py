from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core import csrf, security, tokens
from app.schemas.auth import LoginRequest
from app.services import session_service as service
from tests.test_auth_core import enabled
from tests.test_registration_service import DATA


@pytest.fixture
def setup(monkeypatch):
    db = MagicMock()
    row = SimpleNamespace(id=uuid4(), password_hash="old", active=True, role="applicant")
    db.execute.return_value.one_or_none.return_value = row
    db.scalar.return_value = SimpleNamespace(**vars(row))
    monkeypatch.setattr(service, "_dummy", lambda: "dummy")
    monkeypatch.setattr(security, "needs_rehash", lambda _: True)
    monkeypatch.setattr(security, "hash_password", lambda _: "new")
    check = MagicMock(return_value=True)
    monkeypatch.setattr(security, "verify_password", check)
    return db, row, check


def login(db):
    return service.login(db, LoginRequest(**DATA), enabled(), ip="127.0.0.1",
                         scope=uuid4(), limiter=MagicMock())


def test_grant_and_rehash(setup):
    db, row, _ = setup
    grant = login(db)
    session = db.add.call_args.args[0]
    assert db.begin.call_count == 2 and db.scalar.return_value.password_hash == "new"
    assert session.user_id == row.id and session.id == grant.access.session_id
    assert session.csrf_digest == csrf.digest(grant.proof)
    assert session.expires_at.timestamp() == grant.access.expires
    assert grant.access.expires - grant.access.issued == 900


@pytest.mark.parametrize("reason", ["unknown", "disabled", "wrong", "changed", "deactivated"])
def test_denial(setup, reason):
    db, row, check = setup
    if reason == "unknown":
        db.execute.return_value.one_or_none.return_value = None
    elif reason == "disabled":
        row.active = False
    elif reason == "wrong":
        check.return_value = False
    elif reason == "changed":
        db.scalar.return_value.password_hash = "updated"
    else:
        db.scalar.return_value.active = False
    with pytest.raises(tokens.InvalidAccess):
        login(db)
    check.assert_called_once()
    db.add.assert_not_called()


def test_session_failure(setup):
    db, _, _ = setup
    db.add.side_effect = SQLAlchemyError()
    with pytest.raises(SQLAlchemyError):
        login(db)
    assert db.begin.return_value.__exit__.call_args.args[0] is SQLAlchemyError
