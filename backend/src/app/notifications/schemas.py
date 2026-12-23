from datetime import datetime

from pydantic import BaseModel


class NotificationSettingsResponse(BaseModel):
    status: str
    expires_at: datetime | None = None


class TelegramLinkResponse(BaseModel):
    deep_link: str
    expires_at: datetime
