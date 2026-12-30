"""Anonymous signed proof and authenticated session-bound proof."""
import hashlib
import hmac
import re
from secrets import token_urlsafe

from fastapi import HTTPException, Request

from app.core.config import Settings
from app.core.tokens import now

ANONYMOUS_TTL = 600
_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def _signature(settings: Settings, payload: str) -> str:
    if not settings.auth_enabled or not settings.csrf_secret:
        raise HTTPException(403)
    key = settings.csrf_secret.get_secret_value().encode()
    return hmac.digest(key, payload.encode(), "sha256").hex()


def anonymous(settings: Settings) -> tuple[str, str]:
    nonce = token_urlsafe(32)
    payload = f"{nonce}.{now() + ANONYMOUS_TTL}"
    return nonce, f"{payload}.{_signature(settings, payload)}"


def check_anonymous(settings: Settings, cookie: str, proof: str) -> None:
    match = re.fullmatch(r"([A-Za-z0-9_-]{43})\.([0-9]{10})\.([a-f0-9]{64})", cookie)
    if not match or not _FORMAT.fullmatch(proof):
        raise HTTPException(403)
    nonce, expiry, signature = match.groups()
    if (not hmac.compare_digest(signature, _signature(settings, f"{nonce}.{expiry}"))
            or int(expiry) <= now() or not hmac.compare_digest(nonce, proof)):
        raise HTTPException(403)


def check_session(cookie: str, proof: str, stored: bytes) -> None:
    if (not _FORMAT.fullmatch(cookie) or not _FORMAT.fullmatch(proof)
            or not hmac.compare_digest(cookie, proof)
            or not hmac.compare_digest(digest(cookie), stored)):
        raise HTTPException(403)


def check_peer(request: Request, settings: Settings) -> None:
    headers = request.headers
    if (not settings.auth_enabled or not request.client or request.client.host != "127.0.0.1"
            or headers.getlist("host") != ["127.0.0.1:8000"] or request.url.scheme != "http"
            or headers.get("sec-fetch-site") not in (None, "same-origin", "none")
            or any(k == "forwarded" or k.startswith("x-forwarded-") for k in headers)):
        raise HTTPException(403)
    origins = headers.getlist("origin")
    if origins and origins != [settings.app_origin]:
        raise HTTPException(403)
    if request.method not in ("GET", "HEAD") and not origins:
        refs = headers.getlist("referer")
        if len(refs) != 1 or not refs[0].startswith(settings.app_origin + "/"):
            raise HTTPException(403)


def submitted(request: Request, form_value: str | None = None) -> str:
    """Future validated forms can supply their hidden field instead of the HTMX/JSON header."""
    values = request.headers.getlist("x-csrf-token")
    if form_value is not None:
        values.append(form_value)
    if len(values) != 1 or not _FORMAT.fullmatch(values[0]):
        raise HTTPException(403)
    return values[0]
