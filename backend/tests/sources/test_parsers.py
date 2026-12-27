import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.sources.providers.github_markdown import SimplifyParser, SpeedyApplyParser, get_parser
from app.sources.registry import SourceName


def test_speedyapply_parser_maps_headers_and_posting_link() -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "speedyapply_new_grad.md"
    result = SpeedyApplyParser().parse(fixture.read_text(), datetime(2026, 1, 3, tzinfo=UTC))

    assert [posting.company_name for posting in result.postings] == [
        "Amazon",
        "Jane Street",
        "Replit",
    ]
    assert [posting.source_name for posting in result.postings] == [SourceName.SPEEDYAPPLY] * 3
    assert [posting.source_position for posting in result.postings] == [0, 1, 2]


def test_simplify_parser_selects_apply_link_and_us_row() -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "simplify_new_grad.md"
    result = SimplifyParser().parse(fixture.read_text(), datetime(2026, 1, 3, tzinfo=UTC))

    assert [posting.company_name for posting in result.postings] == ["Autostore", "Klaviyo"]
    assert result.postings[0].apply_url.startswith("https://autostore.wd3.myworkdayjobs.com")
    assert result.postings[1].apply_url.startswith("https://job-boards.greenhouse.io")
    assert result.ineligible == 1
    assert [posting.source_position for posting in result.postings] == [0, 1]


def test_parser_logs_ineligible_location(caplog: pytest.LogCaptureFixture) -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "simplify_new_grad.md"

    with caplog.at_level(logging.DEBUG, logger="app.sources.providers.github_markdown"):
        SimplifyParser().parse(fixture.read_text(), datetime(2026, 1, 3, tzinfo=UTC))

    assert "ingestion.posting.ineligible source=simplify" in caplog.text
    assert "location='Remote in Canada'" in caplog.text


def test_speedyapply_parser_excludes_phd_specific_roles() -> None:
    text = """## 2027 USA SWE New Graduate Positions
### FAANG+
| Company | Position | Location | Posting | Age |
| --- | --- | --- | --- | --- |
| Example | Software Engineer, Ph.D. New Grad | Seattle, WA | https://jobs.example.com/phd | 1d |
"""

    result = SpeedyApplyParser().parse(text, datetime(2026, 1, 3, tzinfo=UTC))

    assert result.postings == []
    assert result.ineligible == 1


@pytest.mark.parametrize(
    "text",
    [
        "## 2027 USA SWE New Graduate Positions",
        """## 2027 USA SWE New Graduate Positions
### FAANG+
| Company | Position | Location | Posting | Age |
| --- | --- | --- | --- | --- |
""",
    ],
)
def test_speedyapply_parser_rejects_empty_job_table(text: str) -> None:
    with pytest.raises(ValueError, match="no job rows"):
        SpeedyApplyParser().parse(text, datetime(2026, 1, 3, tzinfo=UTC))


def test_simplify_parser_rejects_empty_job_table() -> None:
    text = "## 💻 Software Engineering New Grad Roles\n<table><tr><th>Company</th></tr></table>"

    with pytest.raises(ValueError, match="no parseable job rows"):
        SimplifyParser().parse(text, datetime(2026, 1, 3, tzinfo=UTC))


def test_parser_registry_resolves_known_sources() -> None:
    assert isinstance(get_parser(SourceName.SIMPLIFY), SimplifyParser)
    assert isinstance(get_parser(SourceName.SIMPLIFY_AI), SimplifyParser)
    assert isinstance(get_parser(SourceName.SPEEDYAPPLY), SpeedyApplyParser)
    assert isinstance(get_parser(SourceName.SPEEDYAPPLY_AI), SpeedyApplyParser)


def test_simplify_ai_parser_reads_ds_ai_ml_section() -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "simplify_new_grad.md"
    result = get_parser(SourceName.SIMPLIFY_AI).parse(
        fixture.read_text(), datetime(2026, 1, 3, tzinfo=UTC)
    )

    assert [posting.company_name for posting in result.postings] == ["Snowflake", "Scale AI"]
    assert [posting.title for posting in result.postings] == [
        "Junior Data Engineer",
        "Machine Learning Engineer New Grad",
    ]
    assert [posting.source_name for posting in result.postings] == [SourceName.SIMPLIFY_AI] * 2


def test_speedyapply_ai_parser_reads_ai_new_grad_and_excludes_phd() -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "speedyapply_ai_new_grad.md"
    result = get_parser(SourceName.SPEEDYAPPLY_AI).parse(
        fixture.read_text(), datetime(2026, 1, 3, tzinfo=UTC)
    )

    assert [posting.company_name for posting in result.postings] == ["Amazon", "Scale AI"]
    assert [posting.title for posting in result.postings] == [
        "Data Engineer I",
        "Applied AI Engineer",
    ]
    assert [posting.source_name for posting in result.postings] == [SourceName.SPEEDYAPPLY_AI] * 2
    assert result.ineligible == 1


def test_parser_registry_rejects_unknown_source() -> None:
    with pytest.raises(ValueError, match="unsupported source parser"):
        get_parser("unknown")  # type: ignore[arg-type]
