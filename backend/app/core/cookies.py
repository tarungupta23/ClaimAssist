from fastapi import Response

from app.core.config import Settings


def name(settings: Settings, kind: str) -> str:
    prefix = "__Host-claimassist-" if settings.cookie_secure else "claimassist-dev-"
    return prefix + kind


def write(response: Response, settings: Settings, kind: str, value: str = "", age: int = 0) -> None:
    options = dict(path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
    if age > 0:
        response.set_cookie(name(settings, kind), value, max_age=age, **options)
    else:
        response.delete_cookie(name(settings, kind), **options)
