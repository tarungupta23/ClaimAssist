from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services import admin_service as service
from tests.test_auth_api import browser
from tests.test_web_auth import sign_in


@pytest.fixture
def manager(browser):
    sign_in(browser, "admin")
    browser.proof = {"csrf_token": browser.cookies["claimassist-dev-companion"]}
    return browser


@pytest.mark.parametrize("role", [None, "applicant", "reviewer", "disabled", "revoked"])
def test_admin_boundary(browser, role):
    if role:
        sign_in(browser, role if role in ("applicant", "reviewer") else "admin")
    if role == "disabled":
        browser.db.scalar.return_value.active = False
    if role == "revoked":
        browser.db.grant.revoked_at = datetime.now(timezone.utc)
    for path in ("", "/users", "/audit", f"/users/{uuid4()}/disable"):
        response = browser.get("/app/admin"+path, follow_redirects=False)
        assert response.status_code == (403 if role in ("applicant", "reviewer") else 303)
    response = browser.post(f"/app/admin/users/{uuid4()}/reviewer", data={"role":"admin"},
                            follow_redirects=False)
    assert response.status_code in (303, 403)


def test_overview(manager, monkeypatch):
    row = SimpleNamespace(created_at=datetime.now(timezone.utc), event_code="role_changed",
                          reason_code="role_change", actor="admin@example.test", subject="staff@example.test")
    monkeypatch.setattr(service, "activity", lambda *a, **kw: dict(
        counts=(12,11,9,2,1), rows=[row], number=1, more=False))
    for path in ("", "/audit"):
        response = manager.get("/app/admin"+path)
        assert response.status_code == 200 and "Role changed" in response.text
        assert "staff@example.test" in response.text and "fake-verifier" not in response.text
        assert response.headers["cache-control"] == "no-store"
        assert 'hx-history="false"' in response.text and "/app/admin/users" in response.text
        assert "/app/claims" not in response.text and "/app/reviewer" not in response.text
        assert manager.cookies["claimassist-dev-access"] not in response.text


def test_account_ui(manager, monkeypatch):
    row = SimpleNamespace(id=uuid4(), email="staff@example.test", active=True, role="applicant",
                          created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc))
    listing = MagicMock(return_value=dict(rows=[row], number=2, more=True))
    monkeypatch.setattr(service, "accounts", listing)
    response = manager.post("/app/admin/users", data=dict(manager.proof, email="staff", role="applicant",
                                                         status="active", number="2"))
    assert response.status_code == 200 and row.email in response.text
    assert "Previous" in response.text and "Next" in response.text
    assert listing.call_args.kwargs == dict(email="staff", role="applicant", status="active", number=2)
    monkeypatch.setattr(service, "details", lambda *a: row)
    path = f"/app/admin/users/{row.id}/reviewer"
    assert path in response.text
    page = manager.get(path)
    assert 'type="password"' in page.text and "Make reviewer" in page.text
    change = MagicMock(return_value=True)
    monkeypatch.setattr(service, "change", change)
    data = dict(manager.proof, version=row.updated_at.isoformat(), password=uuid4().hex)
    result = manager.post(path, data=data)
    assert result.history[0].status_code == 303 and "Account updated" in result.text
    assert data["password"] not in result.text
    change.side_effect = service.Refused()
    refused = manager.post(path, data=data)
    assert refused.status_code == 403 and data["password"] not in refused.text


@pytest.mark.parametrize("case", ["csrf", "origin", "password", "role", "version"])
def test_direct_post(manager, case, monkeypatch):
    change = MagicMock()
    monkeypatch.setattr(service, "change", change)
    data = dict(manager.proof, version="v", password=uuid4().hex)
    if case == "csrf":
        data["csrf_token"] = "invalid"
    elif case == "role":
        data["role"] = "admin"
    elif case == "origin":
        manager.headers["Origin"] = "https://other.test"
    else:
        del data[case]
    response = manager.post(f"/app/admin/users/{uuid4()}/disable", data=data)
    assert response.status_code in (403, 422)
    change.assert_not_called()
