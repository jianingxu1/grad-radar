"""SmartRecruiters public job board reader."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any
from urllib.parse import quote

import httpx

from app.sources.providers.base import (
    BoardJob,
    extract_rows,
    parse_iso_datetime,
    require_text,
    response_json,
)


def smartrecruiters_board_url(board_name: str) -> str:
    return f"https://careers.smartrecruiters.com/{quote(board_name, safe='-_.')}"


def fetch_smartrecruiters(
    client: httpx.Client,
    board_name: str,
    listing_title_filter: Callable[[str | None], bool] | None = None,
) -> list[BoardJob]:
    encoded = quote(board_name, safe="-_.")
    url = f"https://api.smartrecruiters.com/v1/companies/{encoded}/postings"
    jobs: list[BoardJob] = []
    for offset in range(0, 100000, 100):
        payload = response_json(client.get(url, params={"limit": 100, "offset": offset}))
        rows = extract_rows(payload, "content")
        total_found = payload.get("totalFound")
        if not isinstance(total_found, int) or total_found < 0:
            raise ValueError("SmartRecruiters response must contain totalFound")
        for source_position, row in enumerate(rows, start=offset):
            posting_id = require_text(row, "id")
            title = row.get("name")
            if listing_title_filter is not None and not listing_title_filter(
                title if isinstance(title, str) else None
            ):
                continue
            details_url = (
                f"https://api.smartrecruiters.com/v1/companies/{encoded}/postings/"
                f"{quote(posting_id, safe='-_.')}"
            )
            jobs.append(
                replace(
                    parse_smartrecruiters_detail(response_json(client.get(details_url))),
                    source_position=source_position,
                )
            )
        if len(rows) < 100 or offset + len(rows) >= total_found:
            return jobs
    raise ValueError("SmartRecruiters board exceeds pagination limit")


def parse_smartrecruiters_detail(row: Any) -> BoardJob:
    if not isinstance(row, dict):
        raise ValueError("SmartRecruiters posting must be an object")
    location = row.get("location") or {}
    department = row.get("department") or {}
    employment = row.get("typeOfEmployment") or {}
    ad = row.get("jobAd") or {}
    sections = ad.get("sections") or {} if isinstance(ad, dict) else {}
    description_parts = (
        [
            section.get("text", "")
            for section in sections.values()
            if isinstance(section, dict) and isinstance(section.get("text"), str)
        ]
        if isinstance(sections, dict)
        else []
    )
    if (
        not isinstance(location, dict)
        or not isinstance(department, dict)
        or not isinstance(employment, dict)
    ):
        raise ValueError("SmartRecruiters location and classification fields must be objects")
    city_region = ", ".join(
        value for value in (location.get("city"), location.get("region")) if value
    )
    location_text = ", ".join(value for value in (city_region, location.get("country")) if value)
    return BoardJob(
        posting_id=require_text(row, "id"),
        title=require_text(row, "name"),
        location=location_text or ("Remote" if location.get("remote") else "Unknown"),
        apply_url=require_text(row, "applyUrl"),
        description="\n\n".join(description_parts),
        department=str(department.get("label") or ""),
        employment_type=str(employment.get("label") or ""),
        listed_at=parse_iso_datetime(row.get("releasedDate")),
        country=location.get("country"),
    )
