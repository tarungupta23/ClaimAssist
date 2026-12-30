import re

import pytest

from tests.test_auth_api import browser
from tests.test_registration_service import DATA, failure


def form(browser, mode="login"):
    page = browser.get("/app/" + mode)
    assert page.status_code == 200 and "hx-history=\"false\"" in page.text
    assert 'name="role"' not in page.text and 'type="password"' in page.text
    proof = re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]
    values = dict(DATA, csrf_token=proof)
    if mode == "register":
        values["confirm_password"] = DATA["password"]
    return values


def test_registration(browser):
    for duplicate in (False, True):
        if duplicate:
            browser.db.flush.side_effect = failure()
        result = browser.post("/app/register", data=form(browser, "register"))
        assert result.history[0].status_code == 303
        assert result.url.path == "/app/login/registered"
        assert "Registration request received" in result.text
        assert "claimassist-dev-access" not in browser.cookies


@pytest.mark.parametrize("bad", [{"confirm_password": "other"}, {"email": "x@real.org"},
                                 {"password": "short"}, {"password": "PasswordPassword"},
                                 {"role": "admin"}, {"scope_id": "test"}])
def test_invalid_register(browser, bad):
    result = browser.post("/app/register", data=form(browser, "register") | bad)
    assert result.status_code == 422 and 'role="alert"' in result.text
    assert DATA["password"] not in result.text and "PasswordPassword" not in result.text
    browser.db.add.assert_not_called()


def sign_in(client, role="applicant"):
    client.db.scalar.return_value.role = role
    return client.post("/app/login", data=form(client), follow_redirects=False)


@pytest.mark.parametrize("role,slug", [("applicant","dashboard"), ("reviewer","reviewer"),
                                       ("admin","admin")])
def test_destination(browser, role, slug):
    response = sign_in(browser, role)
    assert response.status_code == 303
    assert response.headers["location"] == "/app/" + slug


@pytest.mark.parametrize("case", ["disabled", "wrong", "unknown"])
def test_generic_sign_in_failure(browser, case, monkeypatch):
    monkeypatch.setattr("app.services.session_service._dummy", lambda: "fake")
    values = form(browser)
    if case == "disabled":
        browser.db.scalar.return_value.active = False
    elif case == "unknown":
        browser.db.execute.side_effect = None
        browser.db.execute.return_value.one_or_none.return_value = None
    else:
        values["password"] = "other-private-marker"
    response = browser.post("/app/login", data=values)
    assert response.status_code == 401 and "Unable to sign in" in response.text
    assert values["password"] not in response.text and "claimassist-dev-access" not in browser.cookies


def test_form_failure_and_limit(browser):
    for i in range(6):
        response = browser.post("/app/login", data=form(browser) | {"password": "incorrect"})
        assert response.status_code == (401 if i < 5 else 429)
    assert int(response.headers["retry-after"]) > 0


def test_outage(browser):
    from app.core.database import DatabaseUnavailable
    browser.db.execute.side_effect = DatabaseUnavailable("private-marker")
    response = browser.post("/app/login", data=form(browser))
    assert response.status_code == 503 and "private-marker" not in response.text
    assert "claimassist-dev-access" not in browser.cookies


@pytest.mark.parametrize("mode", ["register","login"])
def test_form_proof(browser, mode):
    path = "/app/" + mode
    old = form(browser, mode)
    fresh = form(browser, mode)
    response = browser.post(path, data=old)
    assert response.status_code == 403 and "expired" in response.text
    assert 'name="csrf_token"' in response.text and DATA["password"] not in response.text
    assert browser.post(path, data=fresh, headers={"Origin": "https://evil.test"}).status_code == 403
    assert browser.post(path, json=DATA).status_code == 415
    assert browser.post(path, data=dict(old, email="X"*5000)).status_code == 413
    assert browser.post(path, data=DATA).status_code == 403
    assert browser.get(path+"?next=https://evil.test").status_code == 400
    browser.db.add.assert_not_called()


def test_referer(browser):
    values = form(browser)
    del browser.headers["origin"]
    assert browser.post("/app/login", data=values).status_code == 403
    response = browser.post("/app/login", data=values, follow_redirects=False,
                            headers={"Referer": "http://127.0.0.1:8000/app/login"})
    assert response.status_code == 303


def test_api_role_dependency(browser):
    from fastapi import Depends
    from app.core.authorization import require_admin

    @browser.app.get("/test-only", dependencies=[Depends(require_admin)])
    def restricted():
        return {"ok": True}

    assert browser.get("/test-only").status_code == 401
    sign_in(browser)
    assert browser.get("/test-only").status_code == 403
    browser.db.scalar.return_value.role = "admin"
    assert browser.get("/test-only").status_code == 200


ROUTES = {"applicant": ["dashboard","policies","claims","claims/new"],
          "reviewer": ["reviewer","review-queue"], "admin": ["admin"]}


@pytest.mark.parametrize("role", [None, *ROUTES])
def test_protected_matrix(browser, role):
    if role:
        sign_in(browser, role)
    for owner, pages in ROUTES.items():
        for slug in pages:
            r = browser.get("/app/"+slug, follow_redirects=False)
            assert r.headers["cache-control"] == "no-store"
            if not role:
                assert r.status_code == 303 and r.headers["location"] == "/app/login"
            elif role != owner:
                assert r.status_code == 403 and "Access denied" in r.text
                assert "a@example.test" not in r.text
            else:
                assert r.status_code == 200 and "a@example.test" in r.text
                assert "Sign out" in r.text and 'hx-history="false"' in r.text
                assert browser.cookies["claimassist-dev-access"] not in r.text
                for other in ROUTES.keys() - {role}:
                    assert all(f'href="/app/{item}"' not in r.text for item in ROUTES[other])
    for slug in ("reports","evaluation","monitoring"):
        assert browser.get("/app/"+slug).status_code == 404


def test_home(browser):
    home = browser.get("/app").text
    assert "/app/login" in home and "/app/register" in home
    assert "/app/reviewer" not in home and "/app/dashboard" not in home
    sign_in(browser, "reviewer")
    home = browser.get("/app").text
    assert "/app/reviewer" in home and "/app/dashboard" not in home
    assert "a@example.test" in home and "Sign out" in home


def test_logout_leaves_other_session_active(browser):
    from httpx import Cookies

    sign_in(browser)
    first = browser.db.grant
    first_cookies = Cookies(browser.cookies)
    browser.cookies.clear()
    sign_in(browser)
    second = browser.db.grant
    proof = browser.cookies["claimassist-dev-companion"]
    assert browser.post("/app/logout", data={"csrf_token": proof}).url.path == "/app/login"
    assert second.revoked_at is not None and first.revoked_at is None

    # The mock returns one grant per lookup. Restore the first browser's row and cookies.
    browser.db.grant = first
    browser.cookies = first_cookies
    assert browser.get("/app/dashboard", follow_redirects=False).status_code == 200


def test_logout(browser):
    sign_in(browser)
    page = browser.get("/app/dashboard")
    token = browser.cookies["claimassist-dev-access"]
    proof = re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]
    assert browser.post("/app/logout", data={"csrf_token":"bad"}).status_code == 403
    assert browser.get("/app/dashboard").status_code == 200
    response = browser.post("/app/logout", data={"csrf_token":proof}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/app/login"
    assert not browser.cookies and browser.db.grant.revoked_at is not None
    assert browser.get("/app/dashboard").url.path == "/app/login"
    browser.cookies.set("claimassist-dev-access", token, domain="127.0.0.1", path="/")
    assert browser.get("/app/dashboard").url.path == "/app/login/expired"


@pytest.mark.parametrize("case", ["expired","disabled","revoked"])
def test_expiration(browser, case):
    from datetime import datetime, timezone
    sign_in(browser)
    if case == "disabled":
        browser.db.scalar.return_value.active = False
    elif case == "expired":
        browser.db.grant.expires_at = datetime.fromtimestamp(1,timezone.utc)
    else:
        browser.db.grant.revoked_at = datetime.now(timezone.utc)
    fragment = browser.get("/app/dashboard", headers={"HX-Request":"true"})
    assert fragment.headers["hx-redirect"] == "/app/login/expired" and not fragment.text
    result = browser.get("/app/dashboard")
    assert result.url.path == "/app/login/expired" and "session has ended" in result.text
    assert "a@example.test" not in result.text
