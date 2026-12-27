from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.sources.schemas import SourceFreshnessResponse


class SourceResponse(BaseModel):
    name: str
    url: str
    apply_url: str | None = None


class HealthResponse(BaseModel):
    status: str


class JobResponse(BaseModel):
    id: UUID
    company_name: str
    title: str
    apply_url: str
    location: str
    listed_at: datetime | None
    first_seen_at: datetime
    categories: list[str] = []
    sources: list[SourceResponse]


class JobPageResponse(BaseModel):
    items: list[JobResponse]
    offset: int
    limit: int
    total: int
    source_freshness: list[SourceFreshnessResponse]
