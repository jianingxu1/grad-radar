from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import get_current_user
from app.core.db_models import (
    JobPosting,
    JobPostingSource,
    NotificationOutbox,
    Source,
    TelegramConnection,
)
from app.jobs.categories import JobCategory
from app.main import create_app
from app.notifications.service import (
    connection_state,
    consume_start,
    create_link_intent,
    disable_connection,
    enqueue_new_jobs,
    get_notification_preferences,
    get_subscribed_categories,
    set_notification_preferences,
    set_subscribed_categories,
)
from app.sources.registry import SourceName, bootstrap_sources


def _create_auth_user(session: Session) -> UUID:
    user_id = uuid4()
    session.execute(text("insert into auth.users (id) values (:id)"), {"id": user_id})
    return user_id


def test_disabled_connection_can_reconnect_with_the_same_private_chat(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        token, _ = create_link_intent(session, user_id, now)
        assert consume_start(session, token, 101, 202, now) == "connected"
        assert disable_connection(session, user_id, now + timedelta(minutes=1))
        reconnect_token, _ = create_link_intent(session, user_id, now + timedelta(minutes=2))
        assert (
            consume_start(session, reconnect_token, 101, 202, now + timedelta(minutes=2))
            == "connected"
        )

    with session_factory() as session:
        connections = session.scalars(select(TelegramConnection)).all()
        assert len(connections) == 1
        assert connections[0].status == "active"
        assert connection_state(session, user_id, now)[0] == "connected"


def test_start_link_accepts_telegram_ids_larger_than_a_postgres_integer(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    telegram_user_id = 7_773_528_773
    telegram_chat_id = 7_773_528_773
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        token, _ = create_link_intent(session, user_id, now)

        assert consume_start(session, token, telegram_user_id, telegram_chat_id, now) == "connected"

    with session_factory() as session:
        connection = session.scalar(select(TelegramConnection))
        assert connection is not None
        assert connection.telegram_user_id == telegram_user_id
        assert connection.telegram_chat_id == telegram_chat_id


def test_start_link_reports_telegram_user_conflict_before_insert(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        first_user_id = _create_auth_user(session)
        second_user_id = _create_auth_user(session)
        session.add(
            TelegramConnection(
                user_id=first_user_id,
                telegram_user_id=101,
                telegram_chat_id=202,
                status="active",
                created_at=now,
                activated_at=now,
                disabled_at=None,
                updated_at=now,
            )
        )
        token, _ = create_link_intent(session, second_user_id, now)
        assert consume_start(session, token, 101, 303, now) == "telegram_user_conflict"


def test_enqueue_gates_on_first_seen_at_regardless_of_listed_at(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)
    activated_at = now + timedelta(minutes=1)
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        old_job = JobPosting(
            application_key="old",
            company_name="Old",
            title="New Grad",
            apply_url="https://old",
            location="USA",
            listed_at=now,
            first_seen_at=now,
            categories=["software_engineering"],
        )
        new_job = JobPosting(
            application_key="new",
            company_name="New",
            title="New Grad",
            apply_url="https://new",
            location="USA",
            listed_at=now + timedelta(minutes=2),
            first_seen_at=now + timedelta(minutes=2),
            categories=["software_engineering"],
        )
        oracle_midnight_listing = JobPosting(
            application_key="oracle-midnight-listing",
            company_name="Oracle",
            title="New Grad",
            apply_url="https://oracle-midnight-listing",
            location="USA",
            listed_at=datetime(2026, 6, 15, 0, 0, tzinfo=UTC),
            first_seen_at=now + timedelta(minutes=2),
            categories=["software_engineering"],
        )
        github_backdated_listing = JobPosting(
            application_key="github-backdated-listing",
            company_name="GitHub Tracker",
            title="New Grad",
            apply_url="https://github-backdated-listing",
            location="USA",
            listed_at=activated_at - timedelta(days=1),
            first_seen_at=now + timedelta(minutes=2),
            categories=["software_engineering"],
        )
        no_listed_date = JobPosting(
            application_key="no-listed-date",
            company_name="No listed date",
            title="New Grad",
            apply_url="https://no-listed-date",
            location="USA",
            listed_at=None,
            first_seen_at=now + timedelta(minutes=2),
            categories=["software_engineering"],
        )
        equal_first_seen = JobPosting(
            application_key="equal-first-seen",
            company_name="Equal first seen",
            title="New Grad",
            apply_url="https://equal-first-seen",
            location="USA",
            listed_at=now,
            first_seen_at=activated_at,
            categories=["software_engineering"],
        )
        session.add_all(
            [
                old_job,
                new_job,
                oracle_midnight_listing,
                github_backdated_listing,
                no_listed_date,
                equal_first_seen,
            ]
        )
        session.flush()
        session.add(
            TelegramConnection(
                user_id=user_id,
                telegram_user_id=101,
                telegram_chat_id=202,
                status="active",
                created_at=activated_at,
                activated_at=activated_at,
                disabled_at=None,
                updated_at=activated_at,
            )
        )
        session.flush()
        assert (
            enqueue_new_jobs(
                session,
                [
                    old_job.id,
                    new_job.id,
                    oracle_midnight_listing.id,
                    github_backdated_listing.id,
                    no_listed_date.id,
                    equal_first_seen.id,
                ],
                now + timedelta(minutes=2),
            )
            == 5
        )

    with session_factory() as session:
        outbox = session.scalars(select(NotificationOutbox)).all()
        assert {row.job_posting_id for row in outbox} == {
            new_job.id,
            oracle_midnight_listing.id,
            github_backdated_listing.id,
            no_listed_date.id,
            equal_first_seen.id,
        }


def test_connection_state_returns_pending_for_disabled_connection_with_active_link_intent(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        token, _ = create_link_intent(session, user_id, now)
        assert consume_start(session, token, 101, 202, now) == "connected"
        disabled_at = now + timedelta(minutes=1)
        assert disable_connection(session, user_id, disabled_at)
        assert connection_state(session, user_id, disabled_at) == ("disabled", None)

        reconnect_at = now + timedelta(minutes=2)
        _, expires_at = create_link_intent(session, user_id, reconnect_at)
        assert connection_state(session, user_id, reconnect_at) == ("pending", expires_at)
        assert connection_state(session, user_id, expires_at) == ("disabled", None)


def test_connection_state_returns_pending_for_blocked_connection_with_active_link_intent(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        session.add(
            TelegramConnection(
                user_id=user_id,
                telegram_user_id=101,
                telegram_chat_id=202,
                status="blocked",
                created_at=now,
                activated_at=now,
                disabled_at=now + timedelta(minutes=1),
                updated_at=now + timedelta(minutes=1),
            )
        )
        session.flush()
        assert connection_state(session, user_id, now + timedelta(minutes=1)) == ("disabled", None)

        reconnect_at = now + timedelta(minutes=2)
        _, expires_at = create_link_intent(session, user_id, reconnect_at)
        assert connection_state(session, user_id, reconnect_at) == ("pending", expires_at)
        assert connection_state(session, user_id, expires_at) == ("disabled", None)


def test_connection_state_stays_connected_for_active_connection_even_with_link_intent(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)
        token, _ = create_link_intent(session, user_id, now)
        assert consume_start(session, token, 101, 202, now) == "connected"
        later = now + timedelta(minutes=1)
        create_link_intent(session, user_id, later)
        assert connection_state(session, user_id, later) == ("connected", None)


def test_enqueue_filters_by_user_subscribed_categories_and_defaults_to_swe(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)
    seen_at = now + timedelta(minutes=2)
    with session_factory.begin() as session:
        default_swe_user = _create_auth_user(session)
        de_ml_user = _create_auth_user(session)

        # Configure DE + ML preferences BEFORE connecting Telegram
        assert set_subscribed_categories(
            session,
            de_ml_user,
            [JobCategory.ML_AI, JobCategory.DATA_ENGINEERING],
            now,
        ) == [JobCategory.DATA_ENGINEERING, JobCategory.ML_AI]

        swe_conn = TelegramConnection(
            user_id=default_swe_user,
            telegram_user_id=101,
            telegram_chat_id=201,
            status="active",
            created_at=now,
            activated_at=now,
            disabled_at=None,
            updated_at=now,
        )
        de_ml_conn = TelegramConnection(
            user_id=de_ml_user,
            telegram_user_id=102,
            telegram_chat_id=202,
            status="active",
            created_at=now,
            activated_at=now,
            disabled_at=None,
            updated_at=now,
        )
        swe_job = JobPosting(
            application_key="https://jobs.example.com/swe",
            company_name="Stripe",
            title="Software Engineer New Grad",
            apply_url="https://jobs.example.com/swe",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["software_engineering"],
        )
        de_job = JobPosting(
            application_key="https://jobs.example.com/de",
            company_name="Snowflake",
            title="Junior Data Engineer",
            apply_url="https://jobs.example.com/de",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["data_engineering"],
        )
        hybrid_job = JobPosting(
            application_key="https://jobs.example.com/hybrid",
            company_name="Databricks",
            title="IT Data Engineer 1 - AI/LLM",
            apply_url="https://jobs.example.com/hybrid",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["data_engineering", "ml_ai"],
        )
        other_job = JobPosting(
            application_key="https://jobs.example.com/other",
            company_name="Starbucks",
            title="barista - Store# 27891",
            apply_url="https://jobs.example.com/other",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["other"],
        )
        session.add_all([swe_conn, de_ml_conn, swe_job, de_job, hybrid_job, other_job])
        session.flush()

        enqueued = enqueue_new_jobs(
            session,
            [swe_job.id, de_job.id, hybrid_job.id, other_job.id],
            seen_at,
        )
        # default_swe_user gets swe_job (1); de_ml_user gets de_job + hybrid_job once (2)
        assert enqueued == 3

    with session_factory() as session:
        outbox = session.scalars(select(NotificationOutbox)).all()
        by_conn: dict[UUID, set[UUID]] = {}
        for row in outbox:
            by_conn.setdefault(row.telegram_connection_id, set()).add(row.job_posting_id)
        assert by_conn[swe_conn.id] == {swe_job.id}
        assert by_conn[de_ml_conn.id] == {de_job.id, hybrid_job.id}


def test_notification_settings_api_reads_and_updates_categories_before_connecting(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)

    app = create_app(session_factory)
    app.dependency_overrides[get_current_user] = lambda: str(user_id)
    client = TestClient(app)

    initial = client.get("/v1/me/notification-settings")
    assert initial.status_code == 200
    assert initial.json() == {
        "status": "not_connected",
        "expires_at": None,
        "subscribed_categories": ["software_engineering"],
        "subscribed_sources": None,
    }

    empty_reject = client.patch("/v1/me/notification-settings", json={"subscribed_categories": []})
    assert empty_reject.status_code == 422

    invalid_reject = client.patch(
        "/v1/me/notification-settings", json={"subscribed_categories": ["unknown"]}
    )
    assert invalid_reject.status_code == 422

    updated = client.patch(
        "/v1/me/notification-settings",
        json={"subscribed_categories": ["ml_ai", "data_engineering", "ml_ai"]},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "status": "not_connected",
        "expires_at": None,
        "subscribed_categories": ["data_engineering", "ml_ai"],
        "subscribed_sources": None,
    }

    with session_factory() as session:
        assert get_subscribed_categories(session, user_id) == [
            JobCategory.DATA_ENGINEERING,
            JobCategory.ML_AI,
        ]


def test_notification_settings_api_validates_and_persists_subscribed_sources(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _create_auth_user(session)

    app = create_app(session_factory)
    app.dependency_overrides[get_current_user] = lambda: str(user_id)
    client = TestClient(app)

    empty_sources = client.patch(
        "/v1/me/notification-settings",
        json={"subscribed_categories": ["software_engineering"], "subscribed_sources": []},
    )
    assert empty_sources.status_code == 422

    board_source = client.patch(
        "/v1/me/notification-settings",
        json={
            "subscribed_categories": ["software_engineering"],
            "subscribed_sources": ["greenhouse:figma"],
        },
    )
    assert board_source.status_code == 422

    specific = client.patch(
        "/v1/me/notification-settings",
        json={
            "subscribed_categories": ["software_engineering", "data_engineering"],
            "subscribed_sources": ["speedyapply_ai", "simplify"],
        },
    )
    assert specific.status_code == 200
    assert specific.json() == {
        "status": "not_connected",
        "expires_at": None,
        "subscribed_categories": ["software_engineering", "data_engineering"],
        "subscribed_sources": ["simplify", "speedyapply_ai"],
    }

    reset_all = client.patch(
        "/v1/me/notification-settings",
        json={
            "subscribed_categories": ["software_engineering"],
            "subscribed_sources": None,
        },
    )
    assert reset_all.status_code == 200
    assert reset_all.json()["subscribed_sources"] is None

    with session_factory() as session:
        assert get_notification_preferences(session, user_id) == (
            [JobCategory.SOFTWARE_ENGINEERING],
            None,
        )


def test_enqueue_filters_by_subscribed_sources_and_handles_cross_source_discovery(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)
    seen_at = now + timedelta(minutes=2)
    with session_factory.begin() as session:
        bootstrap_sources(session)
        simplify_src = session.scalar(select(Source).where(Source.name == SourceName.SIMPLIFY))
        speedy_src = session.scalar(select(Source).where(Source.name == SourceName.SPEEDYAPPLY))
        assert simplify_src is not None and speedy_src is not None
        board_src = Source(
            name="greenhouse:figma",
            platform="greenhouse",
            board_name="figma",
            url="https://job-boards.greenhouse.io/figma",
            priority=20,
        )
        session.add(board_src)
        session.flush()

        all_sources_user = _create_auth_user(session)
        simplify_only_user = _create_auth_user(session)
        set_notification_preferences(
            session,
            simplify_only_user,
            [JobCategory.SOFTWARE_ENGINEERING],
            [SourceName.SIMPLIFY],
            now,
        )

        all_conn = TelegramConnection(
            user_id=all_sources_user,
            telegram_user_id=201,
            telegram_chat_id=301,
            status="active",
            created_at=now,
            activated_at=now,
            disabled_at=None,
            updated_at=now,
        )
        simplify_conn = TelegramConnection(
            user_id=simplify_only_user,
            telegram_user_id=202,
            telegram_chat_id=302,
            status="active",
            created_at=now,
            activated_at=now,
            disabled_at=None,
            updated_at=now,
        )
        speedy_job = JobPosting(
            application_key="https://jobs.example.com/shared",
            company_name="Stripe",
            title="Software Engineer New Grad",
            apply_url="https://jobs.example.com/shared",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["software_engineering"],
        )
        board_job = JobPosting(
            application_key="https://jobs.example.com/board",
            company_name="Figma",
            title="Software Engineer New Grad",
            apply_url="https://jobs.example.com/board",
            location="USA",
            listed_at=seen_at,
            first_seen_at=seen_at,
            categories=["software_engineering"],
        )
        session.add_all([all_conn, simplify_conn, speedy_job, board_job])
        session.flush()
        session.add_all(
            [
                JobPostingSource(
                    job_posting_id=speedy_job.id,
                    source_id=speedy_src.id,
                    last_seen_at=seen_at,
                    source_position=0,
                    active=True,
                    apply_url=speedy_job.apply_url,
                ),
                JobPostingSource(
                    job_posting_id=board_job.id,
                    source_id=board_src.id,
                    last_seen_at=seen_at,
                    source_position=0,
                    active=True,
                    apply_url=board_job.apply_url,
                ),
            ]
        )
        session.flush()

        # First discovery on speedyapply + greenhouse board:
        # all_sources_user gets both; simplify_only_user gets neither.
        assert enqueue_new_jobs(session, [speedy_job.id], seen_at, source_name="speedyapply") == 1
        assert (
            enqueue_new_jobs(session, [board_job.id], seen_at, source_name="greenhouse:figma") == 1
        )

        # Later, simplify also lists speedy_job:
        # simplify_only_user gets notified now; all_sources_user does NOT get a duplicate.
        assert enqueue_new_jobs(session, [speedy_job.id], seen_at, source_name="simplify") == 1

    with session_factory() as session:
        outbox = session.scalars(select(NotificationOutbox)).all()
        by_conn: dict[UUID, list[UUID]] = {}
        for row in outbox:
            by_conn.setdefault(row.telegram_connection_id, []).append(row.job_posting_id)
        assert set(by_conn[all_conn.id]) == {speedy_job.id, board_job.id}
        assert len(by_conn[all_conn.id]) == 2
        assert by_conn[simplify_conn.id] == [speedy_job.id]
