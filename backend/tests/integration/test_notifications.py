from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.db_models import JobPosting, NotificationOutbox, TelegramConnection
from app.notifications.service import (
    connection_state,
    consume_start,
    create_link_intent,
    disable_connection,
    enqueue_new_jobs,
)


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
        )
        new_job = JobPosting(
            application_key="new",
            company_name="New",
            title="New Grad",
            apply_url="https://new",
            location="USA",
            listed_at=now + timedelta(minutes=2),
            first_seen_at=now + timedelta(minutes=2),
        )
        oracle_midnight_listing = JobPosting(
            application_key="oracle-midnight-listing",
            company_name="Oracle",
            title="New Grad",
            apply_url="https://oracle-midnight-listing",
            location="USA",
            listed_at=datetime(2026, 6, 15, 0, 0, tzinfo=UTC),
            first_seen_at=now + timedelta(minutes=2),
        )
        github_backdated_listing = JobPosting(
            application_key="github-backdated-listing",
            company_name="GitHub Tracker",
            title="New Grad",
            apply_url="https://github-backdated-listing",
            location="USA",
            listed_at=activated_at - timedelta(days=1),
            first_seen_at=now + timedelta(minutes=2),
        )
        no_listed_date = JobPosting(
            application_key="no-listed-date",
            company_name="No listed date",
            title="New Grad",
            apply_url="https://no-listed-date",
            location="USA",
            listed_at=None,
            first_seen_at=now + timedelta(minutes=2),
        )
        equal_first_seen = JobPosting(
            application_key="equal-first-seen",
            company_name="Equal first seen",
            title="New Grad",
            apply_url="https://equal-first-seen",
            location="USA",
            listed_at=now,
            first_seen_at=activated_at,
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
