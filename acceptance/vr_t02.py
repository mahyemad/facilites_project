"""VR-T02 acceptance checks: students see only their own visitor requests."""

from datetime import date, datetime, time, timezone
from importlib.util import find_spec

import pytest


@pytest.fixture
def service():
    if find_spec("visitor_requests") is None:
        pytest.fail("VR-T02 requires the visitor_requests module from VR-T01.")
    import visitor_requests
    return visitor_requests


def submit(service, store, student_id):
    return service.submit_visitor_request(
        store,
        student_id=student_id,
        submitted_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
        visitor_name="Synthetic Visitor One",
        visit_date=date(2026, 12, 7),
        expected_arrival_time=time(10),
        expected_departure_time=time(12),
        reason="Synthetic project showcase",
    )["reference"]


def test_owner_sees_request_details_and_status(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    reference = submit(service, store, "student-a")

    listed = service.list_student_visitor_requests(store, student_id="student-a")
    detail = service.get_student_visitor_request(store, reference, student_id="student-a")

    assert [item["reference"] for item in listed] == [reference]
    for item in (listed[0], detail):
        assert item["status"] == "Pending Review"
        assert item["visitor_name"] == "Synthetic Visitor One"
        assert item["visit_date"] == date(2026, 12, 7)
        assert item["expected_arrival_time"] == time(10)
        assert item["expected_departure_time"] == time(12)


def test_other_students_cannot_list_or_open_the_request(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    first = submit(service, store, "student-a")
    second = submit(service, store, "student-b")

    listed = service.list_student_visitor_requests(store, student_id="student-b")
    assert [item["reference"] for item in listed] == [second]
    assert service.get_student_visitor_request(store, first, student_id="student-b") is None
    assert service.get_student_visitor_request(store, "unknown-reference", student_id="student-a") is None
