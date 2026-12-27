import logging
from collections.abc import Iterator
from threading import BoundedSemaphore
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import make_get_session
from app.core.db_models import JobPosting
from app.jobs.categories import JobCategory
from app.jobs.repository import fetch_source_freshness, fetch_sources_by_job, query_jobs
from app.jobs.schemas import HealthResponse, JobPageResponse, JobResponse, SourceResponse

logger = logging.getLogger(__name__)


def create_router(session_factory: sessionmaker[Session] | None = None) -> APIRouter:
    router = APIRouter()
    get_session = make_get_session(session_factory)
    job_search_slots = BoundedSemaphore(4)

    def limit_job_search_concurrency() -> Iterator[None]:
        if not job_search_slots.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="too many concurrent job searches")
        try:
            yield
        finally:
            job_search_slots.release()

    @router.get("/health", response_model=HealthResponse)
    def health(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
        try:
            session.execute(text("select 1"))
        except Exception as error:
            logger.exception("api.health.failed error=%s", error)
            raise HTTPException(status_code=503, detail="database unavailable") from error
        return HealthResponse(status="ok")

    @router.get(
        "/v1/jobs",
        response_model=JobPageResponse,
        dependencies=[Depends(limit_job_search_concurrency)],
    )
    def list_jobs(
        *,
        q: Annotated[str | None, Query(max_length=200)] = None,
        location: Annotated[str | None, Query(max_length=200)] = None,
        remote: bool | None = None,
        company: Annotated[str | None, Query(max_length=200)] = None,
        posted_within_hours: Annotated[int | None, Query(ge=1, le=87600)] = None,
        listed_within_hours: Annotated[int | None, Query(ge=1, le=87600)] = None,
        sources: Annotated[list[str] | None, Query(max_length=100)] = None,
        categories: Annotated[list[JobCategory] | None, Query(max_length=20)] = None,
        sort_by: Literal["company_name", "listed_at"] = "listed_at",
        sort_direction: Literal["asc", "desc"] = "desc",
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        session: Annotated[Session, Depends(get_session)],
    ) -> JobPageResponse:
        jobs, total = query_jobs(
            session,
            q=q,
            location=location,
            remote=remote,
            company=company,
            posted_within_hours=posted_within_hours,
            listed_within_hours=listed_within_hours,
            sources=sources,
            categories=[category.value for category in categories] if categories else None,
            sort_by=sort_by,
            sort_direction=sort_direction,
            offset=offset,
            limit=limit,
        )
        sources_by_job = fetch_sources_by_job(session, [job.id for job in jobs])
        return JobPageResponse(
            items=[_job_response(job, sources_by_job[job.id]) for job in jobs],
            offset=offset,
            limit=limit,
            total=total,
            source_freshness=fetch_source_freshness(session),
        )

    return router


def _job_response(job: JobPosting, sources: list[SourceResponse]) -> JobResponse:
    return JobResponse(
        id=job.id,
        company_name=job.company_name,
        title=job.title,
        apply_url=job.apply_url,
        location=job.location,
        listed_at=job.listed_at,
        first_seen_at=job.first_seen_at,
        categories=list(job.categories or []),
        sources=sources,
    )
