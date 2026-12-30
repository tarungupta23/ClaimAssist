from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        hide_input_in_errors=True,
        extra="ignore",
    )

    app_name: str = "ClaimAssist"
    app_env: str = "development"
    debug: bool = False
    database_url: SecretStr | None = None
    direct_database_url: SecretStr | None = None
    migration_test_database_url: SecretStr | None = None
    development_branch_id: SecretStr | None = None
    migration_test_branch_id: SecretStr | None = None
    jwt_secret: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
