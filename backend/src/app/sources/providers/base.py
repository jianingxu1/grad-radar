"""Shared types and JSON parsing helpers for ATS board providers."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import httpx

Platform = Literal["greenhouse", "ashby", "lever", "oracle", "smartrecruiters"]


@dataclass(frozen=True)
class BoardJob:
    posting_id: str
    title: str
    location: str
    apply_url: str
    description: str
    department: str
    employment_type: str
    listed_at: datetime | None
    country: str | None = None
    source_position: int | None = None


def response_json(response: httpx.Response) -> Any:
    response.raise_for_status()
    return response.json()


def extract_rows(payload: Any, key: str) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise ValueError(f"board response must contain {key} list")
    if not all(isinstance(row, dict) for row in payload[key]):
        raise ValueError("board posting must be an object")
    return payload[key]


def require_field(row: dict[str, Any], key: str) -> Any:
    value = row.get(key)
    if value is None:
        raise ValueError(f"missing {key}")
    return value


def require_dict(row: dict[str, Any], key: str) -> dict[str, Any]:
    value = require_field(row, key)
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object")
    return value


def require_text(row: dict[str, Any], key: str) -> str:
    value = require_field(row, key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be nonempty text")
    return value


def parse_iso_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if not isinstance(value, str):
        raise ValueError("publishedAt must be an ISO timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
