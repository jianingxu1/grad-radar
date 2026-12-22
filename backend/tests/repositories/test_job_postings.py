from datetime import UTC, datetime

from app.repositories.job_postings import _merged_listed_at


def test_merged_listed_at_keeps_earlier_timestamp_and_backfills_none() -> None:
    earlier = datetime(2026, 12, 8, 23, 32, tzinfo=UTC)
    later = datetime(2026, 12, 9, 2, 32, tzinfo=UTC)

    assert _merged_listed_at(None, later) == later
    assert _merged_listed_at(earlier, None) == earlier
    assert _merged_listed_at(None, None) is None
    assert _merged_listed_at(earlier, later) == earlier
    assert _merged_listed_at(later, earlier) == earlier
