from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import DatabaseUnavailable
from app.core.security import verify_password
from app.models import AuditLog, User
from app.schemas.auth import RegistrationRequest
from app.services import auth_service as service

DATA = {"email": "  First.Last+Tag@Example.Test  ", "password": "A purple meadow in June!"}


def failure(state="23505", constraint="uq_users_scope_id_email"):
    cause = Exception("private-detail")
    cause.sqlstate = state
    cause.diag = SimpleNamespace(constraint_name=constraint)
    return IntegrityError(None, None, cause)


@pytest.mark.parametrize("key", ["role", "active", "id", "scope_id", "admin", "reviewer",
                                 "created_at", "password_hash"])
def test_no_privilege_fields(key):
    with pytest.raises(ValidationError) as exc:
        RegistrationRequest(**DATA, **{key: True})
    assert DATA["password"] not in str(exc.value)


@pytest.mark.parametrize("email", ["x@real.com", "a..b@a.test", "x@-x.test", "a b@x.test",
                                   "á@a.test", "x@a..test", "x" * 65 + "@a.test"])
def test_invalid_email(email):
    with pytest.raises(ValidationError):
        RegistrationRequest(email=email, password=DATA["password"])


def register(db):
    return service.register_applicant(db, RegistrationRequest(**DATA), ip="127.0.0.1",
                                      scope=service.DEVELOPMENT_SCOPE,
                                      limiter=service.RegistrationLimiter())


def test_applicant_and_audit():
    db = MagicMock()
    db.flush.side_effect = lambda: setattr(db.add.call_args.args[0], "id", uuid4())
    assert register(db) is None
    user, log = [call.args[0] for call in db.add.call_args_list]
    assert isinstance(user, User) and user.role == "applicant" and user.active
    assert user.email == "first.last+tag@example.test"
    assert verify_password(DATA["password"], user.password_hash)
    assert isinstance(log, AuditLog) and log.subject_user_id == user.id
    assert log.scope_id == user.scope_id == service.DEVELOPMENT_SCOPE
    assert (log.event_code, log.reason_code, log.actor_id) == ("account_created", "registration", None)
    db.begin.assert_called_once()
    db.commit.assert_not_called()
    assert DATA["password"] not in repr(RegistrationRequest(**DATA))


@pytest.mark.parametrize("error", [failure(), failure("23514"), failure(constraint="other"),
                                   SQLAlchemyError("private-detail")])
def test_insert_conflict_or_failure(error, monkeypatch):
    monkeypatch.setattr(service, "hash_password", lambda _: "fixture")
    db = MagicMock()
    db.flush.side_effect = error
    if isinstance(error, IntegrityError) and error.orig.sqlstate == "23505" and (
            error.orig.diag.constraint_name == "uq_users_scope_id_email"):
        assert register(db) is None
    else:
        with pytest.raises(DatabaseUnavailable) as caught:
            register(db)
        assert "private-detail" not in str(caught.value)
    assert db.begin.return_value.__exit__.call_args.args[1] is error
    db.add.assert_called_once()
    db.execute.assert_not_called()


def test_audit_failure(monkeypatch):
    monkeypatch.setattr(service, "hash_password", lambda _: "fixture")
    db = MagicMock()
    db.add.side_effect = [None, SQLAlchemyError()]
    with pytest.raises(DatabaseUnavailable):
        register(db)
    assert db.begin.return_value.__exit__.call_args.args[0] is SQLAlchemyError


def test_throttle(monkeypatch):
    clock = [0]
    monkeypatch.setattr(service, "monotonic", lambda: clock[0])
    limit = service.RegistrationLimiter()
    scope = uuid4()
    for i in range(20):
        limit.check("local", scope, f"{i}@a.test")
    with pytest.raises(service.RateLimited) as error:
        limit.check("local", scope, "new@a.test")
    assert error.value.retry_after == 900 and "a.test" not in repr(limit._hits)
    clock[0] += 900
    limit.check("local", scope, "new@a.test")
    assert len(limit._hits) == 2
    limit.CAPACITY = 2
    with pytest.raises(service.RateLimited):
        limit.check("other", scope, "other@a.test")
