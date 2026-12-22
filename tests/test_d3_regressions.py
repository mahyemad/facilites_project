"""Deliverable 3 regression tests for internal pre-release defect fixes."""

from datetime import date, datetime, time, timezone

import pytest

import visitor_requests


CAIRO = timezone.utc


def test_visitor_submit_rejects_datetime_as_visit_date_with_value_error(tmp_path):
    """DEF-INT-01: passing a datetime for visit_date must raise ValueError, not TypeError."""
    store = tmp_path / "visitors.sqlite3"
    with pytest.raises(ValueError, match="visit_date"):
        visitor_requests.submit_visitor_request(
            store,
            student_id="student-a",
            submitted_at=datetime(2026, 12, 20, 10, 0, tzinfo=CAIRO),
            visitor_name="Synthetic Guest",
            visit_date=datetime(2026, 12, 22, 10, 0, tzinfo=CAIRO),
            expected_arrival_time=time(10, 0),
            expected_departure_time=time(12, 0),
            reason="Project meeting",
        )
    assert visitor_requests.list_student_visitor_requests(store, student_id="student-a") == []


@pytest.mark.parametrize(("arrival", "departure", "bad_field"), [
    (time(10, 0, tzinfo=CAIRO), time(12, 0), "expected_arrival_time"),
    (time(10, 0), time(12, 0, tzinfo=CAIRO), "expected_departure_time"),
])
def test_visitor_submit_rejects_tzaware_times_with_value_error(tmp_path, arrival, departure, bad_field):
    """DEF-INT-02: passing a timezone-aware time must raise ValueError, not TypeError."""
    store = tmp_path / "visitors.sqlite3"
    with pytest.raises(ValueError, match=bad_field):
        visitor_requests.submit_visitor_request(
            store,
            student_id="student-a",
            submitted_at=datetime(2026, 12, 20, 10, 0, tzinfo=CAIRO),
            visitor_name="Synthetic Guest",
            visit_date=date(2026, 12, 22),
            expected_arrival_time=arrival,
            expected_departure_time=departure,
            reason="Project meeting",
        )
    assert visitor_requests.list_student_visitor_requests(store, student_id="student-a") == []
