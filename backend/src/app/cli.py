import argparse
import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_session_factory, transaction
from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.ingestion.boards import ingest_all_boards
from app.ingestion.github import IngestionSummary, ingest_all
from app.jobs.repository import backfill_job_categories
from app.notifications.health import (
    DeliveryRunHealth,
    inspect_delivery_run,
    log_delivery_health,
)
from app.notifications.service import (
    DEFAULT_DELIVERY_BATCH_ROWS,
    DeliveryPassStats,
    deliver_pending,
    requeue_failed_notifications,
)
from app.notifications.telegram import TelegramClient
from app.sources.registry import bootstrap_sources
from app.sources.seed_boards import bootstrap_seed_boards

logger = logging.getLogger(__name__)


def run_ingestion(
    session_factory: sessionmaker[Session],
    github_token: str | None,
) -> list[IngestionSummary]:
    logger.info("Preparing ingestion worker")
    with session_factory.begin() as session:
        bootstrap_seed_boards(session)
    logger.info("Running GitHub source ingestion")
    summaries = ingest_all(session_factory, github_token)
    logger.info("Running company board ingestion")
    board_results = ingest_all_boards(session_factory)
    summaries.extend(IngestionSummary(source=name, status=status) for name, status in board_results)
    failed_sources = [summary.source for summary in summaries if summary.status == "failed"]
    if failed_sources:
        logger.warning(
            "Ingestion worker completed with %s failed sources: %s",
            len(failed_sources),
            ", ".join(failed_sources),
        )
    logger.info("Ingestion worker finished: %s sources processed", len(summaries))
    return summaries


def run_notification_delivery(
    session_factory: sessionmaker[Session],
    telegram_bot_token: str,
    *,
    batch_size: int = DEFAULT_DELIVERY_BATCH_ROWS,
) -> DeliveryRunHealth:
    logger.info("Delivering pending Telegram notifications")
    started_at = datetime.now(UTC)
    total_delivered = 0
    lock_acquired = False
    with TelegramClient(telegram_bot_token) as telegram:
        while True:
            pass_stats = DeliveryPassStats()
            with session_factory.begin() as session:
                delivered = deliver_pending(
                    session,
                    telegram,
                    datetime.now(UTC),
                    max_rows=batch_size,
                    stats=pass_stats,
                )
            total_delivered += delivered
            if pass_stats.lock_acquired:
                lock_acquired = True
            if not pass_stats.lock_acquired or pass_stats.aborted:
                break
            if pass_stats.fetched > 0:
                if pass_stats.fetched < batch_size:
                    break
            elif delivered < batch_size:
                break
        auth_error = getattr(telegram, "had_auth_error", False) is True

    if not lock_acquired:
        health = DeliveryRunHealth(delivered=0)
    else:
        with session_factory.begin() as session:
            health = inspect_delivery_run(
                session,
                started_at,
                delivered=total_delivered,
                auth_error=auth_error,
            )
    log_delivery_health(health)
    return health


def run_requeue_failed_notifications(session_factory: sessionmaker[Session]) -> int:
    logger.info("Requeuing failed Telegram notifications for active connections")
    with session_factory.begin() as session:
        requeued = requeue_failed_notifications(session, datetime.now(UTC))
    logger.info("Requeued %s failed Telegram notifications", requeued)
    return requeued


def run_backfill_categories(session_factory: sessionmaker[Session]) -> int:
    logger.info("Backfilling job categories")
    with session_factory.begin() as session:
        updated = backfill_job_categories(session)
    logger.info("Backfilled categories for %s jobs", updated)
    return updated


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=(
            "bootstrap-sources",
            "ingest",
            "deliver-notifications",
            "requeue-failed-notifications",
            "backfill-categories",
        ),
    )
    command = parser.parse_args().command
    settings = get_settings()
    configure_logging(settings.log_level)
    if command == "deliver-notifications" and not settings.telegram_bot_token:
        parser.error("TELEGRAM_BOT_TOKEN is required for deliver-notifications")
    session_factory = create_session_factory(settings)
    try:
        if command == "ingest":
            summaries = run_ingestion(session_factory, settings.github_token)
            if all(summary.status == "failed" for summary in summaries):
                raise SystemExit(1)
            return
        if command == "deliver-notifications":
            assert settings.telegram_bot_token is not None
            health = run_notification_delivery(session_factory, settings.telegram_bot_token)
            if health.is_systemic_failure:
                raise SystemExit(1)
            return
        if command == "requeue-failed-notifications":
            requeued = run_requeue_failed_notifications(session_factory)
            print(f"requeued failed notifications (count={requeued})")
            return
        if command == "backfill-categories":
            updated = run_backfill_categories(session_factory)
            print(f"backfilled job categories (updated={updated})")
            return
        with transaction(session_factory) as session:
            created = bootstrap_sources(session) + bootstrap_seed_boards(session)
        print(f"bootstrapped sources (created={created})")
    finally:
        session_factory.kw["bind"].dispose()


if __name__ == "__main__":
    main()
