"""Loopback JSON registration only. No browser session is created."""
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import RegistrationRequest, RegistrationResponse
from app.services.auth_service import DEVELOPMENT_SCOPE, RateLimited, register_applicant

router = APIRouter(prefix="/auth", tags=["Local registration"])
MAX_BODY = 4096


async def registration_body(request: Request) -> RegistrationRequest:
    # Enforce the limit while reading, before FastAPI would normally parse the JSON.
    headers = request.headers
    host = headers.get("host", "").lower()
    origins = headers.getlist("origin")
    if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or len(headers.getlist("host")) != 1
            or not re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?", host)
            or origins and origins != [f"{request.url.scheme}://{host}"]
            or headers.get("sec-fetch-site") not in (None, "same-origin", "none")
            or any(key == "forwarded" or key.startswith("x-forwarded-") for key in headers)):
        raise HTTPException(403)
    if (len(headers.getlist("content-type")) != 1
            or headers["content-type"].partition(";")[0].strip().lower() != "application/json"
            or "content-encoding" in headers):
        raise HTTPException(415)
    size = headers.get("content-length", "0")
    if request.url.query or not size.isdecimal() or len(headers.getlist("content-length")) > 1:
        raise HTTPException(400)
    if len(size) > 10 or int(size) > MAX_BODY:
        raise HTTPException(413)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413)
        body.extend(chunk)
    try:
        return RegistrationRequest.model_validate_json(body)
    except ValidationError:
        # Never serialize validation details or raw input, even for invalid JSON.
        raise HTTPException(422) from None


@router.post(
    "/register", response_model=RegistrationResponse,
    openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
        "schema": RegistrationRequest.model_json_schema(),
        "example": {"email": "applicant01@example.test", "password": "synthetic example passphrase"},
    }}}},
    responses={403: {"description": "Local requests only"}, 413: {"description": "Over 4096 bytes"},
               415: {"description": "Requires JSON"}, 422: {"description": "Invalid registration"},
               429: {"description": "Retry later"}, 503: {"description": "Database unavailable"}},
)
def register(request: Request, data: Annotated[RegistrationRequest, Depends(registration_body)],
             db: Annotated[Session, Depends(get_db)]) -> RegistrationResponse:
    """Submit a synthetic .test applicant in local development. Existing addresses get the same reply."""
    try:
        register_applicant(db, data, ip=request.client.host, scope=DEVELOPMENT_SCOPE,
                           limiter=request.app.state.registration_limiter)
    except RateLimited as error:
        raise HTTPException(429, headers={"Retry-After": str(error.retry_after)}) from None
    return RegistrationResponse()
