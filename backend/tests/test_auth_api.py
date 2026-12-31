from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core import cookies, security
from app.core.config import LOCAL_ORIGIN
from app.core.database import DatabaseUnavailable, get_db
from app.main import create_app
from app.models import AuthSession
from app.services.auth_service import DEVELOPMENT_SCOPE
from tests.test_auth_core import enabled
from tests.test_registration_service import DATA


@pytest.fixture
def browser(monkeypatch):
    app = create_app(enabled())
    db = MagicMock()
    user = SimpleNamespace(id=uuid4(), active=True, password_hash="fake-verifier",
                           role="applicant", scope_id=DEVELOPMENT_SCOPE, email="a@example.test")
    db.scalar.return_value = user
    # Protected workspace now reads aggregate claim counts after sign-in.
    db.scalar.side_effect = lambda q: 0 if "count(" in str(q) else db.scalar.return_value

    def lookup(statement):
        result = MagicMock()
        result.one_or_none.return_value = (
            user if len(statement.column_descriptions) == 3 else (user, db.grant)
        )
        return result

    def save(obj):
        if isinstance(obj, AuthSession):
            db.grant = obj

    db.execute.side_effect = lookup
    db.add.side_effect = save
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(security, "verify_password", lambda password, _: password == DATA["password"])
    monkeypatch.setattr(security, "needs_rehash", lambda _: False)
    with TestClient(app, base_url=LOCAL_ORIGIN, client=("127.0.0.1", 9000)) as client:
        client.headers["Origin"] = LOCAL_ORIGIN
        client.db = db
        yield client


def nonce(client):
    result = client.get("/auth/csrf")
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    proof = result.json()["csrf_token"]
    client.headers["X-CSRF-Token"] = proof
    return proof


def test_flow(browser, caplog):
    assert browser.get("/auth/me").status_code == 401
    old = nonce(browser)
    response = browser.post("/auth/login", json=DATA)
    assert response.status_code == 200 and response.json() == {"message": "Signed in."}
    token = browser.cookies["claimassist-dev-access"]
    assert "claimassist-dev-anonymous" not in browser.cookies
    assert browser.get("/auth/me").json() == {"email": "a@example.test", "role": "applicant"}
    assert browser.post("/auth/logout").status_code == 403
    assert nonce(browser) != old
    assert browser.post("/auth/logout").status_code == 204
    assert not browser.cookies
    assert browser.post("/auth/logout").status_code == 204
    browser.cookies.set("claimassist-dev-access", token)
    assert browser.get("/auth/me").status_code == 401
    for private in (token, old, DATA["password"], "fake-verifier"):
        assert private not in response.text + caplog.text


@pytest.mark.parametrize("path", ["/auth/login", "/auth/register"])
def test_csrf_required(browser, path):
    assert browser.post(path, json=DATA).status_code == 403
    nonce(browser)
    del browser.headers["origin"]
    assert browser.post(path, json=DATA).status_code == 403
    browser.headers["Referer"] = LOCAL_ORIGIN + "/docs"
    browser.headers["X-CSRF-Token"] = "a" * 43
    assert browser.post(path, json=DATA).status_code == 403
    nonce(browser)
    assert browser.post(path, json=dict(DATA, role="admin")).status_code == 422


def test_login_limits(browser):
    nonce(browser)
    for _ in range(5):
        assert browser.post("/auth/login", json=dict(DATA, password="wrong")).status_code == 401
    limited = browser.post("/auth/login", json=DATA)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    assert browser.post("/auth/register", json=DATA).status_code == 200


def test_cookie_attributes(browser):
    nonce(browser)
    response = browser.post("/auth/login", json=DATA)
    headers = response.headers.get_list("set-cookie")
    assert len(headers) == 3
    for header in headers:
        assert all(v in header for v in ("HttpOnly", "SameSite=lax", "Path=/"))
        assert "Domain=" not in header and "Secure" not in header
        assert 0 <= int(header.split("Max-Age=")[1].split(";")[0]) <= 900
    nonce(browser)
    cleared = browser.post("/auth/logout").headers.get_list("set-cookie")
    assert len(cleared) == 3
    for header in cleared:
        assert all(v in header for v in ("HttpOnly", "SameSite=lax", "Path=/", "Max-Age=0"))
        assert "Domain=" not in header and "Secure" not in header


def test_future_secure_defaults():
    from fastapi import Response
    from app.core.config import Settings

    settings = Settings(_env_file=None, app_env="production", auth_enabled=False)
    response = Response()
    cookies.write(response, settings, "access", "fixture", 60)
    header = response.headers["set-cookie"]
    assert header.startswith("__Host-") and "Secure" in header and "Domain=" not in header
    assert "HttpOnly" in header and "Path=/" in header and "SameSite=lax" in header


@pytest.mark.parametrize("failure", ["login", "me", "logout"])
def test_transaction_failures(browser, failure, caplog):
    nonce(browser)
    if failure != "login":
        assert browser.post("/auth/login", json=DATA).status_code == 200
        nonce(browser)
    # Use the real get_db translation boundary with a failing session context.
    browser.app.dependency_overrides.clear()
    browser.app.state.sessions = MagicMock()
    browser.app.state.sessions.return_value.__enter__.return_value = browser.db
    error = SQLAlchemyError("private-marker")
    if failure == "login":
        browser.db.begin.return_value.__exit__.side_effect = [False, error]
        response = browser.post("/auth/login", json=DATA)
    elif failure == "logout":
        browser.db.begin.return_value.__exit__.side_effect = error
        response = browser.post("/auth/logout")
    else:
        browser.db.execute.side_effect = error
        response = browser.get("/auth/me")
    assert response.status_code == 503 and "set-cookie" not in response.headers
    assert "private-marker" not in response.text + caplog.text
    assert response.headers["cache-control"] == "no-store"


def test_docs_and_preview(browser):
    paths = browser.get("/openapi.json").json()["paths"]
    for action in ("login", "register", "logout"):
        parameters = paths[f"/auth/{action}"]["post"]["parameters"]
        assert any(p["name"] == "X-CSRF-Token" and p["required"] for p in parameters)
    for action in ("me", "csrf"):
        assert "get" in paths[f"/auth/{action}"]
    from app.core.config import Settings
    app = create_app(Settings(_env_file=None, auth_enabled=False, database_url=None))
    with TestClient(app) as preview:
        assert preview.get("/app").status_code == 200
        assert preview.get("/health").status_code == 200
        assert preview.get("/auth/csrf").status_code == 404
        assert not any(p.startswith("/auth/") for p in app.openapi()["paths"])


@pytest.mark.parametrize("reason", ["missing", "disabled", "incorrect"])
def test_generic_denial(browser, reason, monkeypatch):
    nonce(browser)
    monkeypatch.setattr("app.services.session_service._dummy", lambda: "dummy")
    if reason == "missing":
        browser.db.execute.side_effect = None
        browser.db.execute.return_value.one_or_none.return_value = None
    elif reason == "disabled":
        browser.db.scalar.return_value.active = False
    data = dict(DATA, password="wrong") if reason == "incorrect" else DATA
    result = browser.post("/auth/login", json=data)
    assert result.status_code == 401 and result.json() == {"detail": "Unauthorized"}
    assert "set-cookie" not in result.headers


def test_invalid_login_input(browser):
    nonce(browser)
    for field in ["user_id", "scope_id", "active", "session_id", "exp"]:
        assert browser.post("/auth/login", json={**DATA, field: True}).status_code == 422
    assert browser.post("/auth/login", data=DATA).status_code == 415
    assert browser.post("/auth/login", content=b"bad", headers={"Content-Type": "application/json"}).status_code == 422
