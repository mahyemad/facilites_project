Implement VR-T01 in visitor_requests.py.

Follow the specification below. Change only visitor_requests.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q acceptance/vr_t01.py

# Specification

## Rules for all tasks

- **Target file:** Change only `visitor_requests.py`. VR-T01 creates it. Use the Python standard library and a file-backed SQLite database.
- **Out of scope for all tasks:** National ID fields, Security integration, QR passes, and student editing or cancellation. Leave `after_hours.py`, `app.py`, and all tests unchanged. Browser pages will have a separate spec.
- **Data:** Use synthetic data only. Return dates, times, and timezone-aware datetimes as Python values. Callers must get the user ID and role from the server-side session.
- **Database:** Use `visitor_requests` for requests. The module may share a database file with After-Hours, so leave its tables unchanged. Keep existing visitor data when changing the schema. Create or upgrade all tables needed by the current task before each service operation.
- **Transactions:** Save all changes from one action in the same transaction. If any write fails, roll back all of them, close the connection, and let the SQLite error reach the caller.
- **Order:** Complete the tasks in order. After each task, its own check, all earlier VR checks, and the existing project checks must pass.
- **Evaluation:** Before each task is implemented, save its reviewed starting code and confirm that its check fails for the expected reason. VR-T01 starts without `visitor_requests.py`. Each later task starts from the reviewed result of the previous task. Keep completed solutions out of the agent's working copy.

### VR-T01 — Submit and validate a visitor request · VR-R01, VR-R02

- **Goal** — Validate a visitor request and save it with a unique reference.
- **Likely files** — `visitor_requests.py` (new).
- **Out of scope** — Student views, decisions, notifications, overnight visits, notice periods, and duplicate detection.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t01.py`
- **Service contract** — Add `submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason)`. Return a mapping with `reference` and the status `Pending Review`. Add `get_visitor_request(store_path, reference)` for internal use. It returns all submitted fields plus `reference` and `status`, or `None` if the reference is unknown.
- **Validation** — Raise `ValueError` with the invalid field's name in the message, and save nothing. `visitor_name` and `reason` must contain non-whitespace text. `visit_date` must be a `date` or a valid ISO date string, and cannot be before the Africa/Cairo date of `submitted_at`. Same-day requests are allowed. Arrival and departure must be `time` values, and departure must be later than arrival. `submitted_at` must be timezone-aware.
- **Storage** — Create `visitor_requests` with these columns in this order: `reference` (primary key), `student_id`, `submitted_at`, `visitor_name`, `visit_date`, `expected_arrival_time`, `expected_departure_time`, `reason`, and `status`. Store all values as text. Use ISO format for dates and times, and store `submitted_at` in Africa/Cairo time.

# Acceptance tests

## acceptance/vr_t01.py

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


# Current visitor_requests.py

This file does not exist yet. Create it.
