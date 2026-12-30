"""Server-rendered authentication. No JSON requests or internal HTTP calls."""
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.core import cookies, csrf, tokens
from app.core.authorization import require_admin, require_applicant, require_reviewer
from app.routers import auth
from app.routers.web import templates
from app.schemas.auth import LoginRequest, RegistrationRequest, RegistrationResponse
from app.services import session_service
from app.services.auth_service import DEVELOPMENT_SCOPE, RateLimited, register_applicant

router = APIRouter(prefix="/app", include_in_schema=False, dependencies=[Depends(auth.local)])
DESTINATIONS = {"applicant": "dashboard", "reviewer": "reviewer", "admin": "admin"}


def destination(role: str) -> str:
    if role not in DESTINATIONS:
        raise HTTPException(403)
    return "/app/" + DESTINATIONS[role]


def form_page(request: Request, mode: str, status: int = 200, error: str = "",
              notice: str = "") -> Response:
    settings = request.app.state.auth_settings
    proof, signed = csrf.anonymous(settings)
    response = templates.TemplateResponse(
        request, "pages/auth.html",
        {"proof": proof, "mode": mode, "error": error, "notice": notice},
        status_code=status,
    )
    cookies.write(response, settings, "anonymous", signed, csrf.ANONYMOUS_TTL)
    return response


@router.get("/register")
@router.get("/login")
@router.get("/login/registered")
@router.get("/login/expired")
def show_form(request: Request, settings: auth.Local, db: auth.DB) -> Response:
    path = request.scope["route"].path
    mode = "register" if path == "/app/register" else "login"
    notice = {
        "/app/login/registered": RegistrationResponse().message,
        "/app/login/expired": "Your session has ended. Please sign in again.",
    }.get(path, "")
    if auth.cookie(request, "access"):
        try:
            identity = auth.current_user(request, settings, db)
        except tokens.InvalidAccess:
            response = form_page(request, mode, notice="Your session has ended. Please sign in again.")
            for kind in ("access", "companion"):
                cookies.write(response, settings, kind)
            return response

        return RedirectResponse(destination(identity.role), status_code=303)
    return form_page(request, mode, notice=notice)


async def fields(request: Request) -> dict[str, str]:
    raw = await auth.bounded_body(request, "application/x-www-form-urlencoded")
    try:
        pairs = parse_qsl(raw.decode("utf-8"), keep_blank_values=True, strict_parsing=True,
                          max_num_fields=8, errors="strict")
    except ValueError:
        raise HTTPException(422) from None
    if len(dict(pairs)) != len(pairs):
        raise HTTPException(422)
    return dict(pairs)


@router.post("/register")
@router.post("/login")
def submit(request: Request, settings: auth.Local, db: auth.DB,
           values: dict = Depends(fields)) -> Response:
    mode = request.scope["route"].path.split("/")[-1]
    if auth.cookie(request, "access"):
        raise HTTPException(403)
    try:
        proof = csrf.submitted(request, values.pop("csrf_token", None))
        csrf.check_anonymous(settings, auth.cookie(request, "anonymous"), proof)
    except HTTPException:
        return form_page(request, mode, 403, "This form has expired. Please try again below.")
    try:
        if mode == "register":
            confirmation = values.pop("confirm_password", None)
            data = RegistrationRequest.model_validate(values)
            if confirmation != data.password.get_secret_value():
                return form_page(request, mode, 422, "The passwords do not match. Enter them again.")
            register_applicant(db, data, ip=request.client.host, scope=DEVELOPMENT_SCOPE,
                               limiter=request.app.state.registration_limiter)
            return RedirectResponse("/app/login/registered", status_code=303)

        login = LoginRequest.model_validate(values)
        grant = session_service.login(db, login, settings, scope=DEVELOPMENT_SCOPE,
                                      ip=request.client.host, limiter=request.app.state.login_limiter)
        response = RedirectResponse(destination(grant.role), status_code=303)
        auth.set_session(response, settings, grant)
        return response

    except ValidationError as exc:
        field = exc.errors(include_input=False, include_context=False)[0]["loc"][0]
        message = {"email": "Enter a valid synthetic email ending in .test.",
                   "password": ("Choose a less common password with 15–128 characters."
                                if mode == "register" else "Enter your password.")}.get(
                                    field, "Check the form fields and try again.")
        return form_page(request, mode, 422, message)
    except tokens.InvalidAccess:
        return form_page(request, mode, 401, "Unable to sign in. Check your email and password.")
    except RateLimited as exc:
        response = form_page(request, mode, 429, f"Too many attempts. Retry in {exc.retry_after} seconds.")
        response.headers["Retry-After"] = str(exc.retry_after)
        return response



def account_context(request: Request, identity: session_service.Identity) -> dict:
    proof = auth.cookie(request, "companion")
    csrf.check_session(proof, proof, identity.digest)
    return {"identity": identity, "session_proof": proof, "workspace": destination(identity.role)}


def workspace(request: Request, identity: session_service.Identity) -> Response:
    page = request.scope["route"].path.rsplit("/", 1)[-1]
    context = account_context(request, identity)
    context.update(page=page, reviewer=identity.role == "reviewer")
    return templates.TemplateResponse(request, f"pages/{page}.html", context)


@router.get("/dashboard")
@router.get("/claims")
@router.get("/claims/new")
@router.get("/policies")
def applicant(request: Request, identity=Depends(require_applicant)) -> Response:
    return workspace(request, identity)


@router.get("/reviewer")
@router.get("/review-queue")
def reviewer(request: Request, identity=Depends(require_reviewer)) -> Response:
    return workspace(request, identity)


@router.get("/admin")
def administrator(request: Request, identity=Depends(require_admin)) -> Response:
    return workspace(request, identity)


@router.get("")
def home(request: Request, settings: auth.Local, db: auth.DB) -> Response:
    context = {"development": request.app.state.development}
    if auth.cookie(request, "access"):
        try:
            identity = auth.current_user(request, settings, db)
        except tokens.InvalidAccess:
            return RedirectResponse("/app/login/expired", status_code=303)
        context.update(account_context(request, identity))
    return templates.TemplateResponse(request, "pages/home.html", context)


@router.post("/logout")
def logout(request: Request, settings: auth.Local, db: auth.DB,
           values: dict = Depends(fields)) -> Response:
    if set(values) - {"csrf_token"}:
        raise HTTPException(422)
    if request.headers.get("HX-Request") == "true":
        response = Response(headers={"HX-Redirect": "/app/login"})
    else:
        response = RedirectResponse("/app/login", status_code=303)
    return auth.end_session(request, settings, db, response, values.get("csrf_token"))
