"""Private Telegram connection and database-backed delivery workflow."""

import hashlib
import logging
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape
from typing import Literal
from uuid import UUID

from bs4 import BeautifulSoup
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db_models import (
    JobPosting,
    JobPostingSource,
    NotificationDelivery,
    NotificationOutbox,
    Source,
    TelegramConnection,
    TelegramLinkIntent,
    UserNotificationPreference,
)
from app.jobs.categories import (
    DEFAULT_NOTIFICATION_CATEGORIES,
    JobCategory,
    normalize_categories,
)
from app.notifications.telegram import TelegramClient, TelegramDelivery
from app.sources.registry import SOURCES, SourceName

logger = logging.getLogger(__name__)

TOKEN_TTL = timedelta(minutes=10)
# Stable, application-specific bigint shared by every delivery entry point.
DELIVERY_LOCK_KEY = 0x4752414452414441
TELEGRAM_MESSAGE_LIMIT = 4096
DEFAULT_DELIVERY_BATCH_ROWS = 100
DEFAULT_GLOBAL_PACING_SECONDS = 0.05
DEFAULT_CHAT_PACING_SECONDS = 1.0
DEFAULT_RATE_LIMIT_DELAY_SECONDS = 30
MIN_RATE_LIMIT_DELAY_SECONDS = 5
MAX_RETRY_DELAY_SECONDS = 3600
MAX_RETRY_WINDOW = timedelta(hours=72)
MIN_TRANSIENT_ATTEMPTS = 8
MAX_TRANSIENT_ATTEMPTS = 78
_MAX_DISPLAY_FIELD_LENGTH = 512
_TRACKER_HTML_TAG = re.compile(r"</?(?:a|b|em|i|span|strong)\b", re.IGNORECASE)
_FALLBACK_LINK_TEXT = "🔗 Apply link unavailable (view on GradRadar)"
_PERMANENT_BLOCK_PHRASES = (
    "bot was blocked by the user",
    "user is deactivated",
    "bot can't initiate conversation",
    "bot was kicked",
)


@dataclass
class DeliveryPassStats:
    """Outcome summary populated by ``deliver_pending`` for chunked callers."""

    lock_acquired: bool = True
    fetched: int = 0
    delivered: int = 0
    aborted: bool = False


StartConsumeResult = Literal[
    "connected",
    "already_connected",
    "expired_or_used",
    "invalid",
    "chat_conflict",
    "telegram_user_conflict",
    "user_conflict",
]


def create_link_intent(session: Session, user_id: UUID, now: datetime) -> tuple[str, datetime]:
    session.execute(
        update(TelegramLinkIntent)
        .where(TelegramLinkIntent.user_id == user_id, TelegramLinkIntent.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    token = secrets.token_urlsafe(32)
    expires_at = now + TOKEN_TTL
    session.add(
        TelegramLinkIntent(
            token_hash=_token_hash(token), user_id=user_id, created_at=now, expires_at=expires_at
        )
    )
    return token, expires_at


def connection_state(session: Session, user_id: UUID, now: datetime) -> tuple[str, datetime | None]:
    connection = session.scalar(
        select(TelegramConnection).where(TelegramConnection.user_id == user_id)
    )
    if connection and connection.status == "active":
        return "connected", None
    intent = session.scalar(
        select(TelegramLinkIntent)
        .where(
            TelegramLinkIntent.user_id == user_id,
            TelegramLinkIntent.consumed_at.is_(None),
            TelegramLinkIntent.expires_at > now,
        )
        .order_by(TelegramLinkIntent.created_at.desc())
    )
    if intent:
        return "pending", intent.expires_at
    return ("disabled", None) if connection else ("not_connected", None)


def disable_connection(session: Session, user_id: UUID, now: datetime) -> bool:
    connection = session.scalar(
        select(TelegramConnection).where(TelegramConnection.user_id == user_id)
    )
    if not connection:
        return False
    connection.status, connection.disabled_at, connection.updated_at = "disabled", now, now
    session.execute(
        update(NotificationOutbox)
        .where(
            NotificationOutbox.telegram_connection_id == connection.id,
            NotificationOutbox.status == "pending",
        )
        .values(status="cancelled", last_error="Telegram alerts disconnected")
    )
    return True


def consume_start(
    session: Session, token: str, telegram_user_id: int, telegram_chat_id: int, now: datetime
) -> StartConsumeResult:
    if not token or len(token) > 64:
        return "invalid"
    intent = session.scalar(
        select(TelegramLinkIntent)
        .where(TelegramLinkIntent.token_hash == _token_hash(token))
        .with_for_update()
    )
    if not intent or intent.consumed_at or intent.expires_at <= now:
        return "expired_or_used"
    existing_chat = session.scalar(
        select(TelegramConnection).where(TelegramConnection.telegram_chat_id == telegram_chat_id)
    )
    existing_user = session.scalar(
        select(TelegramConnection).where(TelegramConnection.user_id == intent.user_id)
    )
    existing_telegram_user = session.scalar(
        select(TelegramConnection).where(TelegramConnection.telegram_user_id == telegram_user_id)
    )
    if existing_chat and existing_chat is not existing_user:
        return "chat_conflict"
    if existing_telegram_user and existing_telegram_user is not existing_user:
        return "telegram_user_conflict"
    connection = existing_user or existing_chat
    if connection:
        if connection.user_id != intent.user_id or connection.telegram_user_id != telegram_user_id:
            return "user_conflict"
        if connection.status == "active":
            return "already_connected"
        connection.telegram_chat_id = telegram_chat_id
        connection.status = "active"
        connection.activated_at = now
        connection.disabled_at = None
        connection.updated_at = now
        intent.consumed_at = now
        return "connected"
    intent.consumed_at = now
    session.add(
        TelegramConnection(
            user_id=intent.user_id,
            telegram_user_id=telegram_user_id,
            telegram_chat_id=telegram_chat_id,
            status="active",
            created_at=now,
            activated_at=now,
            updated_at=now,
        )
    )
    return "connected"


_CANONICAL_GITHUB_SOURCES: tuple[SourceName, ...] = tuple(source.name for source in SOURCES)


def normalize_subscribed_sources(
    sources: list[SourceName] | list[str] | None,
) -> list[str] | None:
    if sources is None:
        return None
    selected = {str(source) for source in sources}
    return [source.value for source in _CANONICAL_GITHUB_SOURCES if source.value in selected]


def get_notification_preferences(
    session: Session, user_id: UUID
) -> tuple[list[JobCategory], list[SourceName] | None]:
    preference = session.scalar(
        select(UserNotificationPreference).where(UserNotificationPreference.user_id == user_id)
    )
    if preference is None:
        return list(DEFAULT_NOTIFICATION_CATEGORIES), None
    categories = (
        [JobCategory(value) for value in normalize_categories(preference.subscribed_categories)]
        if preference.subscribed_categories
        else list(DEFAULT_NOTIFICATION_CATEGORIES)
    )
    normalized_sources = normalize_subscribed_sources(preference.subscribed_sources)
    sources = (
        [SourceName(value) for value in normalized_sources]
        if normalized_sources is not None
        else None
    )
    return categories, sources


def get_subscribed_categories(session: Session, user_id: UUID) -> list[JobCategory]:
    categories, _ = get_notification_preferences(session, user_id)
    return categories


def set_notification_preferences(
    session: Session,
    user_id: UUID,
    categories: list[JobCategory],
    sources: list[SourceName] | None,
    now: datetime,
) -> tuple[list[JobCategory], list[SourceName] | None]:
    normalized_categories = normalize_categories(categories)
    if not normalized_categories:
        raise ValueError("at least one category is required")
    normalized_sources = normalize_subscribed_sources(sources)
    if sources is not None and not normalized_sources:
        raise ValueError("at least one source is required when filtering by source")
    stmt = insert(UserNotificationPreference).values(
        user_id=user_id,
        subscribed_categories=normalized_categories,
        subscribed_sources=normalized_sources,
        created_at=now,
        updated_at=now,
    )
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=[UserNotificationPreference.user_id],
            set_={
                "subscribed_categories": stmt.excluded.subscribed_categories,
                "subscribed_sources": stmt.excluded.subscribed_sources,
                "updated_at": stmt.excluded.updated_at,
            },
        )
    )
    return (
        [JobCategory(value) for value in normalized_categories],
        [SourceName(value) for value in normalized_sources]
        if normalized_sources is not None
        else None,
    )


def set_subscribed_categories(
    session: Session,
    user_id: UUID,
    categories: list[JobCategory],
    now: datetime,
) -> list[JobCategory]:
    _, existing_sources = get_notification_preferences(session, user_id)
    updated_categories, _ = set_notification_preferences(
        session, user_id, categories, existing_sources, now
    )
    return updated_categories


def enqueue_new_jobs(
    session: Session,
    job_ids: list[UUID],
    cycle_at: datetime,
    *,
    source_name: str | None = None,
) -> int:
    if not job_ids:
        return 0
    jobs = session.execute(
        select(JobPosting.id, JobPosting.first_seen_at, JobPosting.categories).where(
            JobPosting.id.in_(job_ids)
        )
    ).all()
    sources_by_job: dict[UUID, set[str]] = {}
    if source_name is not None:
        sources_by_job = {job_id: {source_name} for job_id, _, _ in jobs}
    else:
        source_links = session.execute(
            select(JobPostingSource.job_posting_id, Source.name)
            .join(Source, JobPostingSource.source_id == Source.id)
            .where(
                JobPostingSource.job_posting_id.in_(job_ids),
                JobPostingSource.active,
                Source.enabled,
            )
        ).all()
        for job_id, linked_source_name in source_links:
            sources_by_job.setdefault(job_id, set()).add(linked_source_name)

    default_categories = [category.value for category in DEFAULT_NOTIFICATION_CATEGORIES]
    connection_rows = session.execute(
        select(
            TelegramConnection,
            UserNotificationPreference.subscribed_categories,
            UserNotificationPreference.subscribed_sources,
        )
        .outerjoin(
            UserNotificationPreference,
            UserNotificationPreference.user_id == TelegramConnection.user_id,
        )
        .where(TelegramConnection.status == "active")
    ).all()
    rows = [
        {
            "job_posting_id": job_id,
            "telegram_connection_id": connection.id,
            "ingestion_cycle_at": cycle_at,
            "status": "pending",
            "attempts": 0,
            "next_attempt_at": cycle_at,
        }
        for job_id, first_seen_at, job_categories in jobs
        for connection, subscribed_categories, subscribed_sources in connection_rows
        if connection.activated_at is not None
        and connection.activated_at <= first_seen_at
        and bool(set(job_categories or []) & set(subscribed_categories or default_categories))
        and (
            subscribed_sources is None
            or bool(sources_by_job.get(job_id, set()) & set(subscribed_sources))
        )
    ]
    if not rows:
        logger.info("notifications.enqueue.completed new_jobs=%s enqueued=0", len(job_ids))
        return 0
    inserted_rows = session.execute(
        insert(NotificationOutbox)
        .values(rows)
        .on_conflict_do_nothing(
            index_elements=[
                NotificationOutbox.job_posting_id,
                NotificationOutbox.telegram_connection_id,
            ]
        )
        .returning(NotificationOutbox.id)
    ).all()
    logger.info(
        "notifications.enqueue.completed new_jobs=%s active_connections=%s enqueued=%s",
        len(job_ids),
        len(connection_rows),
        len(inserted_rows),
    )
    return len(inserted_rows)


def requeue_failed_notifications(session: Session, now: datetime) -> int:
    """Reset failed outbox rows for active Telegram connections back to pending."""
    active_connection_ids = select(TelegramConnection.id).where(
        TelegramConnection.status == "active"
    )
    requeued_ids = session.execute(
        update(NotificationOutbox)
        .where(
            NotificationOutbox.status == "failed",
            NotificationOutbox.telegram_connection_id.in_(active_connection_ids),
        )
        .values(
            status="pending",
            attempts=0,
            next_attempt_at=now,
            locked_at=None,
            last_error=None,
        )
        .returning(NotificationOutbox.id)
    ).all()
    count = len(requeued_ids)
    logger.info("notifications.requeue.completed requeued=%s", count)
    return count


def deliver_pending(
    session: Session,
    telegram: TelegramClient,
    now: datetime,
    *,
    max_rows: int | None = DEFAULT_DELIVERY_BATCH_ROWS,
    sleep: Callable[[float], None] = time.sleep,
    pacing_delay_seconds: float = DEFAULT_GLOBAL_PACING_SECONDS,
    same_chat_pacing_delay_seconds: float = DEFAULT_CHAT_PACING_SECONDS,
    stats: DeliveryPassStats | None = None,
) -> int:
    """Deliver one bounded pass, holding the exclusive lock until the caller commits/rolls back."""
    acquired = session.scalar(
        text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": DELIVERY_LOCK_KEY}
    )
    if not acquired:
        if stats is not None:
            stats.lock_acquired = False
        logger.info("notifications.delivery.skipped reason=worker_already_running")
        return 0
    query = (
        select(NotificationOutbox, TelegramConnection, JobPosting)
        .join(
            TelegramConnection,
            NotificationOutbox.telegram_connection_id == TelegramConnection.id,
        )
        .join(JobPosting, NotificationOutbox.job_posting_id == JobPosting.id)
        .where(
            NotificationOutbox.status == "pending",
            NotificationOutbox.next_attempt_at <= now,
            TelegramConnection.status == "active",
        )
        .order_by(
            NotificationOutbox.telegram_connection_id,
            NotificationOutbox.ingestion_cycle_at,
            NotificationOutbox.id,
        )
        .with_for_update(of=NotificationOutbox, skip_locked=True)
    )
    if max_rows is not None:
        query = query.limit(max_rows)
    rows = session.execute(query).tuples().all()
    if stats is not None:
        stats.fetched = len(rows)

    groups: dict[UUID, list[tuple[NotificationOutbox, TelegramConnection, JobPosting]]] = {}
    for row in rows:
        groups.setdefault(row[0].telegram_connection_id, []).append(row)

    delivered = 0
    aborted = False
    last_chat_id: int | None = None

    def _pace_before_send(chat_id: int) -> None:
        nonlocal last_chat_id
        if last_chat_id is not None:
            delay = (
                same_chat_pacing_delay_seconds if last_chat_id == chat_id else pacing_delay_seconds
            )
            if delay > 0:
                sleep(delay)
        last_chat_id = chat_id

    def _send_and_record(
        message: str,
        connection: TelegramConnection,
        outbox_rows: list[NotificationOutbox],
    ) -> TelegramDelivery:
        _pace_before_send(connection.telegram_chat_id)
        outcome = telegram.send_message(message, chat_id=str(connection.telegram_chat_id))
        for outbox in outbox_rows:
            session.add(
                NotificationDelivery(
                    notification_outbox_id=outbox.id,
                    attempted_at=now,
                    telegram_message_id=outcome.message_id,
                    success=outcome.success,
                    error=outcome.error,
                )
            )
        return outcome

    def _mark_delivered(outbox_rows: list[NotificationOutbox], outcome: TelegramDelivery) -> int:
        for outbox in outbox_rows:
            outbox.status, outbox.delivered_at, outbox.locked_at = "delivered", now, None
        logger.info(
            "notifications.delivery.succeeded jobs=%s message_id=%s",
            len(outbox_rows),
            outcome.message_id,
        )
        return len(outbox_rows)

    def _defer_remaining_connection_rows(
        connection: TelegramConnection,
        attempted_ids: set[UUID],
        retry_at: datetime,
        group_outbox_rows: list[NotificationOutbox],
    ) -> None:
        for row in group_outbox_rows:
            if (
                row.id not in attempted_ids
                and row.status == "pending"
                and row.next_attempt_at <= now
            ):
                row.next_attempt_at = retry_at
                row.locked_at = None
        session.execute(
            update(NotificationOutbox)
            .where(
                NotificationOutbox.telegram_connection_id == connection.id,
                NotificationOutbox.status == "pending",
                NotificationOutbox.next_attempt_at <= now,
                NotificationOutbox.id.not_in(attempted_ids),
            )
            .values(next_attempt_at=retry_at, locked_at=None)
        )

    def _deliver_single_with_fallback(
        job: JobPosting,
        outbox: NotificationOutbox,
        connection: TelegramConnection,
        group_outbox_rows: list[NotificationOutbox],
        *,
        initial_outcome: TelegramDelivery | None = None,
    ) -> tuple[int, bool, bool]:
        """Deliver one job, retrying once with plain fallback text on HTTP 400.

        Returns ``(delivered_count, stop_user, abort_pass)``.
        """
        if initial_outcome is None:
            outcome = _send_and_record(_render_message([job]), connection, [outbox])
            if outcome.success:
                return _mark_delivered([outbox], outcome), False, False
        else:
            outcome = initial_outcome

        if outcome.status_code == 400:
            logger.warning(
                "notifications.delivery.fallback job_id=%s error=%s",
                job.id,
                outcome.error,
            )
            fallback_outcome = _send_and_record(_render_fallback_message(job), connection, [outbox])
            if fallback_outcome.success:
                return _mark_delivered([outbox], fallback_outcome), False, False
            outcome = fallback_outcome

        retry_at = _record_failure([outbox], connection, outcome, now)
        _log_delivery_failure([outbox], connection, outcome)
        if outcome.status_code == 401:
            return 0, True, True
        if outcome.status_code == 400:
            # Isolated to this single job; keep delivering remaining jobs for this user.
            return 0, False, False
        if retry_at is not None and connection.status == "active":
            _defer_remaining_connection_rows(connection, {outbox.id}, retry_at, group_outbox_rows)
        return 0, True, False

    logger.info(
        "notifications.delivery.started pending=%s batches=%s",
        len(rows),
        sum(len(_message_batches([row[2] for row in group])) for group in groups.values()),
    )
    for group in groups.values():
        if aborted:
            break
        outbox_rows = [row[0] for row in group]
        connection = group[0][1]
        jobs = [row[2] for row in group]
        outbox_by_job = {outbox.job_posting_id: outbox for outbox in outbox_rows}
        for message, message_jobs in _message_batches(jobs):
            message_outbox_rows = [outbox_by_job[job.id] for job in message_jobs]
            outcome = _send_and_record(message, connection, message_outbox_rows)
            if outcome.success:
                delivered += _mark_delivered(message_outbox_rows, outcome)
                continue

            if outcome.status_code == 400:
                if len(message_jobs) > 1:
                    logger.warning(
                        "notifications.delivery.batch_400_isolating jobs=%s error=%s",
                        len(message_jobs),
                        outcome.error,
                    )
                    stop_user = False
                    for job in message_jobs:
                        single_delivered, stop_user, aborted = _deliver_single_with_fallback(
                            job, outbox_by_job[job.id], connection, outbox_rows
                        )
                        delivered += single_delivered
                        if aborted or stop_user:
                            break
                    if aborted or stop_user:
                        break
                    continue

                single_delivered, stop_user, aborted = _deliver_single_with_fallback(
                    message_jobs[0],
                    message_outbox_rows[0],
                    connection,
                    outbox_rows,
                    initial_outcome=outcome,
                )
                delivered += single_delivered
                if aborted or stop_user:
                    break
                continue

            retry_at = _record_failure(message_outbox_rows, connection, outcome, now)
            _log_delivery_failure(message_outbox_rows, connection, outcome)
            if outcome.status_code == 401:
                aborted = True
                logger.error("notifications.delivery.aborted reason=unauthorized")
                break
            if retry_at is not None and connection.status == "active":
                _defer_remaining_connection_rows(
                    connection,
                    {outbox.id for outbox in message_outbox_rows},
                    retry_at,
                    outbox_rows,
                )
            break

    if stats is not None:
        stats.delivered = delivered
        stats.aborted = aborted
    logger.info(
        "notifications.delivery.completed pending=%s delivered=%s failed_or_deferred=%s aborted=%s",
        len(rows),
        delivered,
        len(rows) - delivered,
        aborted,
    )
    return delivered


def _log_delivery_failure(
    rows: list[NotificationOutbox],
    connection: TelegramConnection,
    outcome: TelegramDelivery,
) -> None:
    logger.error(
        "notifications.delivery.failed jobs=%s error=%s status_code=%s retry_after=%s blocked=%s",
        len(rows),
        outcome.error,
        outcome.status_code,
        outcome.retry_after,
        connection.status == "blocked",
    )


def _is_permanently_blocked(outcome: TelegramDelivery) -> bool:
    if outcome.status_code != 403 or not outcome.error:
        return False
    error_lower = outcome.error.lower()
    return any(phrase in error_lower for phrase in _PERMANENT_BLOCK_PHRASES)


def _record_failure(
    rows: list[NotificationOutbox],
    connection: TelegramConnection,
    outcome: TelegramDelivery,
    now: datetime,
) -> datetime | None:
    if _is_permanently_blocked(outcome):
        connection.status, connection.disabled_at, connection.updated_at = "blocked", now, now
        for row in rows:
            row.attempts += 1
            row.last_error, row.locked_at = outcome.error, None
            row.status = "failed"
        return None

    if outcome.status_code == 429:
        raw_delay = outcome.retry_after
        delay = (
            max(raw_delay, MIN_RATE_LIMIT_DELAY_SECONDS)
            if raw_delay is not None and raw_delay > 0
            else DEFAULT_RATE_LIMIT_DELAY_SECONDS
        )
        retry_at = now + timedelta(seconds=delay)
        for row in rows:
            row.last_error, row.locked_at = outcome.error, None
            row.next_attempt_at = retry_at
        return retry_at

    retry_at: datetime | None = None
    for row in rows:
        row.attempts += 1
        row.last_error, row.locked_at = outcome.error, None
        exhausted_window = (
            row.attempts >= MIN_TRANSIENT_ATTEMPTS
            and now - row.ingestion_cycle_at >= MAX_RETRY_WINDOW
        )
        if row.attempts >= MAX_TRANSIENT_ATTEMPTS or exhausted_window:
            row.status = "failed"
        else:
            delay = (
                outcome.retry_after
                if outcome.retry_after is not None and outcome.retry_after > 0
                else min(60 * (2 ** min(row.attempts, 6)), MAX_RETRY_DELAY_SECONDS)
            )
            row_retry_at = now + timedelta(seconds=delay)
            row.next_attempt_at = row_retry_at
            if retry_at is None or row_retry_at > retry_at:
                retry_at = row_retry_at
    return retry_at


def _message_batches(jobs: list[JobPosting]) -> list[tuple[str, list[JobPosting]]]:
    batches: list[list[JobPosting]] = []
    current_jobs: list[JobPosting] = []
    for job in jobs:
        candidate_jobs = [*current_jobs, job]
        if len(_render_message(candidate_jobs)) > TELEGRAM_MESSAGE_LIMIT and current_jobs:
            batches.append(current_jobs)
            current_jobs = [job]
        else:
            current_jobs = candidate_jobs
    if current_jobs:
        batches.append(current_jobs)
    return [(_render_message(batch), batch) for batch in batches]


def _message_header(count: int) -> str:
    noun = "job" if count == 1 else "jobs"
    return f"🔔 {count} new {noun} found\n\n"


def _render_message(jobs: list[JobPosting]) -> str:
    return _message_header(len(jobs)) + "\n\n──────────────\n\n".join(
        _job_line(job) for job in jobs
    )


def _render_fallback_message(job: JobPosting) -> str:
    company = _escape_html(job.company_name, _MAX_DISPLAY_FIELD_LENGTH)
    title = _escape_html(job.title, _MAX_DISPLAY_FIELD_LENGTH)
    location = _escape_html(job.location, _MAX_DISPLAY_FIELD_LENGTH)
    return f"{_message_header(1)}{company}\n💼 {title}\n📍 {location}\n{_FALLBACK_LINK_TEXT}"


def _job_line(job: JobPosting) -> str:
    company = _escape_html(job.company_name, _MAX_DISPLAY_FIELD_LENGTH)
    title = _escape_html(job.title, _MAX_DISPLAY_FIELD_LENGTH)
    location = _escape_html(job.location, _MAX_DISPLAY_FIELD_LENGTH)
    prefix = f"<b>{company}</b>\n💼 {title}\n📍 {location}\n"
    apply_url = escape(job.apply_url.strip(), quote=True)
    url_budget = (
        TELEGRAM_MESSAGE_LIMIT
        - len(_message_header(1))
        - len(prefix)
        - len('🔗 <a href="">Apply</a>')
    )
    if not apply_url or len(apply_url) > url_budget:
        return f"{prefix}{_FALLBACK_LINK_TEXT}"
    return f'{prefix}🔗 <a href="{apply_url}">Apply</a>'


def _escape_html(value: str, limit: int, *, quote: bool = False) -> str:
    plain_text = (
        BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
        if _TRACKER_HTML_TAG.search(value)
        else value
    )
    escaped = escape(plain_text, quote=quote)
    if len(escaped) <= limit:
        return escaped
    truncated = ""
    for character in plain_text:
        candidate = escape(f"{truncated}{character}…", quote=quote)
        if len(candidate) > limit:
            break
        truncated += character
    return escape(f"{truncated}…", quote=quote)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
