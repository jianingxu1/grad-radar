from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.jobs.categories import DEFAULT_NOTIFICATION_CATEGORIES, JobCategory
from app.sources.registry import SourceName


class NotificationSettingsResponse(BaseModel):
    status: str
    expires_at: datetime | None = None
    subscribed_categories: list[JobCategory] = Field(
        default_factory=lambda: list(DEFAULT_NOTIFICATION_CATEGORIES)
    )
    subscribed_sources: list[SourceName] | None = None


class UpdateNotificationSettingsRequest(BaseModel):
    subscribed_categories: list[JobCategory] = Field(min_length=1)
    subscribed_sources: list[SourceName] | None = None

    @field_validator("subscribed_sources")
    @classmethod
    def require_non_empty_sources_when_provided(
        cls, value: list[SourceName] | None
    ) -> list[SourceName] | None:
        if value is not None and len(value) == 0:
            raise ValueError("subscribed_sources must be null (all sources) or contain at least 1")
        return value


class TelegramLinkResponse(BaseModel):
    deep_link: str
    expires_at: datetime
