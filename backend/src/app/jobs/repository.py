from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db_models import JobPosting, JobPostingSource, Source
from app.jobs.categories import classify_job_categories
from app.jobs.parsed import ParsedJobPosting
from app.jobs.schemas import SourceResponse
from app.sources.schemas import SourceFreshnessResponse


def persist_posting(session: Session, posting: ParsedJobPosting, seen_at: datetime) -> JobPosting:
    return persist_postings(session, [posting], seen_at)[0]


def persist_postings(
    session: Session, postings: Iterable[ParsedJobPosting], seen_at: datetime
) -> list[JobPosting]:
    """Persist a source revision with a bounded number of database round trips."""
    posting_list = list(postings)
    if not posting_list:
        return []

    unique_postings: dict[tuple[str, str], ParsedJobPosting] = {}
    for posting in posting_list:
        unique_postings.setdefault((posting.application_key, str(posting.source_name)), posting)

    source_names = {str(posting.source_name) for posting in unique_postings.values()}
    sources = {
        source.name: source
        for source in session.scalars(select(Source).where(Source.name.in_(source_names)))
    }
    missing_sources = source_names - sources.keys()
    if missing_sources:
        raise ValueError(f"unknown sources: {', '.join(sorted(missing_sources))}")
    priorities = {name: source.priority for name, source in sources.items()}

    application_keys = {posting.application_key for posting in unique_postings.values()}
    jobs_by_key = {
        job.application_key: job
        for job in session.scalars(
            select(JobPosting).where(JobPosting.application_key.in_(application_keys))
        )
    }
    source_names_by_key = {key: set[str]() for key in application_keys}
    if jobs_by_key:
        existing_sources = session.execute(
            select(JobPosting.application_key, Source.name, Source.priority)
            .join(JobPostingSource, JobPostingSource.job_posting_id == JobPosting.id)
            .join(Source, JobPostingSource.source_id == Source.id)
            .where(JobPosting.application_key.in_(jobs_by_key))
        )
        for application_key, source_name, priority in existing_sources:
            source_names_by_key[application_key].add(source_name)
            priorities[source_name] = priority

    new_postings_by_key: dict[str, ParsedJobPosting] = {}
    for posting in unique_postings.values():
        job = jobs_by_key.get(posting.application_key)
        known_sources = source_names_by_key[posting.application_key]
        if job is None:
            current_posting = new_postings_by_key.get(posting.application_key)
            if (
                current_posting is None
                or priorities[posting.source_name] < priorities[current_posting.source_name]
            ):
                new_postings_by_key[posting.application_key] = posting
        elif priorities[posting.source_name] <= _display_priority(known_sources, priorities):
            job.company_name, job.title = posting.company_name, posting.title
            job.apply_url, job.location = str(posting.apply_url), posting.location
            job.listed_at = _merged_listed_at(job.listed_at, posting.listed_at)
            job.categories = classify_job_categories(posting.title)
        elif job.listed_at is None and posting.listed_at is not None:
            job.listed_at = posting.listed_at
        known_sources.add(str(posting.source_name))

    if new_postings_by_key:
        inserted_jobs = session.scalars(
            insert(JobPosting).returning(JobPosting),
            [
                {
                    "application_key": posting.application_key,
                    "company_name": posting.company_name,
                    "title": posting.title,
                    "apply_url": str(posting.apply_url),
                    "location": posting.location,
                    "listed_at": posting.listed_at,
                    "first_seen_at": seen_at.astimezone(UTC),
                    "categories": classify_job_categories(posting.title),
                }
                for posting in new_postings_by_key.values()
            ],
        ).all()
        jobs_by_key.update({job.application_key: job for job in inserted_jobs})

    link_rows = [
        {
            "job_posting_id": jobs_by_key[posting.application_key].id,
            "source_id": sources[str(posting.source_name)].id,
            "last_seen_at": seen_at,
            "source_position": posting.source_position,
            "active": True,
            "apply_url": str(posting.apply_url),
        }
        for posting in unique_postings.values()
    ]
    link_insert = insert(JobPostingSource).values(link_rows)
    session.execute(
        link_insert.on_conflict_do_update(
            index_elements=[JobPostingSource.job_posting_id, JobPostingSource.source_id],
            set_={
                "last_seen_at": link_insert.excluded.last_seen_at,
                "source_position": link_insert.excluded.source_position,
                "active": True,
                "apply_url": link_insert.excluded.apply_url,
            },
        )
    )

    return [jobs_by_key[posting.application_key] for posting in posting_list]


def persist_postings_with_new_ids(
    session: Session, postings: Iterable[ParsedJobPosting], seen_at: datetime
) -> tuple[list[JobPosting], list[UUID]]:
    """Persist postings and expose the IDs created in this ingestion cycle."""
    posting_list = list(postings)
    application_keys = {posting.application_key for posting in posting_list}
    known_keys = set(
        session.scalars(
            select(JobPosting.application_key).where(
                JobPosting.application_key.in_(application_keys)
            )
        )
    )
    jobs = persist_postings(session, posting_list, seen_at)
    return jobs, list({job.id for job in jobs if job.application_key not in known_keys})


def query_jobs(
    session: Session,
    *,
    q: str | None = None,
    location: str | None = None,
    remote: bool | None = None,
    company: str | None = None,
    posted_within_hours: int | None = None,
    listed_within_hours: int | None = None,
    sources: list[str] | None = None,
    categories: list[str] | None = None,
    sort_by: Literal["company_name", "listed_at"] = "listed_at",
    sort_direction: Literal["asc", "desc"] = "desc",
    offset: int = 0,
    limit: int = 50,
) -> tuple[Sequence[JobPosting], int]:
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    source_link = (
        select(JobPostingSource.job_posting_id)
        .join(Source, JobPostingSource.source_id == Source.id)
        .where(
            JobPostingSource.job_posting_id == JobPosting.id,
            JobPostingSource.active,
            Source.enabled,
        )
    )
    if sources:
        source_link = source_link.where(Source.name.in_(sources))
    source_priority = Source.priority
    source_position = (
        select(JobPostingSource.source_position)
        .join(Source, JobPostingSource.source_id == Source.id)
        .where(
            JobPostingSource.job_posting_id == JobPosting.id,
            JobPostingSource.active,
            Source.enabled,
        )
        .order_by(source_priority, JobPostingSource.source_position.asc().nulls_last())
        .limit(1)
        .scalar_subquery()
    )
    source_order = (
        select(source_priority)
        .join(JobPostingSource, JobPostingSource.source_id == Source.id)
        .where(
            JobPostingSource.job_posting_id == JobPosting.id,
            JobPostingSource.active,
            Source.enabled,
        )
        .order_by(source_priority, JobPostingSource.source_position.asc().nulls_last())
        .limit(1)
        .scalar_subquery()
    )
    if sources:
        source_position = source_position.where(Source.name.in_(sources))
        source_order = source_order.where(Source.name.in_(sources))
    statement = select(JobPosting).where(exists(source_link))
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(JobPosting.company_name.ilike(pattern), JobPosting.title.ilike(pattern))
        )
    if location:
        statement = statement.where(JobPosting.location.ilike(f"%{location.strip()}%"))
    if remote is not None:
        has_remote = JobPosting.location.ilike("%remote%")
        statement = statement.where(has_remote if remote else ~has_remote)
    if company:
        statement = statement.where(JobPosting.company_name.ilike(f"%{company.strip()}%"))
    if posted_within_hours:
        statement = statement.where(
            JobPosting.first_seen_at >= datetime.now(UTC) - timedelta(hours=posted_within_hours)
        )
    if listed_within_hours:
        statement = statement.where(
            JobPosting.listed_at >= datetime.now(UTC) - timedelta(hours=listed_within_hours)
        )
    if categories:
        statement = statement.where(JobPosting.categories.overlap(categories))
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    if sort_by == "listed_at":
        date_order = (
            JobPosting.listed_at.asc().nulls_last()
            if sort_direction == "asc"
            else JobPosting.listed_at.desc().nulls_last()
        )
        position_order = (
            source_position.desc().nulls_last()
            if sort_direction == "asc"
            else source_position.asc().nulls_last()
        )
        ordering = [
            date_order,
            JobPosting.first_seen_at.desc(),
            source_order,
            position_order,
            JobPosting.id.desc(),
        ]
    else:
        company_order = (
            JobPosting.company_name.asc().nulls_last()
            if sort_direction == "asc"
            else JobPosting.company_name.desc().nulls_last()
        )
        ordering = [company_order, JobPosting.id.desc()]
    jobs = session.scalars(statement.order_by(*ordering).offset(offset).limit(limit)).all()
    return jobs, total or 0


def fetch_sources_by_job(session: Session, job_ids: list[UUID]) -> dict[UUID, list[SourceResponse]]:
    sources_by_job: dict[UUID, list[SourceResponse]] = defaultdict(list)
    if not job_ids:
        return sources_by_job
    rows = session.execute(
        select(JobPostingSource.job_posting_id, Source.name, Source.url, JobPostingSource.apply_url)
        .join(JobPostingSource, JobPostingSource.source_id == Source.id)
        .where(JobPostingSource.job_posting_id.in_(job_ids))
        .where(JobPostingSource.active, Source.enabled)
        .order_by(JobPostingSource.job_posting_id, Source.name)
    ).all()
    for job_id, name, url, apply_url in rows:
        sources_by_job[job_id].append(SourceResponse(name=name, url=url, apply_url=apply_url))
    return sources_by_job


def fetch_source_freshness(session: Session) -> list[SourceFreshnessResponse]:
    return [
        SourceFreshnessResponse(
            name=source.name,
            url=source.url,
            last_successful_sync_at=source.last_successful_sync_at,
        )
        for source in session.scalars(select(Source).where(Source.enabled).order_by(Source.name))
    ]


def backfill_job_categories(session: Session) -> int:
    """Recompute and update ``categories`` for every stored job posting."""
    updated = 0
    for job in session.scalars(select(JobPosting)):
        classified = classify_job_categories(job.title)
        if list(job.categories or []) != classified:
            job.categories = classified
            updated += 1
    return updated


def _display_priority(source_names: set[str], priorities: dict[str, int]) -> int:
    return min((priorities.get(name, 999) for name in source_names), default=999)


def _merged_listed_at(existing: datetime | None, incoming: datetime | None) -> datetime | None:
    if existing is None:
        return incoming
    if incoming is None:
        return existing
    return min(existing, incoming)
