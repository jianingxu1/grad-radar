"""Delivery run health auditing and backlog observability for CLI workers."""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db_models import (
    NotificationDelivery,
    NotificationOutbox,
    TelegramConnection,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeliveryRunHealth:
    """Outcome and outbox backlog summary for one delivery worker pass."""

    delivered: int
    attempted: int = 0
    succeeded: int = 0
    failed: int = 0
    blocked_failed: int = 0
    non_blocked_failed: int = 0
    auth_error: bool = False
    pending_outbox: int = 0
    failed_outbox: int = 0

    @property
    def is_systemic_failure(self) -> bool:
        """Return True when the run indicates an auth failure or total delivery outage."""
        if self.auth_error:
            return True
        return self.delivered == 0 and self.succeeded == 0 and self.non_blocked_failed > 0


def _is_auth_error(error: str | None) -> bool:
    if not error:
        return False
    lowered = error.lower()
    return "unauthorized" in lowered or "http 401" in lowered


def _is_blocked_error(error: str | None) -> bool:
    if not error:
        return False
    lowered = error.lower()
    return any(
        phrase in lowered
        for phrase in (
            "bot was blocked by the user",
            "user is deactivated",
            "bot can't initiate conversation",
            "bot was kicked",
        )
    )


def inspect_delivery_run(
    session: Session,
    started_at: datetime,
    *,
    delivered: int,
    auth_error: bool = False,
) -> DeliveryRunHealth:
    """Inspect delivery attempts recorded since ``started_at`` and current outbox backlog."""
    session.flush()
    attempt_rows = session.execute(
        select(
            NotificationDelivery.success,
            NotificationDelivery.error,
            TelegramConnection.status,
        )
        .join(
            NotificationOutbox,
            NotificationDelivery.notification_outbox_id == NotificationOutbox.id,
        )
        .join(
            TelegramConnection,
            NotificationOutbox.telegram_connection_id == TelegramConnection.id,
        )
        .where(NotificationDelivery.attempted_at >= started_at)
    ).all()

    attempted = len(attempt_rows)
    succeeded = sum(1 for success, _, _ in attempt_rows if success)
    failed = attempted - succeeded
    blocked_failed = sum(
        1
        for success, error, conn_status in attempt_rows
        if not success and (conn_status == "blocked" or _is_blocked_error(error))
    )
    non_blocked_failed = failed - blocked_failed
    detected_auth_error = auth_error or any(
        (not success) and _is_auth_error(error) for success, error, _ in attempt_rows
    )

    outbox_rows = session.execute(
        select(NotificationOutbox.status, func.count())
        .where(NotificationOutbox.status.in_(("pending", "failed")))
        .group_by(NotificationOutbox.status)
    ).all()
    outbox_counts = {status: int(count) for status, count in outbox_rows}

    return DeliveryRunHealth(
        delivered=delivered,
        attempted=attempted,
        succeeded=succeeded,
        failed=failed,
        blocked_failed=blocked_failed,
        non_blocked_failed=non_blocked_failed,
        auth_error=detected_auth_error,
        pending_outbox=outbox_counts.get("pending", 0),
        failed_outbox=outbox_counts.get("failed", 0),
    )


def log_delivery_health(health: DeliveryRunHealth) -> None:
    """Emit structured log messages for the delivery run health and queue backlog."""
    if health.is_systemic_failure:
        logger.error(
            "Telegram delivery worker failed systemically: "
            "delivered=%s attempted=%s failed=%s non_blocked_failed=%s auth_error=%s "
            "pending_outbox=%s failed_outbox=%s",
            health.delivered,
            health.attempted,
            health.failed,
            health.non_blocked_failed,
            health.auth_error,
            health.pending_outbox,
            health.failed_outbox,
        )
        return
    if health.failed > 0 or health.pending_outbox > 0:
        logger.warning(
            "Telegram delivery worker finished with failures or pending backlog: "
            "delivered=%s attempted=%s failed=%s blocked_failed=%s "
            "pending_outbox=%s failed_outbox=%s",
            health.delivered,
            health.attempted,
            health.failed,
            health.blocked_failed,
            health.pending_outbox,
            health.failed_outbox,
        )
    logger.info(
        "Telegram delivery worker finished: %s notifications delivered "
        "(pending_outbox=%s failed_outbox=%s)",
        health.delivered,
        health.pending_outbox,
        health.failed_outbox,
    )
