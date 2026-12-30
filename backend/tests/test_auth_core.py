import secrets

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def enabled(**changes):
    options = dict(app_env="development", auth_enabled=True, database_url=None,
                   jwt_secret=secrets.token_urlsafe(48), csrf_secret=secrets.token_urlsafe(48))
    return Settings(_env_file=None, **(options | changes))


@pytest.mark.parametrize("changes", [
    {"jwt_secret": None}, {"csrf_secret": ""}, {"jwt_secret": "x" * 64},
    {"app_env": "production"}, {"app_origin": "http://localhost:8000"},
    {"jwt_access_minutes": 16}, {"jwt_audience": " "}, {"jwt_issuer": ""},
])
def test_invalid_settings(changes):
    with pytest.raises(ValidationError):
        enabled(**changes)


def test_separate_keys_and_preview():
    key = secrets.token_urlsafe(48)
    with pytest.raises(ValidationError) as failure:
        enabled(jwt_secret=key, csrf_secret=key)
    assert key not in str(failure.value)
    assert enabled().auth_enabled
    assert not Settings(_env_file=None, auth_enabled=False).auth_enabled
