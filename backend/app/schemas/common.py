from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


class ReadinessCheck(BaseModel):
    name: str
    healthy: bool
    detail: Optional[str] = None


class ReadinessResponse(BaseModel):
    status: str
    checks: List[ReadinessCheck]
    version: str


class MessageResponse(BaseModel):
    message: str


class PaginationMeta(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)
    total: int = 0
    pages: int = 0


class Page(BaseModel, Generic[T]):
    items: List[T]
    meta: PaginationMeta
