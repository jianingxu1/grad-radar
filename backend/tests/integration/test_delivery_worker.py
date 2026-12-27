"""Worker exclusivity uses independent, committed PostgreSQL connections."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, delete, text
from sqlalchemy.orm import sessionmaker

from app.core.db_models import (
    JobPosting,
    NotificationDelivery,
    NotificationOutbox,
    TelegramConnection,
)
from app.notifications.service import deliver_pending
from app.notifications.telegram import TelegramClient, TelegramDelivery


@pytest.fixture
def queued_notification(integration_engine: Engine) -> Iterator[UUID]:
    now = datetime.now(UTC)
    user_id, job_id, connection_id, outbox_id = (uuid4() for _ in range(4))
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    with factory.begin() as session:
        session.execute(text("insert into auth.users (id) values (:id)"), {"id": user_id})
        session.add(
            JobPosting(
                id=job_id,
                application_key=str(job_id),
                company_name="Company",
                title="Software Engineer",
                apply_url="https://jobs.example.com/apply",
                location="USA",
                first_seen_at=now,
                listed_at=now,
            )
        )
        session.add(
            TelegramConnection(
                id=connection_id,
                user_id=user_id,
                telegram_user_id=202,
                telegram_chat_id=202,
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
    try:
        yield outbox_id
    finally:
        with factory.begin() as session:
            session.execute(
                delete(NotificationDelivery).where(
                    NotificationDelivery.notification_outbox_id == outbox_id
                )
            )
            session.execute(delete(NotificationOutbox).where(NotificationOutbox.id == outbox_id))
            session.execute(
                delete(TelegramConnection).where(TelegramConnection.id == connection_id)
            )
            session.execute(delete(JobPosting).where(JobPosting.id == job_id))
            session.execute(text("delete from auth.users where id = :id"), {"id": user_id})


@pytest.mark.parametrize("fail_first", [False, True])
def test_only_one_delivery_pass_runs_and_lock_releases_after_transaction(
    integration_engine: Engine,
    queued_notification: UUID,
    fail_first: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    now = datetime.now(UTC)
    sent = []

    class CompetingTelegram:
        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            pytest.fail("Competing worker must not send a message")

    class FirstTelegram:
        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            # This is a second physical connection while the first worker is in its HTTP call.
            with factory.begin() as competitor, caplog.at_level("INFO"):
                assert (
                    deliver_pending(competitor, cast(TelegramClient, CompetingTelegram()), now) == 0
                )
            assert "worker_already_running" in caplog.text
            sent.append(message)
            if fail_first:
                raise RuntimeError("worker crashed during send")
            return TelegramDelivery(True, message_id=42)

    def first_pass() -> None:
        with factory.begin() as session:
            assert deliver_pending(session, cast(TelegramClient, FirstTelegram()), now) == 1

    if fail_first:
        with pytest.raises(RuntimeError, match="worker crashed"):
            first_pass()
    else:
        first_pass()
    assert len(sent) == 1

    class NextTelegram:
        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            sent.append(message)
            return TelegramDelivery(True, message_id=43)

    caplog.clear()
    with factory.begin() as session, caplog.at_level("INFO"):
        assert deliver_pending(session, cast(TelegramClient, NextTelegram()), now) == int(
            fail_first
        )
    assert "worker_already_running" not in caplog.text
    assert "notifications.delivery.started" in caplog.text
    assert len(sent) == (2 if fail_first else 1)
    with factory() as session:
        outbox = session.get(NotificationOutbox, queued_notification)
        assert outbox is not None
        assert outbox.status == "delivered"


def test_for_update_of_outbox_does_not_lock_connections_or_jobs(
    integration_engine: Engine,
    queued_notification: UUID,
) -> None:
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    now = datetime.now(UTC)

    class LockingCheckTelegram:
        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            # While deliver_pending holds its transaction open, another session must be able
            # to lock both telegram_connections and job_postings with NOWAIT.
            with factory.begin() as other:
                conn_id = other.execute(
                    text("select id from public.telegram_connections for update nowait")
                ).scalar_one()
                job_id = other.execute(
                    text("select id from public.job_postings for update nowait")
                ).scalar_one()
                assert conn_id is not None
                assert job_id is not None
            return TelegramDelivery(True, message_id=77)

    with factory.begin() as session:
        assert deliver_pending(session, cast(TelegramClient, LockingCheckTelegram()), now) == 1


def test_requeue_failed_notifications_resets_only_active_connections(
    integration_engine: Engine,
) -> None:
    from app.notifications.service import requeue_failed_notifications

    now = datetime.now(UTC)
    later = now + timedelta(hours=1)
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    user_ids = [uuid4() for _ in range(3)]
    job_ids = [uuid4() for _ in range(4)]
    conn_ids = [uuid4() for _ in range(3)]
    outbox_ids = [uuid4() for _ in range(4)]
    try:
        with factory.begin() as session:
            for uid in user_ids:
                session.execute(text("insert into auth.users (id) values (:id)"), {"id": uid})
            for jid in job_ids:
                session.add(
                    JobPosting(
                        id=jid,
                        application_key=str(jid),
                        company_name="Co",
                        title="SWE",
                        apply_url=f"https://jobs.example.com/{jid}",
                        location="USA",
                        first_seen_at=now,
                        listed_at=now,
                    )
                )
            for idx, (cid, uid, status) in enumerate(
                zip(conn_ids, user_ids, ("active", "blocked", "disabled"), strict=True)
            ):
                session.add(
                    TelegramConnection(
                        id=cid,
                        user_id=uid,
                        telegram_user_id=1000 + idx,
                        telegram_chat_id=1000 + idx,
                        status=status,
                        created_at=now,
                        activated_at=now,
                        updated_at=now,
                    )
                )
            session.flush()
            # 0: active + failed (should requeue)
            # 1: active + delivered (must stay delivered)
            # 2: blocked + failed (must stay failed)
            # 3: disabled + failed (must stay failed)
            specs = [
                (outbox_ids[0], job_ids[0], conn_ids[0], "failed", 8, "HTTP 502"),
                (outbox_ids[1], job_ids[1], conn_ids[0], "delivered", 0, None),
                (outbox_ids[2], job_ids[2], conn_ids[1], "failed", 1, "blocked"),
                (outbox_ids[3], job_ids[3], conn_ids[2], "failed", 1, "disabled"),
            ]
            for oid, jid, cid, status, attempts, err in specs:
                session.add(
                    NotificationOutbox(
                        id=oid,
                        job_posting_id=jid,
                        telegram_connection_id=cid,
                        ingestion_cycle_at=now,
                        status=status,
                        attempts=attempts,
                        next_attempt_at=now,
                        last_error=err,
                    )
                )

        with factory.begin() as session:
            assert requeue_failed_notifications(session, later) == 1

        with factory() as session:
            active_failed = session.get(NotificationOutbox, outbox_ids[0])
            active_delivered = session.get(NotificationOutbox, outbox_ids[1])
            blocked_failed = session.get(NotificationOutbox, outbox_ids[2])
            disabled_failed = session.get(NotificationOutbox, outbox_ids[3])
            assert active_failed is not None
            assert active_failed.status == "pending"
            assert active_failed.attempts == 0
            assert active_failed.next_attempt_at == later
            assert active_failed.last_error is None
            assert active_delivered is not None and active_delivered.status == "delivered"
            assert blocked_failed is not None and blocked_failed.status == "failed"
            assert disabled_failed is not None and disabled_failed.status == "failed"
    finally:
        with factory.begin() as session:
            session.execute(
                delete(NotificationDelivery).where(
                    NotificationDelivery.notification_outbox_id.in_(outbox_ids)
                )
            )
            session.execute(delete(NotificationOutbox).where(NotificationOutbox.id.in_(outbox_ids)))
            session.execute(delete(TelegramConnection).where(TelegramConnection.id.in_(conn_ids)))
            session.execute(delete(JobPosting).where(JobPosting.id.in_(job_ids)))
            for uid in user_ids:
                session.execute(text("delete from auth.users where id = :id"), {"id": uid})


def test_chunked_delivery_commits_incrementally_and_defers_failed_user_without_starving_others(
    integration_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import cli

    now = datetime.now(UTC)
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    user_ids = [uuid4(), uuid4()]
    # Ensure user A sorts before user B by telegram_connection_id.
    conn_a, conn_b = sorted([uuid4(), uuid4()])
    job_ids = [uuid4() for _ in range(4)]
    outbox_ids = [uuid4() for _ in range(4)]

    class FakeTelegram:
        def __init__(self, _token: str) -> None:
            self.calls: list[str] = []

        def __enter__(self) -> "FakeTelegram":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            self.calls.append(chat_id)
            if chat_id == "3001":
                return TelegramDelivery(False, error="Telegram returned HTTP 500", status_code=500)
            return TelegramDelivery(True, message_id=900)

    created_clients: list[FakeTelegram] = []

    def client_factory(token: str) -> FakeTelegram:
        client = FakeTelegram(token)
        created_clients.append(client)
        return client

    monkeypatch.setattr(cli, "TelegramClient", client_factory)
    monkeypatch.setattr("app.notifications.service.time.sleep", lambda _: None)

    try:
        with factory.begin() as session:
            for uid in user_ids:
                session.execute(text("insert into auth.users (id) values (:id)"), {"id": uid})
            for jid in job_ids:
                session.add(
                    JobPosting(
                        id=jid,
                        application_key=str(jid),
                        company_name="Co",
                        title="SWE",
                        apply_url=f"https://jobs.example.com/{jid}",
                        location="USA",
                        first_seen_at=now,
                        listed_at=now,
                    )
                )
            session.add_all(
                [
                    TelegramConnection(
                        id=conn_a,
                        user_id=user_ids[0],
                        telegram_user_id=3001,
                        telegram_chat_id=3001,
                        status="active",
                        created_at=now,
                        activated_at=now,
                        updated_at=now,
                    ),
                    TelegramConnection(
                        id=conn_b,
                        user_id=user_ids[1],
                        telegram_user_id=3002,
                        telegram_chat_id=3002,
                        status="active",
                        created_at=now,
                        activated_at=now,
                        updated_at=now,
                    ),
                ]
            )
            session.flush()
            # 3 pending rows for conn_a (exceeds batch_size=2) + 1 pending row for conn_b.
            for idx, cid in enumerate((conn_a, conn_a, conn_a, conn_b)):
                session.add(
                    NotificationOutbox(
                        id=outbox_ids[idx],
                        job_posting_id=job_ids[idx],
                        telegram_connection_id=cid,
                        ingestion_cycle_at=now - timedelta(seconds=10 - idx),
                        status="pending",
                        attempts=0,
                        next_attempt_at=now - timedelta(seconds=10),
                    )
                )

        health = cli.run_notification_delivery(factory, "token", batch_size=2)

        assert health.delivered == 1
        assert health.is_systemic_failure is False
        assert created_clients[0].calls == ["3001", "3002"]
        with factory() as session:
            a_rows = [session.get(NotificationOutbox, oid) for oid in outbox_ids[:3]]
            b_row = session.get(NotificationOutbox, outbox_ids[3])
            assert all(r is not None and r.status == "pending" for r in a_rows)
            # First two rows were attempted once; third was deferred without incrementing attempts.
            assert [r.attempts for r in a_rows if r is not None] == [1, 1, 0]
            assert all(r.next_attempt_at > now for r in a_rows if r is not None)
            assert b_row is not None and b_row.status == "delivered"
    finally:
        with factory.begin() as session:
            session.execute(
                delete(NotificationDelivery).where(
                    NotificationDelivery.notification_outbox_id.in_(outbox_ids)
                )
            )
            session.execute(delete(NotificationOutbox).where(NotificationOutbox.id.in_(outbox_ids)))
            session.execute(
                delete(TelegramConnection).where(TelegramConnection.id.in_([conn_a, conn_b]))
            )
            session.execute(delete(JobPosting).where(JobPosting.id.in_(job_ids)))
            for uid in user_ids:
                session.execute(text("delete from auth.users where id = :id"), {"id": uid})


def test_chunked_delivery_preserves_committed_chunks_when_later_chunk_crashes(
    integration_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import cli

    now = datetime.now(UTC)
    factory = sessionmaker(bind=integration_engine, expire_on_commit=False)
    user_ids = [uuid4() for _ in range(3)]
    conn_ids = sorted([uuid4() for _ in range(3)])
    job_ids = [uuid4() for _ in range(3)]
    outbox_ids = [uuid4() for _ in range(3)]

    class CrashingTelegram:
        def __init__(self, _token: str) -> None:
            pass

        def __enter__(self) -> "CrashingTelegram":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def send_message(self, message: str, *, chat_id: str) -> TelegramDelivery:
            if chat_id == "4002":
                raise RuntimeError("worker crashed in chunk 2")
            return TelegramDelivery(True, message_id=901)

    monkeypatch.setattr(cli, "TelegramClient", CrashingTelegram)
    monkeypatch.setattr("app.notifications.service.time.sleep", lambda _: None)

    try:
        with factory.begin() as session:
            for uid in user_ids:
                session.execute(text("insert into auth.users (id) values (:id)"), {"id": uid})
            for idx, (uid, cid, jid) in enumerate(zip(user_ids, conn_ids, job_ids, strict=True)):
                session.add(
                    JobPosting(
                        id=jid,
                        application_key=str(jid),
                        company_name=f"Co{idx}",
                        title="SWE",
                        apply_url=f"https://jobs.example.com/{jid}",
                        location="USA",
                        first_seen_at=now,
                        listed_at=now,
                    )
                )
                session.add(
                    TelegramConnection(
                        id=cid,
                        user_id=uid,
                        telegram_user_id=4000 + idx,
                        telegram_chat_id=4000 + idx,
                        status="active",
                        created_at=now,
                        activated_at=now,
                        updated_at=now,
                    )
                )
            session.flush()
            for cid, jid, oid in zip(conn_ids, job_ids, outbox_ids, strict=True):
                session.add(
                    NotificationOutbox(
                        id=oid,
                        job_posting_id=jid,
                        telegram_connection_id=cid,
                        ingestion_cycle_at=now,
                        status="pending",
                        attempts=0,
                        next_attempt_at=now,
                    )
                )

        with pytest.raises(RuntimeError, match="worker crashed in chunk 2"):
            cli.run_notification_delivery(factory, "token", batch_size=2)

        # Chunk 1 (first two users) must already be committed as delivered.
        with factory() as session:
            statuses = [
                row.status
                for row in (session.get(NotificationOutbox, oid) for oid in outbox_ids)
                if row is not None
            ]
            assert statuses == ["delivered", "delivered", "pending"]
    finally:
        with factory.begin() as session:
            session.execute(
                delete(NotificationDelivery).where(
                    NotificationDelivery.notification_outbox_id.in_(outbox_ids)
                )
            )
            session.execute(delete(NotificationOutbox).where(NotificationOutbox.id.in_(outbox_ids)))
            session.execute(delete(TelegramConnection).where(TelegramConnection.id.in_(conn_ids)))
            session.execute(delete(JobPosting).where(JobPosting.id.in_(job_ids)))
            for uid in user_ids:
                session.execute(text("delete from auth.users where id = :id"), {"id": uid})
