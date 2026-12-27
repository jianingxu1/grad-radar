from datetime import datetime

from pydantic import BaseModel, Field

from app.jobs.categories import DEFAULT_NOTIFICATION_CATEGORIES, JobCategory


class NotificationSettingsResponse(BaseModel):
    status: str
    expires_at: datetime | None = None
    subscribed_categories: list[JobCategory] = Field(
        default_factory=lambda: list(DEFAULT_NOTIFICATION_CATEGORIES)
    )


class UpdateNotificationSettingsRequest(BaseModel):
    subscribed_categories: list[JobCategory] = Field(min_length=1)


class TelegramLinkResponse(BaseModel):
    deep_link: str
    expires_at: datetime
