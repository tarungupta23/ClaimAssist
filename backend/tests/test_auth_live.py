"""Opt in explicitly. All service commits release savepoints on a verified outer transaction."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core import csrf
from app.core.config import LOCAL_ORIGIN, Settings
from app.core.database import DatabaseUnavailable, get_db
from app.core.migration_target import verified_connection
from app.main import create_app
from app.models import AuditLog, AuthSession, User
from app.routers import auth
from tests.test_auth_api import nonce
from tests.test_auth_core import enabled
from tests.test_postgres_live import assert_empty, live_arguments


def test_auth_workflow(request, monkeypatch):
    target = live_arguments(request.config.getoption("--live-target"))
    scope = uuid4()
    monkeypatch.setattr(auth, "DEVELOPMENT_SCOPE", scope)
    data = {"email": f"{uuid4()}@example.test", "password": "Synthetic meadow by the river"}
    app = create_app(enabled())
    with verified_connection(target, Settings()) as connection:
        assert_empty(connection)
        outer = connection.get_transaction()
        assert outer and outer.is_active
        fail = False

        def scoped_db():
            assert outer.is_active
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                if fail:
                    @event.listens_for(db, "before_flush")
                    def invalidate_session(session, *_):
                        for obj in session.new:
                            if isinstance(obj, AuthSession):
                                obj.csrf_digest = bytes(1)
                try:
                    yield db
                except SQLAlchemyError as error:
                    assert error.orig.diag.constraint_name == "ck_auth_sessions_digest_length"
                    raise DatabaseUnavailable() from None

        app.dependency_overrides[get_db] = scoped_db

        def client():
            return TestClient(app, base_url=LOCAL_ORIGIN, client=("127.0.0.1", 1234),
                              headers={"Origin": LOCAL_ORIGIN})

        # The overridden dependency is the only session source in this isolated app.
        with client() as first, client() as second:
            anon = nonce(first)
            assert first.post("/auth/register", json=data).status_code == 200
            assert first.post("/auth/login", json=data).status_code == 200
            token = first.cookies["claimassist-dev-access"]
            proof = nonce(first)
            assert proof != anon
            session = connection.execute(select(AuthSession)).one()
            assert session.scope_id == scope and session.csrf_digest == csrf.digest(proof)
            assert first.get("/auth/me").json() == {"email": data["email"], "role": "applicant"}
            nonce(second)
            assert second.post("/auth/login", json=data).status_code == 200
            other = nonce(second)
            assert other != proof
            assert len(connection.execute(select(AuthSession)).all()) == 2
            assert first.post("/auth/logout", headers={"X-CSRF-Token": other}).status_code == 403
            assert first.post("/auth/logout").status_code == 204
            assert connection.scalar(select(AuthSession.revoked_at).where(AuthSession.id == session.id))
            assert connection.scalar(select(AuditLog.id).where(AuditLog.event_code == "session_revoked"))
            first.cookies.set("claimassist-dev-access", token, domain="127.0.0.1", path="/")
            assert first.get("/auth/me").status_code == 401
            assert second.get("/auth/me").status_code == 200
            first.cookies.clear()
            nonce(first)
            fail = True
            assert first.post("/auth/login", json=data).status_code == 503
            assert "claimassist-dev-access" not in first.cookies
            assert len(connection.execute(select(AuthSession)).all()) == 2
            fail = False
            connection.execute(update(User).where(User.id == session.user_id).values(active=False))
            assert second.get("/auth/me").status_code == 401
            assert first.post("/auth/login", json=data).status_code == 401
        assert outer.is_active
        outer.rollback()
    with verified_connection(target, Settings(), read_only=True) as final:
        assert_empty(final)
        print("Final counts", tuple(final.exec_driver_sql("""
            SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM auth_sessions),
                   (SELECT count(*) FROM audit_logs), (SELECT count(*) FROM alembic_version)
        """).one()))
