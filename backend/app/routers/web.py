from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.routers.system import application_health, database_health
from app.schemas.system import DatabaseReady

APP_DIR = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=APP_DIR / "templates")
router = APIRouter(prefix="/app", include_in_schema=False)
diagnostics = APIRouter(prefix="/app", include_in_schema=False)


@router.get("", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "pages/home.html", {"development": request.app.state.development}
    )


@router.get("/dashboard", response_class=HTMLResponse)
@router.get("/policies", response_class=HTMLResponse)
@router.get("/claims", response_class=HTMLResponse)
@router.get("/claims/new", response_class=HTMLResponse)
@router.get("/reviewer", response_class=HTMLResponse)
@router.get("/review-queue", response_class=HTMLResponse)
def preview(request: Request) -> HTMLResponse:
    # Only these fixed routes can select a public, data-free preview.
    path = request.scope["route"].path
    page = path.rsplit("/", 1)[-1]
    return templates.TemplateResponse(
        request, f"pages/{page}.html",
        {"page": page, "reviewer": page in {"reviewer", "review-queue"}},
    )


def health_report(request: Request, connected: bool) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "partials/health.html",
        {"health": application_health(request), "connected": connected,
         "checked": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")},
        status_code=200 if connected else 503,
        headers={"X-ClaimAssist-Fragment": "health", "Cache-Control": "no-store"},
    )


@diagnostics.get("/health", response_class=HTMLResponse)
def health_partial(request: Request, result: DatabaseReady = Depends(database_health)) -> HTMLResponse:
    return health_report(request, result.database == "connected")
