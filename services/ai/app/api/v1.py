"""Placeholder for the versioned AI API."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["v1"])


class ApiV1Response(BaseModel):
    """Description returned until versioned use-case routes are added."""

    name: str = "ProtokollPal AI API"
    version: Literal["v1"] = "v1"
    status: Literal["placeholder"] = "placeholder"


@router.get("/", response_model=ApiV1Response)
async def api_v1_placeholder() -> ApiV1Response:
    """Expose a harmless index while the v1 surface is being built."""

    return ApiV1Response()
