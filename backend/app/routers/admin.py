"""Development-only administration. Search terms stay out of URLs."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.core import csrf, tokens
from app.core.authorization import require_admin
from app.routers import auth
from app.routers.web import templates
from app.routers.web_auth import account_context, fields
from app.services import admin_service as service
from app.services.session_service import Identity

router = APIRouter(prefix="/app/admin", include_in_schema=False, dependencies=[Depends(require_admin)])
Admin = Annotated[Identity, Depends(require_admin)]


def args(request: Request, db: auth.DB):
    access = tokens.verify(request.app.state.auth_settings, auth.cookie(request, "access"))
    return db, access, auth.DEVELOPMENT_SCOPE


def render(request: Request, identity: Identity, page: str, status: int = 200, **data) -> Response:
    context = account_context(request, identity)
    context.update(page=page, administration=True, actions=service.ACTIONS,
                   events=service.EVENTS, **data)
    return templates.TemplateResponse(request, "pages/admin.html", context, status_code=status)


def checked(request: Request, identity: Admin, values: dict = Depends(fields)) -> dict:
    proof = csrf.submitted(request, values.pop("csrf_token", None))
    csrf.check_session(auth.cookie(request, "companion"), proof, identity.digest)
    return values


@router.get("")
def overview(request: Request, identity: Admin, db: auth.DB) -> Response:
    return render(request, identity, "admin", **service.activity(*args(request, db), overview=True))


def listing(request: Request, identity: Identity, db: auth.DB, values: dict) -> Response:
    page = request.url.path.split("/")[-1]
    allowed = {"email", "role", "status"} if page == "users" else {"event"}
    number = values.pop("number", "1")
    if (values.keys() - allowed or not number.isdecimal() or len(number) > 6
            or len(values.get("email", "")) > 254):
        raise HTTPException(422)
    operation = service.accounts if page == "users" else service.activity
    result = operation(*args(request, db), number=int(number), **values)
    return render(request, identity, page, filters=values, **result)


@router.get("/users")
@router.get("/audit")
def index(request: Request, identity: Admin, db: auth.DB) -> Response:
    return listing(request, identity, db, {})


@router.post("/users")
@router.post("/audit")
def search(request: Request, identity: Admin, db: auth.DB, values: dict = Depends(checked)) -> Response:
    return listing(request, identity, db, values)


@router.get("/users/{uid}/{action}")
def confirm(request: Request, identity: Admin, db: auth.DB, uid: UUID, action: str) -> Response:
    target = service.details(*args(request, db), uid, action)
    return render(request, identity, "users", target=target, action=action)


@router.post("/users/{uid}/{action}")
def apply_change(request: Request, identity: Admin, db: auth.DB, uid: UUID, action: str,
                 values: dict = Depends(checked)) -> Response:
    if values.keys() != {"password", "version"}:
        raise HTTPException(422)
    request.app.state.admin_limiter.check(request.client.host, auth.DEVELOPMENT_SCOPE, identity.email)
    try:
        changed = service.change(*args(request, db), uid, action, **values)
    except service.Refused:
        return render(request, identity, "users", 403, refused=True)
    result = "updated" if changed else "unchanged"
    return RedirectResponse("/app/admin/" + result, status_code=303)


@router.get("/updated")
@router.get("/unchanged")
def result_page(request: Request, identity: Admin, db: auth.DB) -> Response:
    return render(request, identity, "users", filters={}, result=request.url.path.split("/")[-1],
                  **service.accounts(*args(request, db)))
