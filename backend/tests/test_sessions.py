from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core import csrf, tokens
from app.models import AuthSession, User
from app.services.session_service import current, logout


@pytest.fixture
def session():
    db = MagicMock()
    start = tokens.now()
    access = tokens.Access(uuid4(), uuid4(), start, start+900)
    scope = uuid4()
    user = User(id=access.user_id, active=True, role="applicant", scope_id=scope)
    grant = AuthSession(id=access.session_id, user_id=user.id, scope_id=scope,
                        expires_at=datetime.fromtimestamp(access.expires, timezone.utc),
                        csrf_digest=csrf.digest("a"*43))
    db.execute.return_value.one_or_none.return_value = (user, grant)
    return db, access, scope, user, grant


@pytest.mark.parametrize("reason", ["missing", "disabled", "owner", "scope", "user_scope",
                                    "revoked", "expired", "other_session"])
def test_bad_session(session, reason):
    db, access, scope, user, grant = session
    if reason == "missing":
        db.execute.return_value.one_or_none.return_value = None
    elif reason == "disabled":
        user.active = False
    elif reason == "owner":
        grant.user_id = uuid4()
    elif reason == "scope":
        grant.scope_id = uuid4()
    elif reason == "user_scope":
        user.scope_id = uuid4()
    elif reason == "revoked":
        grant.revoked_at = datetime.now(timezone.utc)
    elif reason == "expired":
        grant.expires_at = datetime.fromtimestamp(1, timezone.utc)
    else:
        grant.id = uuid4()
    with pytest.raises(tokens.InvalidAccess):
        current(db, access, scope)


def test_role_and_logout(session):
    db, access, scope, user, grant = session
    assert current(db, access, scope).role == "applicant"
    user.role = "reviewer"
    assert current(db, access, scope).role == "reviewer"
    with pytest.raises(HTTPException):
        logout(db, access, scope, "b"*43, "b"*43)
    assert grant.revoked_at is None
    logout(db, access, scope, "a"*43, "a"*43)
    assert db.add.call_args.args[0].event_code == "session_revoked"
    with pytest.raises(tokens.InvalidAccess):
        current(db, access, scope)
