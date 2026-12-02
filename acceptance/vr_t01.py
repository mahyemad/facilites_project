"""VR-T01 acceptance checks: submit, validate, and save a visitor request."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone
from importlib.util import find_spec

import pytest


SUBMITTED_AT = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)


@pytest.fixture
def service():
    if find_spec("visitor_requests") is None:
        pytest.fail("VR-T01 requires a visitor_requests module.")
    import visitor_requests
    return visitor_requests


def request_fields(**changes):
    return {
        "student_id": "student-a",
        "submitted_at": SUBMITTED_AT,
        "visitor_name": "Synthetic Visitor One",
        "visit_date": date(2026, 12, 7),
        "expected_arrival_time": time(10),
        "expected_departure_time": time(12),
        "reason": "Synthetic project showcase",
        **changes,
    }


def test_request_is_saved_with_a_unique_pending_reference(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    fields = request_fields()
    first = service.submit_visitor_request(store, **fields)
    second = service.submit_visitor_request(store, **request_fields(visit_date=date(2026, 12, 8)))

    assert isinstance(first["reference"], str) and first["reference"].strip()
    assert first["status"] == second["status"] == "Pending Review"
    assert first["reference"] != second["reference"]

    saved = service.get_visitor_request(store, first["reference"])
    assert saved["reference"] == first["reference"]
    assert saved["status"] == "Pending Review"
    for field, expected in fields.items():
        assert saved[field] == expected, field
    assert service.get_visitor_request(store, second["reference"])["visit_date"] == date(2026, 12, 8)
    assert service.get_visitor_request(store, "unknown-reference") is None


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        pytest.param("visitor_name", "", id="missing-visitor-name"),
        pytest.param("reason", "   ", id="blank-reason"),
        pytest.param("visit_date", "2026-02-30", id="nonexistent-date"),
        pytest.param("visit_date", date(2026, 11, 30), id="past-date"),
        pytest.param("expected_arrival_time", None, id="missing-arrival"),
        pytest.param("expected_departure_time", None, id="missing-departure"),
        pytest.param("expected_departure_time", time(10), id="departure-equals-arrival"),
        pytest.param("expected_departure_time", time(9), id="departure-before-arrival"),
        pytest.param("submitted_at", datetime(2026, 12, 1, 10), id="naive-submission-time"),
    ],
)
def test_invalid_request_names_the_field_and_saves_nothing(service, tmp_path, field, invalid_value):
    store = tmp_path / "visitors.sqlite3"
    existing = service.submit_visitor_request(store, **request_fields())

    with pytest.raises(ValueError, match=field):
        service.submit_visitor_request(store, **request_fields(**{field: invalid_value}))

    with closing(sqlite3.connect(store)) as connection:
        assert connection.execute("SELECT reference FROM visitor_requests").fetchall() == [
            (existing["reference"],)
        ]


def test_past_dates_use_the_campus_calendar_day(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    # 22:30 UTC on 6 December is 00:30 on 7 December in Cairo.
    submitted_at = datetime(2026, 12, 6, 22, 30, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="visit_date"):
        service.submit_visitor_request(
            store, **request_fields(submitted_at=submitted_at, visit_date=date(2026, 12, 6))
        )
    receipt = service.submit_visitor_request(
        store, **request_fields(submitted_at=submitted_at, visit_date=date(2026, 12, 7))
    )
    assert receipt["status"] == "Pending Review"
