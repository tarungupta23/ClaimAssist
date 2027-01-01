from datetime import datetime, timezone
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core import tokens
from app.models import User
from app.schemas.auth import RegistrationRequest
from app.services import admin_service as admin
from tests.test_sessions import session


@pytest.fixture
def staff(session, monkeypatch):
    db, access, scope, actor, grant = session
    db.execute.return_value.scalar_one.return_value = "read committed"
    actor.role = "admin"
    actor.password_hash = token_urlsafe()
    target = User(id=uuid4(), scope_id=scope, active=True, role="applicant",
                  updated_at=datetime.now(timezone.utc))
    db.scalar.return_value = target
    password = token_urlsafe()
    monkeypatch.setattr(admin.security, "verify_password", lambda value, _: value == password)
    return db, access, scope, actor, grant, target, password


@pytest.mark.parametrize("action,event", [("reviewer", "role_changed"),
    ("applicant", "role_changed"), ("enable", "account_activated"),
    ("disable", "account_deactivated")])
def test_change(staff, action, event):
    db, access, scope, actor, _, target, password = staff
    target.active = action != "enable"
    target.role = "reviewer" if action == "applicant" else "applicant"
    args = db, access, scope, target.id, action, password, target.updated_at.isoformat()
    assert admin.change(*args)
    assert "UPDATE auth_sessions" in str(db.execute.call_args.args[0])
    row = db.add.call_args.args[0]
    assert (row.actor_id, row.subject_user_id, row.scope_id, row.event_code) == (
        actor.id, target.id, scope, event)
    assert not admin.change(*args)
    assert db.add.call_count == (2 if event == "role_changed" else 1)
    if event == "role_changed":
        history = db.add.call_args_list[0].args[0]
        assert history.new_role == action and history.old_role != action


@pytest.mark.parametrize("case", ["self", "admin", "missing", "other_scope", "disabled",
                                   "revoked", "wrong", "stale", "reviewer", "bad_role", "blank"])
def test_reject(staff, case):
    db, access, scope, actor, grant, target, password = staff
    if case == "self":
        target.id = actor.id
    if case == "admin":
        target.role = "admin"
    if case == "missing":
        db.scalar.return_value = None
    if case == "other_scope":
        scope = uuid4()
    if case == "disabled":
        actor.active = False
    if case == "revoked":
        grant.revoked_at = datetime.now(timezone.utc)
    if case == "reviewer":
        actor.role = "reviewer"
    with pytest.raises((admin.Refused, tokens.InvalidAccess)):
        admin.change(db, access, scope, target.id, "admin" if case == "bad_role" else "disable",
                     {"wrong": token_urlsafe(), "blank": ""}.get(case, password),
                     "" if case == "stale" else target.updated_at.isoformat())
    db.add.assert_not_called()
    assert target.active


@pytest.mark.parametrize("case", ["bootstrap", "duplicate", "recover", "applicant", "rollback"])
def test_operator(staff, monkeypatch, case):
    db, _, scope, actor, _, target, password = staff
    db.scalar.side_effect = [dict(duplicate=target, recover=actor, applicant=target).get(case), None]
    monkeypatch.setattr(admin.security, "hash_password", lambda _: token_urlsafe())
    data = RegistrationRequest(email="operator@example.test", password=password)
    if case == "rollback":
        db.add.side_effect = [None, SQLAlchemyError()]
        with pytest.raises(SQLAlchemyError):
            admin.provision(db, scope, data, recover=False)
        assert db.begin.return_value.__exit__.call_args.args[0] is SQLAlchemyError
    elif case in ("duplicate", "applicant"):
        with pytest.raises(admin.Refused):
            admin.provision(db, scope, data, recover=case == "applicant")
        db.add.assert_not_called()
    else:
        admin.provision(db, scope, data, recover=case == "recover")
        assert db.add.call_args.args[0].event_code == (
            "admin_recovered" if case == "recover" else "admin_provisioned")


def test_search_and_history(staff):
    db, access, scope, *_ = staff
    db.execute.return_value.all.return_value = list(range(11))
    result = admin.accounts(db, access, scope, email=" NAME ", role="reviewer", status="active", number=2)
    query = db.execute.call_args.args[0]
    assert "name" in query.compile().params.values()
    assert "OFFSET" in str(query) and "password_hash" not in str(query)
    assert result["more"] and len(result["rows"]) == 10
    admin.activity(db, access, scope, event="role_changed")
    assert "password_hash" not in str(db.execute.call_args.args[0])
    with pytest.raises(admin.Refused):
        admin.activity(db, access, scope, event="session_revoked")
