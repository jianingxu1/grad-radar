"""Lever public job board reader."""

from typing import Any
from urllib.parse import quote

import httpx

from app.sources.providers.base import BoardJob, require_text, response_json


def lever_board_url(board_name: str) -> str:
    return f"https://jobs.lever.co/{quote(board_name, safe='-_.')}"


def fetch_lever(client: httpx.Client, board_name: str) -> list[BoardJob]:
    encoded = quote(board_name, safe="-_.")
    url = f"https://api.lever.co/v0/postings/{encoded}"
    jobs: list[BoardJob] = []
    for skip in range(0, 10000, 100):
        response = client.get(url, params={"mode": "json", "skip": skip, "limit": 100})
        batch = parse_lever(response_json(response))
        jobs.extend(batch)
        if len(batch) < 100:
            return jobs
    raise ValueError("Lever board exceeds pagination limit")


def parse_lever(payload: Any) -> list[BoardJob]:
    if not isinstance(payload, list):
        raise ValueError("Lever response must be a list")
    jobs: list[BoardJob] = []
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("Lever posting must be an object")
        categories = row.get("categories") or {}
        if not isinstance(categories, dict):
            raise ValueError("Lever categories must be an object")
        jobs.append(
            BoardJob(
                posting_id=require_text(row, "id"),
                title=require_text(row, "text"),
                location=require_text(categories, "location"),
                apply_url=require_text(row, "applyUrl"),
                description=str(row.get("descriptionPlain") or ""),
                department=str(categories.get("team") or categories.get("department") or ""),
                employment_type=str(categories.get("commitment") or ""),
                listed_at=None,
                country=row.get("country"),
            )
        )
    return jobs
