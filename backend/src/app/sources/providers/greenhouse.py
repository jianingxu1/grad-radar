"""Greenhouse public job board reader."""

from typing import Any
from urllib.parse import quote

import httpx

from app.sources.providers.base import (
    BoardJob,
    extract_rows,
    require_dict,
    require_field,
    require_text,
    response_json,
)


def greenhouse_board_url(board_name: str) -> str:
    return f"https://job-boards.greenhouse.io/{quote(board_name, safe='-_.')}"


def fetch_greenhouse(client: httpx.Client, board_name: str) -> list[BoardJob]:
    encoded = quote(board_name, safe="-_.")
    url = f"https://boards-api.greenhouse.io/v1/boards/{encoded}/jobs"
    return parse_greenhouse(response_json(client.get(url, params={"content": "true"})))


def parse_greenhouse(payload: Any) -> list[BoardJob]:
    rows = extract_rows(payload, "jobs")
    jobs: list[BoardJob] = []
    for row in rows:
        if row.get("internal_job_id") is None:
            continue
        jobs.append(
            BoardJob(
                posting_id=str(require_field(row, "id")),
                title=require_text(row, "title"),
                location=require_text(require_dict(row, "location"), "name"),
                apply_url=require_text(row, "absolute_url"),
                description=str(row.get("content") or ""),
                department=", ".join(
                    item.get("name", "")
                    for item in row.get("departments", [])
                    if isinstance(item, dict)
                ),
                employment_type="",
                listed_at=None,
            )
        )
    return jobs
