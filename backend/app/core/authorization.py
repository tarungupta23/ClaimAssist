"""Apply an exact role requirement after the database-backed session check."""
from typing import Annotated

from fastapi import Depends, HTTPException

from app.routers.auth import current_user as require_authenticated_user
from app.services.session_service import Identity

Authenticated = Annotated[Identity, Depends(require_authenticated_user)]


def require_role(role: str):
    def authorize(identity: Authenticated) -> Identity:
        if identity.role != role:
            raise HTTPException(403)
        return identity

    return authorize


require_applicant = require_role("applicant")
require_reviewer = require_role("reviewer")
require_admin = require_role("admin")
