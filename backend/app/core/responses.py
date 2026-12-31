"""Keep browser errors readable and API responses machine-readable."""
from collections.abc import Awaitable, Callable
from http import HTTPStatus

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException

from app.services.storage.base import InvalidPDF, StorageError
from app.core.cookies import name as cookie_name
from app.core.database import DatabaseUnavailable
from app.core.tokens import InvalidAccess
from app.services.auth_service import RateLimited
from app.services.admin_service import Refused
from app.routers.web import health_partial, health_report, templates
from app.schemas.system import DatabaseFailure


def is_web(request: Request) -> bool:
    return request.url.path.split("/", 2)[1] == "app"


def error_response(request: Request, code: int) -> Response:
    try:
        title = HTTPStatus(code).phrase
    except ValueError:
        title = "Request failed"
    if code == 403 and is_web(request):
        title = 'Access denied'
    if not is_web(request):
        return JSONResponse({"detail": title}, status_code=code)
    if request.headers.get("HX-Request") == "true" or request.scope.get("endpoint") is health_partial:
        return HTMLResponse("<p role='alert'>Request failed. Please try again.</p>", status_code=code)
    return templates.TemplateResponse(
        request, "pages/error.html", {"code": code, "title": title}, status_code=code
    )


def configure_responses(api: FastAPI) -> None:
    @api.exception_handler(InvalidPDF)
    async def invalid_pdf(request: Request, exc: InvalidPDF):
        return error_response(request, 413 if str(exc) == "file_too_large" else 422)

    @api.exception_handler(StorageError)
    async def storage_error(request: Request, exc: StorageError):
        return error_response(request, 503)

    @api.exception_handler(InvalidAccess)
    async def denied(request: Request, exc: InvalidAccess) -> Response:
        if is_web(request):
            settings = request.app.state.auth_settings
            expired = cookie_name(settings, "access") in request.cookies
            path = "/app/login/expired" if expired else "/app/login"
            if request.headers.get("HX-Request") == "true":
                return Response(status_code=200, headers={"HX-Redirect": path})
            return RedirectResponse(path, status_code=303)
        return error_response(request, 401)

    @api.exception_handler(Refused)
    async def forbidden(request: Request, exc: Refused) -> Response:
        return error_response(request, 403)

    @api.exception_handler(RateLimited)
    async def throttled(request: Request, exc: RateLimited) -> Response:
        response = error_response(request, 429)
        response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @api.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        response = error_response(request, exc.status_code)
        for name, value in (exc.headers or {}).items():
            if name.lower() in {"allow", "retry-after", "www-authenticate"}:
                response.headers[name] = value
        return response

    @api.exception_handler(DatabaseUnavailable)
    async def unavailable(request: Request, exc: DatabaseUnavailable) -> Response:
        if request.scope.get("endpoint") is health_partial:
            return health_report(request, connected=False)
        if is_web(request):
            return error_response(request, 503)
        if request.url.path.startswith("/auth/"):
            return error_response(request, 503)
        return JSONResponse(DatabaseFailure().model_dump(), status_code=503)

    @api.middleware("http")
    async def safe_responses(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            response = await call_next(request)
        except Exception:
            # Keep unexpected exception text out of responses and server tracebacks.
            response = error_response(request, 500)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith(("/auth/", "/api/v1/")):
            response.headers["Cache-Control"] = "no-store"
        if is_web(request):
            if request.app.state.auth_enabled:
                response.headers["Referrer-Policy"] = "same-origin"
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'self'; object-src 'none'"
            )
        return response
