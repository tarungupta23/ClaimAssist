from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import Settings
from app.core.database import lifespan
from app.core.responses import configure_responses
from app.routers import admin, web_auth, intake, evidence, verification
from app.routers.auth import router as auth
from app.services.auth_service import RegistrationLimiter
from app.routers.system import router
from app.routers.web import APP_DIR, diagnostics, router as web_router


class UploadLimiter(RegistrationLimiter):
    ACCOUNT_LIMIT = 24
    IP_LIMIT = 60


def create_app(settings: Settings) -> FastAPI:
    api = FastAPI(
        debug=False,
        lifespan=lifespan,
        title=settings.app_name,
        version="0.1.0",
        description=(
            "ClaimAssist supports review of synthetic health claims against a "
            "fictional policy. This initial API provides service information "
            "and separate liveness and database readiness checks."
        ),
    )
    api.state.database_url = settings.database_url

    api.state.auth_enabled = settings.auth_enabled
    api.state.development = settings.app_env == "development"
    configure_responses(api)
    if api.state.development:
        api.include_router(diagnostics)
        if settings.auth_enabled:
            api.state.auth_settings = settings
            api.state.login_limiter = RegistrationLimiter()
            api.state.registration_limiter = RegistrationLimiter()
            api.include_router(auth)
            api.state.upload_limiter = UploadLimiter()
            api.include_router(verification.router, prefix="/app", include_in_schema=False)
            api.include_router(evidence.router, prefix="/app", include_in_schema=False)
            api.include_router(intake.router, prefix="/app", include_in_schema=False)
            api.include_router(intake.router, prefix="/api/v1")
            api.include_router(web_auth.router)
            api.state.admin_limiter = RegistrationLimiter()
            api.include_router(admin.router)

    api.include_router(router)
    api.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    if not settings.auth_enabled:
        api.include_router(web_router)
    return api


app = create_app(Settings())
