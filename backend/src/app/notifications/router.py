import logging
from datetime import UTC, datetime
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import get_current_user
from app.core.database import make_get_session
from app.core.db_models import TelegramConnection
from app.core.settings import get_settings
from app.notifications.schemas import (
    NotificationSettingsResponse,
    TelegramLinkResponse,
    UpdateNotificationSettingsRequest,
)
from app.notifications.service import (
    connection_state,
    consume_start,
    create_link_intent,
    disable_connection,
    get_notification_preferences,
    set_notification_preferences,
)
from app.notifications.telegram import TelegramClient

logger = logging.getLogger(__name__)


def create_router(session_factory: sessionmaker[Session] | None = None) -> APIRouter:
    router = APIRouter()
    get_session = make_get_session(session_factory)

    @router.get("/v1/me/notification-settings", response_model=NotificationSettingsResponse)
    def notification_settings(
        user_id: Annotated[str, Depends(get_current_user)],
        session: Annotated[Session, Depends(get_session)],
    ) -> NotificationSettingsResponse:
        uid = UUID(user_id)
        state, expires_at = connection_state(session, uid, datetime.now(UTC))
        subscribed_categories, subscribed_sources = get_notification_preferences(session, uid)
        return NotificationSettingsResponse(
            status=state,
            expires_at=expires_at,
            subscribed_categories=subscribed_categories,
            subscribed_sources=subscribed_sources,
        )

    @router.patch("/v1/me/notification-settings", response_model=NotificationSettingsResponse)
    def update_notification_settings(
        payload: UpdateNotificationSettingsRequest,
        user_id: Annotated[str, Depends(get_current_user)],
        session: Annotated[Session, Depends(get_session)],
    ) -> NotificationSettingsResponse:
        uid = UUID(user_id)
        now = datetime.now(UTC)
        with session.begin():
            if "subscribed_sources" in payload.model_fields_set:
                next_sources = payload.subscribed_sources
            else:
                _, next_sources = get_notification_preferences(session, uid)
            subscribed_categories, subscribed_sources = set_notification_preferences(
                session, uid, payload.subscribed_categories, next_sources, now
            )
            state, expires_at = connection_state(session, uid, now)
        logger.info(
            "api.notification_settings.updated categories=%s sources=%s",
            ",".join(category.value for category in subscribed_categories),
            "all"
            if subscribed_sources is None
            else ",".join(source.value for source in subscribed_sources),
        )
        return NotificationSettingsResponse(
            status=state,
            expires_at=expires_at,
            subscribed_categories=subscribed_categories,
            subscribed_sources=subscribed_sources,
        )

    @router.post("/v1/me/telegram/link", response_model=TelegramLinkResponse)
    def create_telegram_link(
        user_id: Annotated[str, Depends(get_current_user)],
        session: Annotated[Session, Depends(get_session)],
    ) -> TelegramLinkResponse:
        settings = get_settings()
        if not settings.telegram_bot_username:
            logger.error("api.telegram.link.failed reason=bot_username_not_configured")
            raise HTTPException(status_code=503, detail="Telegram connection is unavailable")
        now = datetime.now(UTC)
        with session.begin():
            token, expires_at = create_link_intent(session, UUID(user_id), now)
        logger.info("api.telegram.link.created expires_at=%s", expires_at.isoformat())
        return TelegramLinkResponse(
            deep_link=f"https://t.me/{settings.telegram_bot_username}?start={token}",
            expires_at=expires_at,
        )

    @router.delete("/v1/me/telegram", status_code=204)
    def disconnect_telegram(
        user_id: Annotated[str, Depends(get_current_user)],
        session: Annotated[Session, Depends(get_session)],
    ) -> None:
        with session.begin():
            disconnected = disable_connection(session, UUID(user_id), datetime.now(UTC))
        logger.info("api.telegram.disconnected existed=%s", disconnected)

    @router.post("/v1/integrations/telegram/webhook", status_code=200)
    def telegram_webhook(
        update: dict[object, object],
        session: Annotated[Session, Depends(get_session)],
        secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
    ) -> dict[str, bool]:
        settings = get_settings()
        if (
            not settings.telegram_webhook_secret
            or not secret
            or not compare_digest(secret, settings.telegram_webhook_secret)
        ):
            logger.warning("api.telegram.webhook.rejected reason=invalid_secret")
            raise HTTPException(status_code=403, detail="invalid webhook secret")
        message = update.get("message")
        if not isinstance(message, dict):
            logger.info("api.telegram.webhook.ignored reason=no_message")
            return {"ok": True}
        chat, sender, text = message.get("chat"), message.get("from"), message.get("text")
        if not isinstance(chat, dict) or not isinstance(sender, dict) or not isinstance(text, str):
            logger.info("api.telegram.webhook.ignored reason=invalid_message")
            return {"ok": True}
        if (
            chat.get("type") != "private"
            or type(chat.get("id")) is not int
            or type(sender.get("id")) is not int
        ):
            logger.info("api.telegram.webhook.ignored reason=non_private_message")
            return {"ok": True}
        reply: str | None = None
        now = datetime.now(UTC)
        with session.begin():
            if text.startswith("/start "):
                result = consume_start(
                    session, text.split(maxsplit=1)[1], sender["id"], chat["id"], now
                )
                reply = _telegram_start_reply(result)
                logger.info("api.telegram.webhook.start result=%s", result)
            elif text.startswith("/start"):
                reply = "Open GradRadar notification settings and use Connect Telegram first."
            elif text.startswith("/stop"):
                connection = session.scalar(
                    select(TelegramConnection).where(
                        TelegramConnection.telegram_chat_id == chat["id"]
                    )
                )
                if connection:
                    disable_connection(session, connection.user_id, now)
                reply = "Telegram alerts stopped. You can reconnect from GradRadar settings."
                logger.info("api.telegram.webhook.stop connection_found=%s", connection is not None)
            elif text.startswith("/help") or text.startswith("/settings"):
                reply = "Manage Telegram alerts at GradRadar notification settings."
        if reply and settings.telegram_bot_token:
            with TelegramClient(settings.telegram_bot_token) as telegram:
                outcome = telegram.send_message(reply, chat_id=str(chat["id"]))
            if outcome.success:
                logger.info(
                    "api.telegram.webhook.reply_succeeded message_id=%s", outcome.message_id
                )
            else:
                logger.error(
                    "api.telegram.webhook.reply_failed error=%s status_code=%s",
                    outcome.error,
                    outcome.status_code,
                )
        elif reply:
            logger.error("api.telegram.webhook.reply_failed reason=bot_token_not_configured")
        return {"ok": True}

    return router


def _telegram_start_reply(result: str) -> str:
    if result == "connected":
        return "Telegram alerts connected."
    if result == "already_connected":
        return "Telegram alerts are already connected."
    if result == "chat_conflict":
        return "This Telegram chat is already linked to another GradRadar account."
    if result == "telegram_user_conflict":
        return "This Telegram account is already linked to another GradRadar account."
    if result == "user_conflict":
        return "This GradRadar account is linked to a different Telegram account."
    if result == "invalid":
        return "That connection link is invalid. Create a new link on GradRadar."
    return "That connection link has expired or was already used. Create a new link on GradRadar."
