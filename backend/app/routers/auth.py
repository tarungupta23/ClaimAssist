"""Same-origin JSON authentication for explicitly enabled local development."""
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core import cookies, csrf, tokens
from app.core.config import Settings
from app.core.database import get_db
from app.schemas.auth import LoginRequest, RegistrationRequest, RegistrationResponse
from app.services import session_service as sessions
from app.services.auth_service import DEVELOPMENT_SCOPE, register_applicant

Credentials = TypeVar("Credentials", bound=LoginRequest)
MAX_BODY = 4096
DB = Annotated[Session, Depends(get_db)]


def local(request: Request) -> Settings:
    settings = request.app.state.auth_settings
    csrf.check_peer(request, settings)
    if request.url.query:
        raise HTTPException(400)
    return settings


Local = Annotated[Settings, Depends(local)]
router = APIRouter(prefix="/auth", tags=["Local authentication"], dependencies=[Depends(local)])


def cookie(request: Request, kind: str) -> str:
    return request.cookies.get(cookies.name(request.app.state.auth_settings, kind), "")


async def credentials(request: Request, schema: type[Credentials]) -> Credentials:
    if cookie(request, "access"):
        raise HTTPException(403)
    csrf.check_anonymous(request.app.state.auth_settings, cookie(request, "anonymous"),
                         csrf.submitted(request))
    body = await bounded_body(request, "application/json")
    try:
        return schema.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422) from None


async def bounded_body(request: Request, media_type: str) -> bytearray:
    headers = request.headers
    if (len(headers.getlist("content-type")) != 1
            or headers["content-type"].partition(";")[0].strip().lower() != media_type
            or "content-encoding" in headers):
        raise HTTPException(415)
    size = headers.get("content-length", "0")
    if not size.isdecimal() or len(headers.getlist("content-length")) > 1:
        raise HTTPException(400)
    if len(size) > 10 or int(size) > MAX_BODY:
        raise HTTPException(413)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413)
        body.extend(chunk)
    return body


async def registration_body(request: Request) -> RegistrationRequest:
    return await credentials(request, RegistrationRequest)


async def login_body(request: Request) -> LoginRequest:
    return await credentials(request, LoginRequest)


def documentation(schema: type[LoginRequest] | None = None) -> dict:
    extra = {"parameters": [{"in": "header", "name": "X-CSRF-Token", "required": True,
                             "schema": {"type": "string"}, "description": "From GET /auth/csrf"}]}
    if schema:
        extra["requestBody"] = {"required": True, "content": {"application/json": {
            "schema": schema.model_json_schema(),
            "example": {"email": "applicant01@example.test", "password": "synthetic example passphrase"},
        }}}
    return extra


def current_user(request: Request, settings: Local, db: DB) -> sessions.Identity:
    access = tokens.verify(settings, cookie(request, "access"))
    return sessions.current(db, access, DEVELOPMENT_SCOPE)


def clear(response: Response, settings: Settings) -> None:
    for kind in ("access", "companion", "anonymous"):
        cookies.write(response, settings, kind)


@router.get("/csrf")
def proof(request: Request, response: Response, settings: Local, db: DB) -> dict[str, str]:
    if cookie(request, "access"):
        try:
            identity = current_user(request, settings, db)
        except tokens.InvalidAccess:
            clear(response, settings)
        else:
            value = cookie(request, "companion")
            csrf.check_session(value, value, identity.digest)
            return {"csrf_token": value}
    value, signed = csrf.anonymous(settings)
    cookies.write(response, settings, "anonymous", signed, csrf.ANONYMOUS_TTL)
    return {"csrf_token": value}


@router.post("/register", openapi_extra=documentation(RegistrationRequest))
def register(request: Request, data: Annotated[RegistrationRequest, Depends(registration_body)],
             db: DB) -> RegistrationResponse:
    """Submit a synthetic applicant. Existing addresses receive the same reply."""
    register_applicant(db, data, ip=request.client.host, scope=DEVELOPMENT_SCOPE,
                       limiter=request.app.state.registration_limiter)
    return RegistrationResponse()


@router.post("/login", openapi_extra=documentation(LoginRequest))
def login(request: Request, response: Response, settings: Local,
          data: Annotated[LoginRequest, Depends(login_body)], db: DB) -> dict[str, str]:
    grant = sessions.login(db, data, settings, scope=DEVELOPMENT_SCOPE,
                           ip=request.client.host, limiter=request.app.state.login_limiter)
    set_session(response, settings, grant)
    return {"message": "Signed in."}


def set_session(response: Response, settings: Settings, grant: sessions.Grant) -> None:
    token = tokens.issue(settings, grant.access)
    remaining = grant.access.expires - tokens.now()
    if remaining <= 0:
        raise tokens.InvalidAccess()
    cookies.write(response, settings, "anonymous")
    cookies.write(response, settings, "access", token, remaining)
    cookies.write(response, settings, "companion", grant.proof, remaining)


@router.get("/me")
def me(identity: Annotated[sessions.Identity, Depends(current_user)]) -> dict[str, str]:
    return {"email": identity.email, "role": identity.role}


@router.post("/logout", status_code=204, openapi_extra=documentation())
def logout(request: Request, settings: Local, db: DB) -> Response:
    response = Response(status_code=204)
    return end_session(request, settings, db, response)


def end_session(request: Request, settings: Settings, db: Session, response: Response,
                form_value: str | None = None) -> Response:
    token = cookie(request, "access")
    if not token:
        return response  # Already signed out. No state change.
    proof = csrf.submitted(request, form_value)
    try:
        access = tokens.verify(settings, token)
        sessions.logout(db, access, DEVELOPMENT_SCOPE, cookie(request, "companion"), proof)
    except tokens.InvalidAccess:
        pass  # Expired or already revoked. Clear stale cookies only.
    clear(response, settings)
    return response
