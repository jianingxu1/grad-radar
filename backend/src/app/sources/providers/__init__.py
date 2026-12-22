"""Public ATS board readers. Fetching and filtering are separate steps."""

from collections.abc import Callable

import httpx

from app.sources.providers.ashby import ashby_board_url, fetch_ashby, parse_ashby
from app.sources.providers.base import BoardJob, Platform
from app.sources.providers.greenhouse import (
    fetch_greenhouse,
    greenhouse_board_url,
    parse_greenhouse,
)
from app.sources.providers.lever import fetch_lever, lever_board_url, parse_lever
from app.sources.providers.oracle import (
    OracleConfig,
    fetch_oracle,
    oracle_board_url,
    parse_oracle,
    validate_oracle_config,
)
from app.sources.providers.smartrecruiters import (
    fetch_smartrecruiters,
    parse_smartrecruiters_detail,
    smartrecruiters_board_url,
)

__all__ = [
    "BoardJob",
    "OracleConfig",
    "Platform",
    "board_url",
    "fetch_board",
    "fetch_oracle",
    "parse_ashby",
    "parse_greenhouse",
    "parse_lever",
    "parse_oracle",
    "parse_smartrecruiters_detail",
    "validate_oracle_config",
]


def board_url(
    platform: Platform, board_name: str, platform_config: OracleConfig | None = None
) -> str:
    if platform == "oracle":
        return oracle_board_url(platform_config)
    if platform == "greenhouse":
        return greenhouse_board_url(board_name)
    if platform == "ashby":
        return ashby_board_url(board_name)
    if platform == "smartrecruiters":
        return smartrecruiters_board_url(board_name)
    return lever_board_url(board_name)


def fetch_board(
    client: httpx.Client,
    platform: Platform,
    board_name: str,
    platform_config: OracleConfig | None = None,
    listing_title_filter: Callable[[str | None], bool] | None = None,
) -> list[BoardJob]:
    if platform == "oracle":
        config = validate_oracle_config(platform_config)
        return fetch_oracle(client, config)
    if platform == "greenhouse":
        return fetch_greenhouse(client, board_name)
    if platform == "ashby":
        return fetch_ashby(client, board_name)
    if platform == "smartrecruiters":
        return fetch_smartrecruiters(client, board_name, listing_title_filter)
    return fetch_lever(client, board_name)
