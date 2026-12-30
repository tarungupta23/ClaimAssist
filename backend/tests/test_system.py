import pytest
from fastapi.testclient import TestClient

from app.core.config import ENV_FILE, Settings
from app.main import create_app

CREDENTIALS = ("DATABASE_URL", "DIRECT_DATABASE_URL", "MIGRATION_TEST_DATABASE_URL",
               "DEVELOPMENT_BRANCH_ID", "MIGRATION_TEST_BRANCH_ID", "CSRF_SECRET", "JWT_SECRET", "GEMINI_API_KEY")


@pytest.fixture
def settings(monkeypatch, tmp_path):
    for key in (*CREDENTIALS, "APP_NAME", "APP_ENV", "DEBUG"):
        monkeypatch.delenv(key, raising=False)
    env = tmp_path / ".env"
    env.write_text("APP_ENV=test\n" + "".join(f"{key}=\n" for key in CREDENTIALS))
    return Settings(_env_file=env)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_blank_credentials(settings):
    assert ENV_FILE.is_absolute() and ENV_FILE.parent.name == "backend"
    assert settings.app_env == "test"
    assert all(getattr(settings, key.lower()) is None for key in CREDENTIALS)
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200


def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "message": "Welcome to ClaimAssist API",
        "version": "0.1.0",
    }


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "ClaimAssist",
        "version": "0.1.0",
    }


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_docs(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert "/openapi.json" in response.text


def test_openapi(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "ClaimAssist"
    assert schema["info"]["version"] == "0.1.0"
    assert {"/", "/health"} <= schema["paths"].keys()


def test_unknown(client):
    assert client.get("/unknown").status_code == 404


def test_private_settings_stay_private(settings, monkeypatch, caplog):
    marker = "synthetic-test-marker"
    for key in CREDENTIALS:
        monkeypatch.setenv(key, marker)
    configured = Settings(_env_file=None)
    assert all(getattr(configured, key.lower()) is not None for key in CREDENTIALS)
    assert marker not in repr(configured)
    with TestClient(create_app(configured)) as client:
        for path in ("/", "/health", "/docs", "/redoc", "/openapi.json", "/unknown"):
            response = client.get(path)
            assert marker not in response.text
            assert marker not in str(response.headers)
    assert marker not in caplog.text
