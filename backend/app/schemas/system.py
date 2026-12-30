from typing import Literal

from pydantic import BaseModel


class DatabaseReady(BaseModel):
    status: Literal["healthy"] = "healthy"
    database: Literal["connected"] = "connected"


class DatabaseFailure(BaseModel):
    status: Literal["unhealthy"] = "unhealthy"
    database: Literal["unavailable"] = "unavailable"


class WelcomeResponse(BaseModel):
    message: str
    version: str


class HealthResponse(BaseModel):
    status: Literal["healthy"]
    service: str
    version: str
