from pathlib import Path

from typing import Literal
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


LOCAL_ORIGIN = "http://127.0.0.1:8000"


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
    policy_steward_email: str | None = None
    auth_enabled: bool = False
    app_origin: str = LOCAL_ORIGIN
    jwt_issuer: str = "claimassist-local"
    jwt_audience: str = "claimassist-browser"
    jwt_access_minutes: int = 15
    csrf_secret: SecretStr | None = None
    jwt_secret: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    extraction_enabled: bool = False
    extraction_provider: Literal["gemini"] = "gemini"
    gemini_model: str = Field("gemini-3.5-flash-lite", pattern=r"^gemini-[a-z0-9.-]{1,60}$")
    gemini_timeout: int = Field(40, ge=5, le=90)
    gemini_output_tokens: int = Field(4096, ge=256, le=8192)
    extraction_max_chars: int = Field(12000, ge=100, le=20000)
    extraction_retries: int = Field(0, ge=0, le=1)
    extraction_concurrency: int = Field(1, ge=1, le=1)

    @model_validator(mode="after")
    def validate_auth(self) -> "Settings":
        if not self.auth_enabled:
            return self
        if ("app_env" not in self.model_fields_set or self.app_env != "development"
                or self.app_origin != LOCAL_ORIGIN or self.jwt_access_minutes != 15
                or not self.jwt_issuer.strip() or not self.jwt_audience.strip()):
            raise ValueError("Authentication requires explicit local development settings.")
        for key in (self.jwt_secret, self.csrf_secret):
            value = key.get_secret_value() if key else ""
            if (len(value.encode()) < 32 or len(set(value)) < 12 or value.strip() != value
                    or value in (value + value)[1:-1]):
                raise ValueError("Supply strong independent signing keys.")
        if self.jwt_secret == self.csrf_secret:
            raise ValueError("Use different signing keys.")
        return self

    @property
    def cookie_secure(self) -> bool:
        return not (self.auth_enabled and self.app_env == "development"
                    and self.app_origin == LOCAL_ORIGIN)
