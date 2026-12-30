import re
from unittest.mock import MagicMock
from urllib.parse import urljoin, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import DatabaseUnavailable, get_db
from app.main import create_app


@pytest.fixture
def client():
    settings = Settings(_env_file=None, app_env="development", database_url=None, direct_database_url=None)
    with TestClient(create_app(settings)) as browser:
        yield browser


def test_page_and_layout(client):
    page = client.get("/app")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert page.template.name == "pages/home.html"
    for text in ("<nav", "<footer", "<title>ClaimAssist", "Synthetic data only",
                 'hx-get="/app/health"', 'hx-target="#result"', 'id="result"',
                 'hx-swap="innerHTML"', 'name="viewport"'):
        assert text in page.text
    assert "/app" not in client.get("/openapi.json").json()["paths"]


@pytest.mark.parametrize("asset", [
    "css/main.css", "vendor/bootstrap/css/bootstrap.min.css",
    "vendor/bootstrap-icons/bootstrap-icons.min.css", "vendor/htmx/htmx.min.js",
])
def test_local_assets(client, asset):
    path = "/static/" + asset
    assert path in client.get("/app").text
    response = client.get(path)
    assert response.status_code == 200 and response.content
    assert ("javascript" if asset.endswith(".js") else "text/css") in response.headers["content-type"]


def test_icon_font(client):
    font = client.get("/static/vendor/bootstrap-icons/fonts/bootstrap-icons.woff2")
    assert font.content.startswith(b"wOF2")


def test_partial_matches_api(client):
    session = MagicMock()
    session.scalar.return_value = 1
    client.app.dependency_overrides[get_db] = lambda: session
    assert "not checked yet" in client.get("/app").text
    client.get("/health")
    session.scalar.assert_not_called()
    result = client.get("/app/health", headers={"HX-Request": "true"})
    session.scalar.assert_called_once()
    assert "Connected" in result.text and "UTC" in result.text
    assert result.status_code == 200
    assert result.headers["content-type"].startswith("text/html")
    assert "<html" not in result.text
    for value in client.get("/health").json().values():
        assert value in result.text


def test_untrusted_template_value_and_secret(client):
    client.app.title = "<script>alert(1)</script>"
    client.app.state.database_url = "private-test-marker"
    html = client.get("/app/health").text
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "private-test-marker" not in html + client.get("/app").text


def test_unavailable_report(client):
    response = client.get("/app/health", headers={"HX-Request": "true"})
    assert response.status_code == 503
    assert response.headers["X-ClaimAssist-Fragment"] == "health"
    assert "Unavailable" in response.text and "healthy" in response.text
    assert "retry" in response.text and "<html" not in response.text


@pytest.mark.parametrize("env", ["production", "staging"])
def test_non_development(env):
    settings = Settings(_env_file=None, app_env=env, debug=True, database_url=None,
                        direct_database_url=None, jwt_secret="private-marker")
    app = create_app(settings)
    assert not app.debug
    with TestClient(app) as browser:
        html = browser.get("/app").text
        for marker in ("Development check", "/app/health", "health.js", "private-marker"):
            assert marker not in html
        assert browser.get("/app/health").status_code == 404
        assert browser.get("/health").json()["status"] == "healthy"
        assert browser.get("/health/db").json() == {"status": "unhealthy", "database": "unavailable"}


@pytest.mark.parametrize("code", [404, 500, 503])
def test_safe_errors(code, caplog):
    app = create_app(Settings(_env_file=None, app_env="production", database_url=None))

    def fail():
        if code == 503:
            raise DatabaseUnavailable("private-marker")
        raise RuntimeError("private-marker")

    if code != 404:
        app.add_api_route("/app/test", fail)
        app.add_api_route("/api/test", fail)
    with TestClient(app) as browser:
        page = browser.get("/app/test")
        fragment = browser.get("/app/test", headers={"HX-Request": "true"})
        api = browser.get("/api/test")
        assert "<html" in page.text and "Return home" in page.text
        assert "ClaimAssist" in page.text and str(code) in page.text
        assert "<html" not in fragment.text and "alert" in fragment.text
        assert api.headers["content-type"] == "application/json"
        for response in (page, fragment, api):
            assert response.status_code == code
            assert "private-marker" not in response.text and "Traceback" not in response.text
            assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "private-marker" not in caplog.text


def test_headers_and_assets(client):
    response = client.get("/app")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "content-security-policy" not in client.get("/docs").headers
    assert client.get("/static/js/health.js").status_code == 200
    for path in (".env.example", "%2e%2e/core/config.py", "%2e%2e/%2e%2e/.env.example",
                 "templates/base.html", "evaluation/reports/summary.json"):
        assert client.get("/static/" + path).status_code == 404


def test_navigation_and_headings(client):
    for path in ("/app", "/app/dashboard", "/app/policies", "/app/claims",
                 "/app/claims/new", "/app/reviewer", "/app/review-queue", "/app/missing"):
        html = client.get(path).text
        levels = [int(n) for n in re.findall(r"<h([1-6])\b", html)]
        assert levels[0] == 1 and levels.count(1) == 1
        assert all(b <= a + 1 for a, b in zip(levels, levels[1:]))
        for href in re.findall(r'<a [^>]*href="([^"]+)"', html):
            target = urlsplit(urljoin(path, href))
            assert not target.netloc
            response = client.get(target.path)
            assert response.status_code == (404 if target.path == "/app/missing" else 200)
            if target.fragment:
                assert f'id="{target.fragment}"' in response.text


def test_failed_refresh_is_not_a_report(client):
    def fail():
        raise RuntimeError("private-marker")

    client.app.dependency_overrides[get_db] = fail
    response = client.get("/app/health", headers={"HX-Request": "true"})
    assert response.status_code == 500
    assert "X-ClaimAssist-Fragment" not in response.headers
    assert "<html" not in response.text and "private-marker" not in response.text


def test_private_paths_absent(client):
    for path in ("/static/.env", "/static/../templates/base.html", "/dashboard",
                 "/evaluation", "/reports", "/monitoring"):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("path,heading", [
    ("dashboard", "Applicant dashboard"), ("policies", "Policies"),
    ("claims", "My claims"), ("claims/new", "New Claim"),
    ("reviewer", "Reviewer overview"), ("review-queue", "Review queue"),
])
def test_workspace(client, path, heading):
    client.app.state.database_url = "private-test-marker"
    response = client.get("/app/" + path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert f"<h1>{heading}</h1>" in html
    assert "Demo preview" in html and "Synthetic data only" in html
    assert f'href="/app/{path}" aria-current="page"' in html
    assert "private-test-marker" not in html
    assert "mobile-menu" in html and "desktop-menu" in html
    reviewer = path in {"reviewer", "review-queue"}
    assert ('href="/app/review-queue"' in html) == reviewer
    assert ('href="/app/claims/new"' in html) != reviewer
    assert "/app/" + path not in client.get("/openapi.json").json()["paths"]
    assert client.post("/app/" + path).status_code == 405


def test_landing_links_and_workflow(client):
    html = client.get("/app").text
    assert "Demo in development" in html and "Explore Dashboard" in html
    assert html.count("<li>") == 6
    for path in ("/app/dashboard", "/app/reviewer", "/static/images/claim.svg"):
        assert path in html and client.get(path).status_code == 200
    assert "Development check" in html


def test_disabled_claim_preview(client):
    html = client.get("/app/claims/new").text
    controls = re.findall(r"<(?:input|select|button)\b[^>]*>", html)
    assert len(controls) == 8 and all("disabled" in tag for tag in controls)
    for name in ("policy", "amount", "start", "end", "documents"):
        assert f'for="{name}"' in html and f'id="{name}"' in html


def test_empty_data_and_private_tools(client):
    html = client.get("/app/dashboard").text
    assert html.count("Unavailable") == 3
    assert "<tbody></tbody>" in html
    assert "Discrepancy flagged" in client.get("/app/claims").text
    for suffix in ("evaluation", "reports", "monitoring", "benchmarks", "evaluation/run"):
        for prefix in ("/app/", "/api/v1/"):
            assert client.get(prefix + suffix).status_code == 404
