from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app
from app.services import auth_service
from tests.test_auth_core import enabled
from tests.test_registration_service import DATA, failure

PATH = "/auth/register"
BASE = "http://127.0.0.1:8000"


@pytest.fixture
def client(monkeypatch):
    app = create_app(enabled())
    db = MagicMock()
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(auth_service, "hash_password", lambda _: "encoded-private-marker")
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 4567)) as browser:
        browser.db = db
        browser.headers["Origin"] = BASE
        browser.headers["X-CSRF-Token"] = browser.get("/auth/csrf").json()["csrf_token"]
        yield browser


def test_response_and_duplicate(client, caplog):
    first = client.post(PATH, json=DATA)
    assert first.status_code == 200 and "set-cookie" not in first.headers
    assert first.json() == {"message": "Registration request received. You can continue to sign in when available."}
    client.db.flush.side_effect = failure()
    for email in (DATA["email"], DATA["email"].strip().lower()):
        response = client.post(PATH, json=dict(DATA, email=email))
        assert response.status_code == 200 and response.json() == first.json()
    for marker in (DATA["email"], DATA["password"], "encoded-private-marker", "private-detail"):
        assert marker not in caplog.text + first.text + str(first.headers)


@pytest.mark.parametrize("change", [
    {"email": "bad"}, {"email": None}, {"password": None}, {"password": "short"},
    {"password": "x" * 129}, {"password": "passwordpassword"}, {"role": "admin"},
    {"role": "reviewer"}, {"scope_id": "private-marker"}, {"active": True},
    {"password": {"token": "private-marker"}}, {"admin": True}, {"password_hash": "private-marker"},
])
def test_invalid_input(client, change, caplog):
    data = {k: v for k, v in dict(DATA, **change).items() if v is not None}
    r = client.post(PATH, json=data)
    assert r.status_code == 422 and set(r.json()) == {"detail"}
    assert DATA["password"] not in r.text + caplog.text
    assert "private-marker" not in r.text + caplog.text
    client.db.begin.assert_not_called()


def test_unicode_and_origin(client):
    assert client.post(PATH, json=dict(DATA, password=" 星 river and mountain "),
                       headers={"Origin": BASE}).status_code == 200
    assert PATH in client.get("/openapi.json").json()["paths"]


def test_throttle_before_hash(client, monkeypatch):
    hasher = MagicMock(return_value="fixture")
    monkeypatch.setattr(auth_service, "hash_password", hasher)
    for _ in range(5):
        assert client.post(PATH, json=DATA).status_code == 200
    r = client.post(PATH, json=dict(DATA, email=DATA["email"].strip().lower()))
    assert r.status_code == 429 and 1 <= int(r.headers["Retry-After"]) <= 900
    assert hasher.call_count == 5


@pytest.mark.parametrize("headers", [{"Origin": "https://untrusted.test"}, {"Origin": "null"},
                                     {"Host": "untrusted.test"}, {"X-Forwarded-For": "127.0.0.1"},
                                     {"Sec-Fetch-Site": "cross-site"}])
def test_untrusted(client, headers):
    assert client.post(PATH, json=DATA, headers=headers).status_code == 403


def test_body_bounds(client):
    assert client.post(PATH, data=DATA).status_code == 415
    assert client.post(PATH, json={"email": "x" * 5000}).status_code == 413
    headers = {"Content-Type": "application/json"}
    assert client.post(PATH, content=iter([b"x" * 4097]), headers=headers).status_code == 413
    r = client.post(PATH, content=b'{"password":"private-marker"', headers=headers)
    assert r.status_code == 422 and "private-marker" not in r.text


def test_safe_failures(client, caplog):
    client.db.flush.side_effect = failure("23514")
    r = client.post(PATH, json=DATA)
    assert r.status_code == 503 and r.json() == {"detail": "Service Unavailable"}
    client.db.flush.side_effect = RuntimeError("private-detail")
    r = client.post(PATH, json=DATA)
    assert r.status_code == 500 and "private-detail" not in r.text + caplog.text
    client.app.dependency_overrides.clear()
    assert client.post(PATH, json=DATA).status_code == 503


def test_implicit_environment_disabled(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app(Settings(_env_file=None, database_url=None, auth_enabled=False))
    assert PATH not in app.openapi()["paths"]


def test_disabled_in_production():
    app = create_app(Settings(_env_file=None, app_env="production", database_url=None, auth_enabled=False))
    with TestClient(app) as browser:
        assert browser.post(PATH, json=DATA).status_code == 404
        assert PATH not in browser.get("/openapi.json").json()["paths"]
