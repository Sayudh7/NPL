"""Shared pagination and system status schemas."""

from pydantic import BaseModel


class PaginationMeta(BaseModel):
    """Pagination metadata returned on list endpoints."""

    page: int
    page_size: int
    total_items: int
    total_pages: int


class PaginatedResponse[T](BaseModel):
    """Standard paginated response envelope."""

    items: list[T]
    meta: PaginationMeta


class HealthResponse(BaseModel):
    """Health check response confirming API and PostgreSQL readiness."""

    status: str
    app_name: str
    environment: str
    database: str
