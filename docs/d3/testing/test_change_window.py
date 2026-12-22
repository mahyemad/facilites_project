"""Testing-course unit checks for the after-hours edit and cancellation window."""
from datetime import datetime, timezone

import pytest

from after_hours import can_change_request


@pytest.mark.parametrize(("status", "utc_time", "expected"), [
    ("Approved", "2026-12-22T15:59:59", True),
    ("Approved", "2026-12-22T16:00:00", False),
    ("Approved", "2026-12-22T16:00:01", False),
    ("Cancelled", "2026-12-22T15:59:59", False),
])
def test_change_window(status, utc_time, expected):
    # In December, 18:00 on campus in Cairo is 16:00 UTC.
    request = {"status": status, "stay_date": "2026-12-22", "start_time": "18:00"}
    now = datetime.fromisoformat(utc_time).replace(tzinfo=timezone.utc)
    assert can_change_request(request, now) is expected
