import re

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.core.security import validate_password

_ATOM = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


class LoginRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True, frozen=True)

    email: str = Field(max_length=320, repr=False, description="Synthetic ASCII .test address")
    password: SecretStr = Field(repr=False, description="15–128 characters, preserved exactly")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip()
        if not value.isascii() or len(value) > 254:
            raise ValueError("Invalid synthetic address.")
        local, _, domain = value.lower().partition("@")
        if (len(local) > 64 or not re.fullmatch(rf"{_ATOM}(?:\.{_ATOM})*", local)
                or not re.fullmatch(rf"(?:{_LABEL}\.)+test", domain)):
            raise ValueError("Invalid synthetic address.")
        return f"{local}@{domain}"

    @field_validator("password")
    @classmethod
    def bounded_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Invalid password length.")
        return value


class RegistrationRequest(LoginRequest):
    @field_validator("password")
    @classmethod
    def password_policy(cls, value: SecretStr) -> SecretStr:
        validate_password(value.get_secret_value())
        return value


class RegistrationResponse(BaseModel):
    message: str = "Registration request received. You can continue to sign in when available."
