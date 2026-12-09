from datetime import UTC, datetime

import pytest
from sqlalchemy import Connection, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import JobPosting, JobPostingSource, Source
from app.domain.job_posting_normalization import normalize_apply_url
from app.models.parsed_job_posting import ParsedJobPosting
from app.repositories.job_postings import (
    persist_posting,
    persist_postings,
    persist_postings_with_new_ids,
)
from app.sources.bootstrap import bootstrap_sources
from app.sources.definitions import SourceName


def _posting(
    source_name: SourceName,
    company_name: str,
    posting_id: str = "123",
    listed_at: datetime | None = datetime(2026, 1, 1, tzinfo=UTC),
) -> ParsedJobPosting:
    return ParsedJobPosting(
        source_name=source_name,
        company_name=company_name,
        title="Software Engineer, New Grad",
        apply_url=f"https://jobs.example.com/postings/{posting_id}",
        application_key=f"https://jobs.example.com/postings/{posting_id}",
        location="San Francisco, CA",
        listed_at=listed_at,
        source_position=0,
    )


def test_persistence_deduplicates_sources_and_keeps_higher_priority_display_fields(
    session_factory: sessionmaker[Session],
) -> None:
    first_seen = datetime(2026, 1, 2, tzinfo=UTC)
    with session_factory.begin() as session:
        assert bootstrap_sources(session) == 2
        job = persist_posting(
            session, _posting(SourceName.SPEEDYAPPLY, "SpeedyApply Co"), first_seen
        )
        job_id = job.id

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Simplify Co"),
            datetime(2026, 1, 3, tzinfo=UTC),
        )

    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.company_name == "Simplify Co"
        assert job.first_seen_at == first_seen
        assert session.scalar(select(func.count()).select_from(JobPosting)) == 1
        assert session.scalar(select(func.count()).select_from(JobPostingSource)) == 2
        assert {link.source_position for link in session.scalars(select(JobPostingSource))} == {0}


def test_persistence_refreshes_display_fields_from_the_current_primary_source(
    session_factory: sessionmaker[Session],
) -> None:
    first_seen = datetime(2026, 1, 2, tzinfo=UTC)
    with session_factory.begin() as session:
        assert bootstrap_sources(session) == 2
        job = persist_posting(
            session, _posting(SourceName.SIMPLIFY, "Old company name"), first_seen
        )
        job_id = job.id

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Corrected company name"),
            datetime(2026, 1, 3, tzinfo=UTC),
        )

    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.company_name == "Corrected company name"
        assert job.first_seen_at == first_seen


def test_batch_persistence_deduplicates_keys_and_preserves_source_priority(
    session_factory: sessionmaker[Session],
) -> None:
    first_seen = datetime(2026, 1, 2, tzinfo=UTC)
    with session_factory.begin() as session:
        assert bootstrap_sources(session) == 2
        jobs = persist_postings(
            session,
            [
                _posting(SourceName.SPEEDYAPPLY, "SpeedyApply Co"),
                _posting(SourceName.SIMPLIFY, "Simplify Co"),
                _posting(SourceName.SIMPLIFY, "Ignored duplicate"),
            ],
            first_seen,
        )
        assert len(jobs) == 3

    with session_factory() as session:
        job = session.scalar(select(JobPosting))
        assert job is not None
        assert job.company_name == "Simplify Co"
        assert job.first_seen_at == first_seen
        assert session.scalar(select(func.count()).select_from(JobPosting)) == 1
        assert session.scalar(select(func.count()).select_from(JobPostingSource)) == 2


def test_batch_persistence_uses_a_bounded_number_of_statements(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        assert bootstrap_sources(session) == 2

    with session_factory.begin() as session:
        statements: list[str] = []
        connection: Connection = session.connection()

        def count_statement(
            _connection: Connection,
            _cursor: object,
            statement: str,
            _parameters: object,
            _context: object,
            _executemany: bool,
        ) -> None:
            statements.append(statement)

        event.listen(connection, "before_cursor_execute", count_statement)
        try:
            persist_postings(
                session,
                [
                    _posting(SourceName.SIMPLIFY, f"Company {index}", str(index))
                    for index in range(25)
                ],
                datetime(2026, 1, 2, tzinfo=UTC),
            )
            session.flush()
        finally:
            event.remove(connection, "before_cursor_execute", count_statement)

    assert len(statements) <= 4


@pytest.mark.parametrize("board_first", [False, True])
def test_github_and_board_share_one_job_in_either_ingestion_order(
    session_factory: sessionmaker[Session],
    board_first: bool,
) -> None:
    identifier = "c34b424e-caf2-455a-b104-ae1096ccca29"
    tracker_url = f"https://jobs.lever.co/palantir/{identifier}/apply?lever-source=Simplify"
    board_url = f"https://jobs.lever.co/palantir/{identifier}"
    with session_factory.begin() as session:
        bootstrap_sources(session)
        session.add(
            Source(
                name="lever:palantir",
                url="https://jobs.lever.co/palantir",
                platform="lever",
                board_name="palantir",
                company_name="Palantir",
                priority=100,
            )
        )

    def posting(source_name: str, url: str) -> ParsedJobPosting:
        return ParsedJobPosting(
            source_name=source_name,
            company_name="Palantir",
            title="Software Engineer, New Grad",
            apply_url=url,
            application_key=normalize_apply_url(url),
            location="Denver, CO",
            listed_at=None,
            source_position=0,
        )

    first_source = ("lever:palantir", board_url) if board_first else ("simplify", tracker_url)
    second_source = ("simplify", tracker_url) if board_first else ("lever:palantir", board_url)
    with session_factory.begin() as session:
        _, first_ids = persist_postings_with_new_ids(
            session, [posting(*first_source)], datetime(2026, 1, 2, tzinfo=UTC)
        )
    with session_factory.begin() as session:
        _, second_ids = persist_postings_with_new_ids(
            session, [posting(*second_source)], datetime(2026, 1, 3, tzinfo=UTC)
        )
    assert len(first_ids) == 1
    assert second_ids == []
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(JobPosting)) == 1
        assert session.scalar(select(func.count()).select_from(JobPostingSource)) == 2
        assert {
            source.name: link.apply_url
            for source, link in session.execute(
                select(Source, JobPostingSource).join(
                    JobPostingSource, JobPostingSource.source_id == Source.id
                )
            )
        } == {"simplify": tracker_url, "lever:palantir": board_url}


def test_persistence_does_not_move_listed_at_forward_on_existing_jobs(
    session_factory: sessionmaker[Session],
) -> None:
    earlier = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    oldest = datetime(2025, 12, 31, 12, 0, tzinfo=UTC)
    with session_factory.begin() as session:
        bootstrap_sources(session)
        job = persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Acme", listed_at=earlier),
            earlier,
        )
        job_id = job.id

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Acme", listed_at=later),
            later,
        )
    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.listed_at == earlier

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Acme", listed_at=None),
            later,
        )
    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.listed_at == earlier

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Acme", listed_at=oldest),
            later,
        )
    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.listed_at == oldest


def test_persistence_backfills_missing_listed_at_on_existing_jobs(
    session_factory: sessionmaker[Session],
) -> None:
    listed = datetime(2026, 1, 2, tzinfo=UTC)
    with session_factory.begin() as session:
        bootstrap_sources(session)
        job = persist_posting(
            session,
            _posting(SourceName.SIMPLIFY, "Acme", listed_at=None),
            listed,
        )
        job_id = job.id

    with session_factory.begin() as session:
        persist_posting(
            session,
            _posting(SourceName.SPEEDYAPPLY, "Acme", listed_at=listed),
            listed,
        )

    with session_factory() as session:
        job = session.get(JobPosting, job_id)
        assert job is not None
        assert job.listed_at == listed
