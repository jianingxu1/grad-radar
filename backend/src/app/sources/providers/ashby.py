"""Ashby public job board reader."""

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


def ashby_board_url(board_name: str) -> str:
    return f"https://jobs.ashbyhq.com/{quote(board_name, safe='-_.')}"


def fetch_ashby(client: httpx.Client, board_name: str) -> list[BoardJob]:
    encoded = quote(board_name, safe="-_.")
    url = f"https://api.ashbyhq.com/posting-api/job-board/{encoded}"
    return parse_ashby(response_json(client.get(url)))


def parse_ashby(payload: Any) -> list[BoardJob]:
    rows = extract_rows(payload, "jobs")
    jobs: list[BoardJob] = []
    for row in rows:
        if row.get("isListed") is not True:
            continue
        address = row.get("address") or {}
        postal = address.get("postalAddress") or {} if isinstance(address, dict) else {}
        jobs.append(
            BoardJob(
                posting_id=require_text(row, "jobUrl").rstrip("/").split("/")[-1],
                title=require_text(row, "title"),
                location=require_text(row, "location"),
                apply_url=require_text(row, "applyUrl"),
                description=str(row.get("descriptionPlain") or ""),
                department=str(row.get("department") or ""),
                employment_type=str(row.get("employmentType") or ""),
                listed_at=parse_iso_datetime(row.get("publishedAt")),
                country=postal.get("addressCountry") if isinstance(postal, dict) else None,
            )
        )
    return jobs
