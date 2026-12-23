"""Oracle Recruiting Cloud public job board reader."""

import re
from typing import Any

import httpx

from app.sources.providers.base import (
    BoardJob,
    parse_iso_datetime,
    require_field,
    require_text,
)

OracleConfig = dict[str, str]


def validate_oracle_config(config: OracleConfig | None) -> OracleConfig:
    if not isinstance(config, dict):
        raise ValueError("Oracle requires host and site_number")
    host = config.get("host", "").strip().lower()
    site_number = config.get("site_number", "").strip()
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+oraclecloud\.com", host):
        raise ValueError("host must be an Oracle Cloud tenant hostname")
    if not re.fullmatch(r"CX(?:_\d+)?", site_number):
        raise ValueError("site_number must match CX or CX_<digits>")
    return {"host": host, "site_number": site_number}


def oracle_board_url(platform_config: OracleConfig | None) -> str:
    config = validate_oracle_config(platform_config)
    return f"https://{config['host']}/hcmUI/CandidateExperience/en/sites/{config['site_number']}"


def fetch_oracle(client: httpx.Client, config: OracleConfig) -> list[BoardJob]:
    endpoint = (
        f"https://{config['host']}/hcmRestApi/resources/11.13.18.05/recruitingCEJobRequisitions"
    )
    jobs: list[BoardJob] = []
    limit = 100
    offset = 0
    seen_ids: set[str] = set()
    while offset < 10000:
        finder = f"findReqs;siteNumber={config['site_number']},limit={limit},offset={offset}"
        response = client.get(
            endpoint,
            params={
                "onlyData": "true",
                "finder": finder,
                "expand": "requisitionList",
            },
        )
        response.raise_for_status()
        batch, total = parse_oracle(response.json(), config)
        batch_ids = {job.posting_id for job in batch}
        if len(batch_ids) != len(batch) or seen_ids.intersection(batch_ids):
            raise ValueError("Oracle pagination returned duplicate requisitions")
        jobs.extend(batch)
        seen_ids.update(batch_ids)
        if len(jobs) >= total:
            if len(jobs) != total:
                raise ValueError("Oracle returned more jobs than TotalJobsCount")
            return jobs
        if not batch:
            raise ValueError("Oracle pagination ended before TotalJobsCount")
        offset += len(batch)
    raise ValueError("Oracle board exceeds pagination limit")


def parse_oracle(payload: Any, config: OracleConfig) -> tuple[list[BoardJob], int]:
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        pages = payload["items"]
        if len(pages) != 1 or not isinstance(pages[0], dict):
            raise ValueError("Oracle response must contain one requisition search result")
        payload = pages[0]
    if not isinstance(payload, dict) or not isinstance(payload.get("requisitionList"), list):
        raise ValueError("Oracle response must contain requisitionList")
    total = payload.get("TotalJobsCount")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise ValueError("Oracle response must contain a valid TotalJobsCount")
    rows = payload["requisitionList"]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Oracle requisition must be an object")
    jobs: list[BoardJob] = []
    for row in rows:
        req_id = require_field(row, "Id")
        job_id = str(req_id)
        if not re.fullmatch(r"\d+", job_id):
            raise ValueError("Oracle requisition Id must be numeric")
        location = str(row.get("PrimaryLocation") or "")
        country = row.get("PrimaryLocationCountry")
        listed = parse_iso_datetime(row.get("PostedDate", row.get("PostingStartDate")))
        jobs.append(
            BoardJob(
                posting_id=job_id,
                title=require_text(row, "Title"),
                location=location,
                apply_url=f"https://{config['host']}/hcmUI/CandidateExperience/en/sites/{config['site_number']}/job/{job_id}",
                description=str(row.get("ShortDescriptionStr", row.get("ShortDescription")) or ""),
                department="",
                employment_type="",
                listed_at=listed,
                country=str(country) if country else None,
            )
        )
    return jobs, total
