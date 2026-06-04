from datetime import datetime
from zoneinfo import ZoneInfo

from providers.mock_provider import _is_stale_timestamp, _parse_receipt_timestamp


def test_parse_bedrock_style_timestamp_with_manila_timezone() -> None:
    timestamp = _parse_receipt_timestamp("June 3, 2026 1:20 PM", "Asia/Manila")

    assert timestamp == datetime(2026, 6, 3, 13, 20, tzinfo=ZoneInfo("Asia/Manila"))


def test_today_date_only_timestamp_uses_current_local_time() -> None:
    timestamp = _parse_receipt_timestamp("2026-06-03", "Asia/Manila")

    assert timestamp.date().isoformat() == "2026-06-03"
    assert timestamp.tzinfo == ZoneInfo("Asia/Manila")


def test_unparseable_timestamp_is_stale() -> None:
    assert _is_stale_timestamp("not a date", max_age_hours=24, timezone_name="Asia/Manila")

