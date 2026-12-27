import json
from collections import Counter
from pathlib import Path

from app.sources.filters import DEFAULT_FILTER, matches_board_filter
from app.sources.providers import parse_ashby, parse_greenhouse, parse_lever
from app.sources.seed_boards import RETIRED_SEED_BOARDS, SEED_BOARDS

FIXTURES = Path(__file__).parents[1] / "fixtures"


def test_seed_boards_are_distinct_and_cover_all_five_platforms() -> None:
    names = {board.name for board in SEED_BOARDS}
    assert len(SEED_BOARDS) == len(names) == 285
    assert names.isdisjoint(RETIRED_SEED_BOARDS)
    assert Counter(board.platform for board in SEED_BOARDS) == {
        "greenhouse": 135,
        "ashby": 103,
        "lever": 25,
        "oracle": 8,
        "smartrecruiters": 14,
    }
    assert {("LinkedIn3", "LinkedIn"), ("ServiceNow", "ServiceNow"), ("Wise", "Wise")}.issubset(
        {
            (board.board_name, board.company_name)
            for board in SEED_BOARDS
            if board.platform == "smartrecruiters"
        }
    )


def test_saved_public_board_responses_have_expected_shapes() -> None:
    greenhouse = parse_greenhouse(json.loads((FIXTURES / "greenhouse_board.json").read_text()))
    ashby = parse_ashby(json.loads((FIXTURES / "ashby_board.json").read_text()))
    lever = parse_lever(json.loads((FIXTURES / "lever_board.json").read_text()))
    assert len(greenhouse) == len(ashby) == len(lever) == 1
    assert matches_board_filter(greenhouse[0], DEFAULT_FILTER)
    assert matches_board_filter(lever[0], DEFAULT_FILTER)
    assert ashby[0].apply_url.startswith("https://jobs.ashbyhq.com/openai/")
