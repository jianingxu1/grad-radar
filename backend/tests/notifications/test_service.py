from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.core.db_models import JobPosting, NotificationOutbox, TelegramConnection
from app.notifications.service import (
    DEFAULT_CHAT_PACING_SECONDS,
    DEFAULT_GLOBAL_PACING_SECONDS,
    DEFAULT_RATE_LIMIT_DELAY_SECONDS,
    MIN_RATE_LIMIT_DELAY_SECONDS,
    MIN_TRANSIENT_ATTEMPTS,
    TELEGRAM_MESSAGE_LIMIT,
    _message_batches,
    _message_header,
    _record_failure,
    deliver_pending,
)
from app.notifications.telegram import TelegramDelivery


def test_message_batches_truncate_an_oversized_single_job() -> None:
    job = SimpleNamespace(
        id=uuid4(),
        company_name="Company",
        title="A" * TELEGRAM_MESSAGE_LIMIT,
        location="Remote, USA",
        apply_url="https://jobs.example.com/apply",
    )

    batches = _message_batches([cast(JobPosting, job)])

    assert len(batches) == 1
    assert all(len(message) <= TELEGRAM_MESSAGE_LIMIT for message, _ in batches)
    assert batches[0][1] == [job]
    assert "…" in batches[0][0]


def test_message_batches_render_safe_telegram_html() -> None:
    job = SimpleNamespace(
        id=uuid4(),
        company_name='<a href="https://company.example"><strong>Pay & Co</strong></a>',
        title="Engineer <Platform>",
        location="San Jose, CA & Remote",
        apply_url="https://jobs.example.com/apply?source=grad&role=engineer",
    )

    message, jobs = _message_batches([cast(JobPosting, job)])[0]

    assert jobs == [job]
    assert message == (
        "🔔 1 new job found\n\n"
        "<b>Pay &amp; Co</b>\n"
        "💼 Engineer &lt;Platform&gt;\n"
        "📍 San Jose, CA &amp; Remote\n"
        '🔗 <a href="https://jobs.example.com/apply?source=grad&amp;role=engineer">Apply</a>'
    )


def test_message_batches_include_count_and_separator() -> None:
    jobs = [
        SimpleNamespace(
            id=uuid4(),
            company_name="RTX",
            title="System Integration Software Engineer I",
            location="Cedar Rapids, IA",
            apply_url="https://jobs.example.com/rtx",
        ),
        SimpleNamespace(
            id=uuid4(),
            company_name="Headlands Tech Holdings",
            title="C++ Software Developer, New Grad",
            location="Chicago, IL",
            apply_url="https://jobs.example.com/headlands",
        ),
    ]

    message, message_jobs = _message_batches(cast(list[JobPosting], jobs))[0]

    assert message_jobs == jobs
    assert message.startswith("🔔 2 new jobs found\n\n<b>RTX</b>")
    assert "\n\n──────────────\n\n<b>Headlands Tech Holdings</b>" in message


def test_delivery_skips_before_reading_queue_when_worker_lock_is_held() -> None:
    session = MagicMock()
    session.scalar.return_value = False
    telegram = MagicMock()

    assert deliver_pending(session, telegram, datetime.now(UTC)) == 0

    session.execute.assert_not_called()
    telegram.send_message.assert_not_called()


def _make_job(
    *,
    company: str = "Acme",
    title: str = "Software Engineer, New Grad",
    location: str = "Remote, USA",
    apply_url: str = "https://jobs.example.com/apply",
) -> JobPosting:
    return cast(
        JobPosting,
        SimpleNamespace(
            id=uuid4(),
            company_name=company,
            title=title,
            location=location,
            apply_url=apply_url,
        ),
    )


def _make_connection(chat_id: int = 1001) -> TelegramConnection:
    now = datetime.now(UTC)
    return cast(
        TelegramConnection,
        SimpleNamespace(
            id=uuid4(),
            telegram_chat_id=chat_id,
            status="active",
            disabled_at=None,
            updated_at=now,
        ),
    )


def _make_outbox(
    connection: TelegramConnection,
    job: JobPosting,
    *,
    cycle_at: datetime,
    attempts: int = 0,
) -> NotificationOutbox:
    return cast(
        NotificationOutbox,
        SimpleNamespace(
            id=uuid4(),
            job_posting_id=job.id,
            telegram_connection_id=connection.id,
            ingestion_cycle_at=cycle_at,
            status="pending",
            attempts=attempts,
            next_attempt_at=cycle_at,
            locked_at=None,
            delivered_at=None,
            last_error=None,
        ),
    )


def _mock_session_with_rows(
    rows: list[tuple[NotificationOutbox, TelegramConnection, JobPosting]],
) -> MagicMock:
    session = MagicMock()
    session.scalar.return_value = True
    session.execute.return_value.tuples.return_value.all.return_value = rows
    return session


# --- Bug A reproductions ---


def test_rate_limit_429_does_not_increment_attempts_or_fail_after_eight_retries() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    connection = _make_connection()
    job = _make_job()
    row = _make_outbox(connection, job, cycle_at=now)
    outcome = TelegramDelivery(
        False,
        error="Too Many Requests: retry after 30",
        retry_after=30,
        status_code=429,
    )

    for step in range(12):
        _record_failure([row], connection, outcome, now + timedelta(seconds=step * 30))

    assert row.status == "pending"
    assert row.attempts == 0
    assert row.next_attempt_at == now + timedelta(seconds=11 * 30 + 30)
    assert connection.status == "active"


def test_transient_errors_retry_for_at_least_72_hours_before_failing() -> None:
    start = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    connection = _make_connection()
    job = _make_job()
    row = _make_outbox(connection, job, cycle_at=start)
    outcome = TelegramDelivery(False, error="Telegram returned HTTP 502", status_code=502)

    current = start
    for _ in range(8):
        _record_failure([row], connection, outcome, current)
        current = row.next_attempt_at

    assert row.status == "pending"
    assert row.attempts == 8

    # Keep retrying until it eventually fails; total retry horizon must be >= 72h.
    while row.status == "pending" and row.attempts < 200:
        _record_failure([row], connection, outcome, current)
        current = row.next_attempt_at

    assert row.status == "failed"
    assert current - start >= timedelta(hours=72)


# --- Bug B reproductions ---


def test_deliver_pending_batches_across_board_timestamps_for_same_user() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    connection = _make_connection()
    job1 = _make_job(company="Stripe", title="New Grad SWE 1")
    job2 = _make_job(company="Databricks", title="New Grad SWE 2")
    outbox1 = _make_outbox(connection, job1, cycle_at=now - timedelta(seconds=40))
    outbox2 = _make_outbox(connection, job2, cycle_at=now - timedelta(seconds=10))
    session = _mock_session_with_rows([(outbox1, connection, job1), (outbox2, connection, job2)])
    telegram = MagicMock()
    telegram.send_message.return_value = TelegramDelivery(True, message_id=101)

    delivered = deliver_pending(session, telegram, now)

    assert delivered == 2
    assert telegram.send_message.call_count == 1
    sent_text = telegram.send_message.call_args.args[0]
    assert "Stripe" in sent_text and "Databricks" in sent_text
    assert outbox1.status == "delivered"
    assert outbox2.status == "delivered"


def test_deliver_pending_skips_remaining_messages_for_failed_user_across_cycles() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    connection = _make_connection()
    # Two large jobs that exceed 4096 chars together so they split into 2 messages,
    # with different ingestion_cycle_at timestamps.
    job1 = _make_job(
        company="A" * 400,
        title="B" * 400,
        location="C" * 400,
        apply_url="https://example.com/" + "x" * 1500,
    )
    job2 = _make_job(
        company="D" * 400,
        title="E" * 400,
        location="F" * 400,
        apply_url="https://example.com/" + "y" * 1500,
    )
    outbox1 = _make_outbox(connection, job1, cycle_at=now - timedelta(seconds=30))
    outbox2 = _make_outbox(connection, job2, cycle_at=now - timedelta(seconds=10))
    session = _mock_session_with_rows([(outbox1, connection, job1), (outbox2, connection, job2)])
    telegram = MagicMock()
    telegram.send_message.return_value = TelegramDelivery(
        False, error="Telegram returned HTTP 500", status_code=500
    )

    delivered = deliver_pending(session, telegram, now)

    assert delivered == 0
    assert telegram.send_message.call_count == 1
    assert outbox1.attempts == 1
    assert outbox2.attempts == 0


def test_deliver_pending_stops_pass_early_on_401_unauthorized() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    conn1 = _make_connection(chat_id=1001)
    conn2 = _make_connection(chat_id=1002)
    job1 = _make_job(company="Stripe")
    job2 = _make_job(company="Figma")
    outbox1 = _make_outbox(conn1, job1, cycle_at=now)
    outbox2 = _make_outbox(conn2, job2, cycle_at=now)
    session = _mock_session_with_rows([(outbox1, conn1, job1), (outbox2, conn2, job2)])
    telegram = MagicMock()
    telegram.send_message.return_value = TelegramDelivery(
        False, error="Unauthorized", status_code=401
    )

    delivered = deliver_pending(session, telegram, now)

    assert delivered == 0
    assert telegram.send_message.call_count == 1
    assert outbox2.attempts == 0


def test_deliver_pending_paces_between_multiple_sends() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    conn1 = _make_connection(chat_id=1001)
    conn2 = _make_connection(chat_id=1002)
    job1 = _make_job(company="Stripe")
    job2 = _make_job(company="Figma")
    outbox1 = _make_outbox(conn1, job1, cycle_at=now)
    outbox2 = _make_outbox(conn2, job2, cycle_at=now)
    session = _mock_session_with_rows([(outbox1, conn1, job1), (outbox2, conn2, job2)])
    telegram = MagicMock()
    telegram.send_message.return_value = TelegramDelivery(True, message_id=1)
    sleeps: list[float] = []

    delivered = deliver_pending(session, telegram, now, sleep=sleeps.append)

    assert delivered == 2
    assert len(sleeps) == 1
    assert sleeps[0] > 0


# --- Bug C reproductions ---


def test_deliver_pending_locks_only_outbox_table_and_applies_max_rows() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    session = _mock_session_with_rows([])
    telegram = MagicMock()

    deliver_pending(session, telegram, now, max_rows=25)

    stmt = session.execute.call_args.args[0]
    compiled = str(stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE OF notification_outbox SKIP LOCKED" in compiled
    assert "LIMIT" in compiled


# --- Bug D reproductions ---


def test_message_batches_single_job_with_long_url_fits_limit_without_corrupting_href() -> None:
    job = _make_job(
        company="Company",
        title="Software Engineer",
        location="Remote, USA",
        apply_url="https://jobs.example.com/apply/" + "a" * 4050,
    )

    batches = _message_batches([job])

    assert len(batches) == 1
    message, message_jobs = batches[0]
    assert message_jobs == [job]
    assert len(message) <= TELEGRAM_MESSAGE_LIMIT
    assert 'href="' not in message or "…" not in message


def test_deliver_pending_isolates_400_poison_pill_and_retries_single_job_with_fallback() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    connection = _make_connection()
    good_job = _make_job(company="GoodCo", apply_url="https://good.example.com/apply")
    bad_job = _make_job(company="BadUrlCo", apply_url="bad://not-a-valid-telegram-url")
    good_outbox = _make_outbox(connection, good_job, cycle_at=now)
    bad_outbox = _make_outbox(connection, bad_job, cycle_at=now)
    session = _mock_session_with_rows(
        [(good_outbox, connection, good_job), (bad_outbox, connection, bad_job)]
    )

    def send_message(text: str, *, chat_id: str) -> TelegramDelivery:
        if "bad://not-a-valid-telegram-url" in text:
            return TelegramDelivery(
                False, error="Bad Request: inline URL is invalid", status_code=400
            )
        return TelegramDelivery(True, message_id=77)

    telegram = MagicMock()
    telegram.send_message.side_effect = send_message

    delivered = deliver_pending(session, telegram, now, sleep=lambda _: None)

    assert delivered == 2
    assert good_outbox.status == "delivered"
    assert bad_outbox.status == "delivered"
    # 1 failed batch + 1 good single + 1 bad single (400) + 1 bad fallback (success)
    assert telegram.send_message.call_count == 4


# --- Bug E reproductions ---


@pytest.mark.parametrize(
    ("status_code", "error", "expected_blocked"),
    [
        (403, "Forbidden: bot was blocked by the user", True),
        (403, "Forbidden: user is deactivated", True),
        (403, "Forbidden: bot can't initiate conversation with a user", True),
        (403, "Forbidden: bot was kicked from the group chat", True),
        (403, "Forbidden: proxy access denied", False),
        (403, None, False),
        (500, "Upstream proxy blocked request", False),
        (None, "Forbidden by firewall", False),
        (429, "Too Many Requests: temporarily blocked", False),
    ],
)
def test_record_failure_only_marks_blocked_on_known_403_phrases(
    status_code: int | None, error: str | None, expected_blocked: bool
) -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    connection = _make_connection()
    job = _make_job()
    row = _make_outbox(connection, job, cycle_at=now)
    outcome = TelegramDelivery(False, error=error, status_code=status_code)

    _record_failure([row], connection, outcome, now)

    if expected_blocked:
        assert connection.status == "blocked"
        assert row.status == "failed"
    else:
        assert connection.status == "active"
        assert row.status == "pending"


@pytest.mark.parametrize(
    ("retry_after", "expected_delay"),
    [
        (None, DEFAULT_RATE_LIMIT_DELAY_SECONDS),
        (0, DEFAULT_RATE_LIMIT_DELAY_SECONDS),
        (1, MIN_RATE_LIMIT_DELAY_SECONDS),
        (45, 45),
    ],
)
def test_rate_limit_429_respects_minimum_and_fallback_delays(
    retry_after: int | None, expected_delay: int
) -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    connection = _make_connection()
    job = _make_job()
    row = _make_outbox(connection, job, cycle_at=now)
    outcome = TelegramDelivery(
        False, error="Too Many Requests", retry_after=retry_after, status_code=429
    )

    _record_failure([row], connection, outcome, now)

    assert row.status == "pending"
    assert row.attempts == 0
    assert row.next_attempt_at == now + timedelta(seconds=expected_delay)


def test_transient_errors_get_minimum_attempts_even_after_72h_cycle_delay() -> None:
    cycle_at = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    now = cycle_at + timedelta(hours=80)
    connection = _make_connection()
    job = _make_job()
    row = _make_outbox(connection, job, cycle_at=cycle_at)
    outcome = TelegramDelivery(False, error="Telegram returned HTTP 503", status_code=503)

    for attempt in range(1, MIN_TRANSIENT_ATTEMPTS):
        _record_failure([row], connection, outcome, now)
        assert row.status == "pending"
        assert row.attempts == attempt

    _record_failure([row], connection, outcome, now)
    assert row.status == "failed"
    assert row.attempts == MIN_TRANSIENT_ATTEMPTS


def test_deliver_pending_paces_distinct_vs_same_chat_and_skips_sleep_on_single_send() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    conn1 = _make_connection(chat_id=1001)
    conn2 = _make_connection(chat_id=1002)
    # Two large jobs for conn1 so they split into 2 messages, plus 1 job for conn2.
    job1 = _make_job(
        company="A" * 400,
        title="B" * 400,
        location="C" * 400,
        apply_url="https://example.com/" + "x" * 1500,
    )
    job2 = _make_job(
        company="D" * 400,
        title="E" * 400,
        location="F" * 400,
        apply_url="https://example.com/" + "y" * 1500,
    )
    job3 = _make_job(company="Figma")
    rows = [
        (_make_outbox(conn1, job1, cycle_at=now), conn1, job1),
        (_make_outbox(conn1, job2, cycle_at=now), conn1, job2),
        (_make_outbox(conn2, job3, cycle_at=now), conn2, job3),
    ]
    session = _mock_session_with_rows(rows)
    telegram = MagicMock()
    telegram.send_message.return_value = TelegramDelivery(True, message_id=1)
    sleeps: list[float] = []

    delivered = deliver_pending(session, telegram, now, sleep=sleeps.append)

    assert delivered == 3
    assert sleeps == [DEFAULT_CHAT_PACING_SECONDS, DEFAULT_GLOBAL_PACING_SECONDS]

    # Single send performs zero sleeps.
    single_sleeps: list[float] = []
    single_session = _mock_session_with_rows(
        [(_make_outbox(conn2, job3, cycle_at=now), conn2, job3)]
    )
    assert deliver_pending(single_session, telegram, now, sleep=single_sleeps.append) == 1
    assert single_sleeps == []


def test_deliver_pending_failed_user_does_not_block_other_users() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    conn1 = _make_connection(chat_id=1001)
    conn2 = _make_connection(chat_id=1002)
    job1 = _make_job(company="Stripe")
    job2 = _make_job(company="Figma")
    outbox1 = _make_outbox(conn1, job1, cycle_at=now)
    outbox2 = _make_outbox(conn2, job2, cycle_at=now)
    session = _mock_session_with_rows([(outbox1, conn1, job1), (outbox2, conn2, job2)])

    def send_message(text: str, *, chat_id: str) -> TelegramDelivery:
        if chat_id == "1001":
            return TelegramDelivery(False, error="Telegram returned HTTP 500", status_code=500)
        return TelegramDelivery(True, message_id=99)

    telegram = MagicMock()
    telegram.send_message.side_effect = send_message

    delivered = deliver_pending(session, telegram, now, sleep=lambda _: None)

    assert delivered == 1
    assert outbox1.status == "pending"
    assert outbox1.attempts == 1
    assert outbox2.status == "delivered"


def test_deliver_pending_keeps_healthy_job_when_poison_pill_fails_fallback_too() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    connection = _make_connection()
    bad_job = _make_job(company="PoisonCo")
    good_job = _make_job(company="HealthyCo")
    bad_outbox = _make_outbox(connection, bad_job, cycle_at=now)
    good_outbox = _make_outbox(connection, good_job, cycle_at=now)
    session = _mock_session_with_rows(
        [(bad_outbox, connection, bad_job), (good_outbox, connection, good_job)]
    )

    def send_message(text: str, *, chat_id: str) -> TelegramDelivery:
        if "PoisonCo" in text:
            return TelegramDelivery(False, error="Bad Request: malformed content", status_code=400)
        return TelegramDelivery(True, message_id=88)

    telegram = MagicMock()
    telegram.send_message.side_effect = send_message

    delivered = deliver_pending(session, telegram, now, sleep=lambda _: None)

    assert delivered == 1
    assert bad_outbox.status == "pending"
    assert bad_outbox.attempts == 1
    assert good_outbox.status == "delivered"
    # 1 failed batch + 1 bad single + 1 bad fallback + 1 good single
    assert telegram.send_message.call_count == 4


def test_deliver_pending_single_job_400_retries_once_with_fallback() -> None:
    now = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    connection = _make_connection()
    job = _make_job(company="OddUrlCo", apply_url="bad://invalid")
    outbox = _make_outbox(connection, job, cycle_at=now)
    session = _mock_session_with_rows([(outbox, connection, job)])

    def send_message(text: str, *, chat_id: str) -> TelegramDelivery:
        if "<a href=" in text:
            return TelegramDelivery(False, error="Bad Request: invalid URL", status_code=400)
        return TelegramDelivery(True, message_id=55)

    telegram = MagicMock()
    telegram.send_message.side_effect = send_message

    delivered = deliver_pending(session, telegram, now, sleep=lambda _: None)

    assert delivered == 1
    assert outbox.status == "delivered"
    assert telegram.send_message.call_count == 2
    fallback_text = telegram.send_message.call_args_list[1].args[0]
    assert "<a href=" not in fallback_text
    assert "OddUrlCo" in fallback_text


def test_message_batches_url_budget_exact_boundary() -> None:
    prefix = "<b>Co</b>\n💼 SWE\n📍 US\n"
    url_budget = (
        TELEGRAM_MESSAGE_LIMIT
        - len(_message_header(1))
        - len(prefix)
        - len('🔗 <a href="">Apply</a>')
    )
    exact_url = "https://e.co/" + "a" * (url_budget - len("https://e.co/"))
    exact_job = _make_job(company="Co", title="SWE", location="US", apply_url=exact_url)
    over_job = _make_job(company="Co", title="SWE", location="US", apply_url=exact_url + "b")

    exact_message, _ = _message_batches([exact_job])[0]
    over_message, _ = _message_batches([over_job])[0]

    assert len(exact_message) == TELEGRAM_MESSAGE_LIMIT
    assert f'<a href="{exact_url}">Apply</a>' in exact_message
    assert len(over_message) <= TELEGRAM_MESSAGE_LIMIT
    assert "<a href=" not in over_message
    assert "Apply link unavailable" in over_message
