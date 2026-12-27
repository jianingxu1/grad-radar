"""End-to-end delivery CLI health and exit-code checks against PostgreSQL."""

import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
import respx
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app import cli
from app.core.db_models import (
    JobPosting,
    NotificationDelivery,
    NotificationOutbox,
    TelegramConnection,
)
from app.notifications.service import DELIVERY_LOCK_KEY


def _enqueue_for_chat(
    session: Session,
    *,
    now: datetime,
    chat_id: int,
) -> UUID:
    user_id, job_id, connection_id, outbox_id = (uuid4() for _ in range(4))
    session.execute(text("insert into auth.users (id) values (:id)"), {"id": user_id})
    session.add(
        JobPosting(
            id=job_id,
            application_key=str(job_id),
            company_name="Acme",
            title="New Grad SWE",
            apply_url="https://jobs.example.com/apply",
            location="Remote",
            first_seen_at=now,
            listed_at=now,
        )
    )
    session.add(
        TelegramConnection(
            id=connection_id,
            user_id=user_id,
            telegram_user_id=chat_id,
            telegram_chat_id=chat_id,
            status="active",
            created_at=now,
            activated_at=now,
            updated_at=now,
        )
    )
    session.flush()
    session.add(
        NotificationOutbox(
            id=outbox_id,
            job_posting_id=job_id,
            telegram_connection_id=connection_id,
            ingestion_cycle_at=now,
            status="pending",
            attempts=0,
            next_attempt_at=now,
        )
    )
    return outbox_id


def _patch_cli_delivery(
    monkeypatch: pytest.MonkeyPatch,
    factory: sessionmaker[Session],
    *,
    token: str = "12345:test-token",
) -> None:
    settings = SimpleNamespace(log_level="INFO", telegram_bot_token=token)
    # Prevent cli.main() from disposing the shared testcontainer engine.
    factory_wrapper = SimpleNamespace(
        begin=factory.begin,
        kw={"bind": SimpleNamespace(dispose=lambda: None)},
    )
    monkeypatch.setattr("sys.argv", ["gradradar", "deliver-notifications"])
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "create_session_factory", lambda _: factory_wrapper)
    monkeypatch.setattr(cli, "configure_logging", lambda _: None)


def test_deliver_notifications_exits_nonzero_on_401_unauthorized(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR)
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        outbox_id = _enqueue_for_chat(session, now=now, chat_id=10001)

    _patch_cli_delivery(monkeypatch, session_factory)

    with respx.mock:
        respx.post("https://api.telegram.org/bot12345:test-token/sendMessage").mock(
            return_value=httpx.Response(
                401,
                json={"ok": False, "error_code": 401, "description": "Unauthorized"},
            )
        )
        with pytest.raises(SystemExit) as exc_info:
            cli.main()

    assert exc_info.value.code == 1
    assert "pending_outbox=" in caplog.text
    assert "failed_outbox=" in caplog.text
    assert "12345:test-token" not in caplog.text

    with session_factory() as session:
        deliveries = session.scalars(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_outbox_id == outbox_id
            )
        ).all()
        assert len(deliveries) == 1
        assert deliveries[0].success is False
        assert deliveries[0].error == "Unauthorized"


def test_deliver_notifications_exits_nonzero_on_total_network_outage(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR)
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        outbox_id = _enqueue_for_chat(session, now=now, chat_id=10002)

    _patch_cli_delivery(monkeypatch, session_factory)

    with respx.mock:
        respx.post("https://api.telegram.org/bot12345:test-token/sendMessage").mock(
            side_effect=httpx.ConnectError("DNS lookup failed for bot 12345:test-token")
        )
        with pytest.raises(SystemExit) as exc_info:
            cli.main()

    assert exc_info.value.code == 1
    assert "12345:test-token" not in caplog.text

    with session_factory() as session:
        delivery = session.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_outbox_id == outbox_id
            )
        )
        assert delivery is not None
        assert delivery.success is False
        assert delivery.error is not None
        assert "ConnectError" in delivery.error
        assert "12345:test-token" not in delivery.error


def test_deliver_notifications_exits_zero_when_one_user_blocked_and_another_succeeds(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        _enqueue_for_chat(session, now=now, chat_id=10003)
        _enqueue_for_chat(session, now=now, chat_id=10004)

    _patch_cli_delivery(monkeypatch, session_factory)

    def handle_send(request: httpx.Request) -> httpx.Response:
        if b'"10003"' in request.content:
            return httpx.Response(
                403,
                json={"ok": False, "description": "Forbidden: bot was blocked by the user"},
            )
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 99}})

    with respx.mock:
        respx.post("https://api.telegram.org/bot12345:test-token/sendMessage").mock(
            side_effect=handle_send
        )
        cli.main()


def test_deliver_notifications_exits_zero_when_only_due_user_blocked_bot(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        _enqueue_for_chat(session, now=now, chat_id=10005)

    _patch_cli_delivery(monkeypatch, session_factory)

    with respx.mock:
        respx.post("https://api.telegram.org/bot12345:test-token/sendMessage").mock(
            return_value=httpx.Response(
                403,
                json={"ok": False, "description": "Forbidden: bot was blocked by the user"},
            )
        )
        cli.main()


def test_deliver_notifications_exits_zero_when_no_pending_notifications(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_cli_delivery(monkeypatch, session_factory)
    cli.main()


def test_deliver_notifications_exits_zero_when_advisory_lock_is_held(
    integration_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    _patch_cli_delivery(monkeypatch, factory)

    with integration_engine.begin() as lock_holder:
        acquired = lock_holder.execute(
            text("SELECT pg_try_advisory_xact_lock(:key)"),
            {"key": DELIVERY_LOCK_KEY},
        ).scalar()
        assert acquired is True
        cli.main()
