import logging

import pytest

from app.notifications.health import DeliveryRunHealth, log_delivery_health


@pytest.mark.parametrize(
    ("health", "expected"),
    [
        (DeliveryRunHealth(delivered=0), False),
        (DeliveryRunHealth(delivered=2, attempted=2, succeeded=2), False),
        (
            DeliveryRunHealth(
                delivered=1,
                attempted=2,
                succeeded=1,
                failed=1,
                blocked_failed=1,
                non_blocked_failed=0,
            ),
            False,
        ),
        (
            DeliveryRunHealth(
                delivered=0,
                attempted=1,
                succeeded=0,
                failed=1,
                blocked_failed=1,
                non_blocked_failed=0,
            ),
            False,
        ),
        (
            DeliveryRunHealth(
                delivered=1,
                attempted=2,
                succeeded=1,
                failed=1,
                non_blocked_failed=1,
            ),
            False,
        ),
        (
            DeliveryRunHealth(
                delivered=0,
                attempted=2,
                succeeded=0,
                failed=2,
                non_blocked_failed=2,
            ),
            True,
        ),
        (
            DeliveryRunHealth(
                delivered=0,
                attempted=2,
                succeeded=0,
                failed=2,
                blocked_failed=1,
                non_blocked_failed=1,
            ),
            True,
        ),
        (
            DeliveryRunHealth(
                delivered=1,
                attempted=2,
                succeeded=1,
                failed=1,
                non_blocked_failed=1,
                auth_error=True,
            ),
            True,
        ),
    ],
)
def test_delivery_run_health_systemic_failure_classification(
    health: DeliveryRunHealth, expected: bool
) -> None:
    assert health.is_systemic_failure is expected


def test_log_delivery_health_emits_error_on_systemic_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="app.notifications.health")
    health = DeliveryRunHealth(
        delivered=0,
        attempted=3,
        failed=3,
        non_blocked_failed=3,
        auth_error=True,
        pending_outbox=5,
        failed_outbox=2,
    )

    log_delivery_health(health)

    assert any(record.levelno == logging.ERROR for record in caplog.records)
    assert "pending_outbox=5" in caplog.text
    assert "failed_outbox=2" in caplog.text
    assert "auth_error=True" in caplog.text


def test_log_delivery_health_emits_warning_on_partial_failure_or_backlog(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="app.notifications.health")
    health = DeliveryRunHealth(
        delivered=2,
        attempted=3,
        succeeded=2,
        failed=1,
        blocked_failed=1,
        pending_outbox=4,
        failed_outbox=1,
    )

    log_delivery_health(health)

    assert any(record.levelno == logging.WARNING for record in caplog.records)
    assert any(record.levelno == logging.INFO for record in caplog.records)
    assert "pending_outbox=4" in caplog.text
    assert "failed_outbox=1" in caplog.text
