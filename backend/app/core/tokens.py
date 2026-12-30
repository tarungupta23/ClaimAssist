from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

import jwt

from app.core.config import Settings


class InvalidAccess(Exception):
    """Authentication failed."""


@dataclass(frozen=True, repr=False)
class Access:
    user_id: UUID
    session_id: UUID
    issued: int
    expires: int


def now() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def _key(settings: Settings) -> str:
    if not settings.auth_enabled or not settings.jwt_secret:
        raise InvalidAccess()
    return settings.jwt_secret.get_secret_value()


def issue(settings: Settings, access: Access) -> str:
    return jwt.encode({
        "sub": str(access.user_id), "jti": str(access.session_id),
        "iat": access.issued, "nbf": access.issued, "exp": access.expires,
        "iss": settings.jwt_issuer, "aud": settings.jwt_audience, "purpose": "access",
    }, _key(settings), algorithm="HS256")


def verify(settings: Settings, token: str) -> Access:
    if not token or len(token) > 2048:
        raise InvalidAccess()
    try:
        claims = jwt.decode(
            token, _key(settings), algorithms=["HS256"], issuer=settings.jwt_issuer,
            audience=settings.jwt_audience, options={
                "strict_aud": True,
                "require": ["sub", "jti", "iat", "nbf", "exp", "iss", "aud", "purpose"],
            },
        )
        if any(type(claims[k]) is not int for k in ("iat", "nbf", "exp")):
            raise InvalidAccess()
        issued, expires = claims["iat"], claims["exp"]
        if (claims["purpose"] != "access" or issued != claims["nbf"]
                or not issued <= now() < expires or expires - issued > 900):
            raise InvalidAccess()
        user, session = UUID(claims["sub"]), UUID(claims["jti"])
        if (str(user) != claims["sub"] or str(session) != claims["jti"]
                or user.version != 4 or session.version != 4):
            raise InvalidAccess()
        return Access(user, session, issued, expires)
    except (jwt.PyJWTError, ValueError, TypeError, AttributeError, OverflowError):
        raise InvalidAccess() from None
