"""VR-T03 acceptance checks: Facilities reviews pending visitor requests."""

from datetime import date, datetime, time, timezone
from importlib.util import find_spec

import pytest


REVIEWER = {
    "actor_role": "facilities",
    "actor_id": "reviewer-a",
    "decided_at": datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc),
}


@pytest.fixture
def service():
    if find_spec("visitor_requests") is None:
        pytest.fail("VR-T03 requires the visitor_requests module from VR-T01.")
    import visitor_requests
    return visitor_requests


def submit(service, store, visit_date=date(2026, 12, 7), arrival=time(10)):
    return service.submit_visitor_request(
        store,
        student_id="student-a",
        submitted_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
        visitor_name="Synthetic Visitor One",
        visit_date=visit_date,
        expected_arrival_time=arrival,
        expected_departure_time=time(15),
        reason="Synthetic project showcase",
    )["reference"]


def decide(service, store, reference, action, **actor):
    if action == "approve":
        return service.approve_visitor_request(store, reference, **actor)
    return service.reject_visitor_request(store, reference, **actor)


def test_queue_lists_the_earliest_visits_first(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    later_day = submit(service, store, visit_date=date(2026, 12, 8), arrival=time(9))
    later_time = submit(service, store, arrival=time(14))
    earliest = submit(service, store, arrival=time(10))

    queue = service.list_pending_visitor_requests(store, actor_role="facilities")
    assert [item["reference"] for item in queue] == [earliest, later_time, later_day]
    assert queue[0]["student_id"] == "student-a"
    assert queue[0]["visitor_name"] == "Synthetic Visitor One"
    assert queue[0]["reason"] == "Synthetic project showcase"


@pytest.mark.parametrize(
    ("action", "status"), [("approve", "Approved"), ("reject", "Rejected")]
)
def test_first_decision_is_final_and_leaves_the_queue(service, tmp_path, action, status):
    store = tmp_path / "visitors.sqlite3"
    decided = submit(service, store)
    untouched = submit(service, store, visit_date=date(2026, 12, 8))

    assert decide(service, store, decided, action, **REVIEWER) is True
    for later_action in ("approve", "reject"):
        assert decide(service, store, decided, later_action, **REVIEWER) is False

    assert service.get_visitor_request(store, decided)["status"] == status
    assert service.get_visitor_request(store, untouched)["status"] == "Pending Review"
    queue = service.list_pending_visitor_requests(store, actor_role="facilities")
    assert [item["reference"] for item in queue] == [untouched]


def test_student_cannot_view_the_queue_or_decide(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    reference = submit(service, store)
    student = {**REVIEWER, "actor_role": "student", "actor_id": "student-a"}

    with pytest.raises(PermissionError):
        service.list_pending_visitor_requests(store, actor_role="student")
    for action in ("approve", "reject"):
        with pytest.raises(PermissionError):
            decide(service, store, reference, action, **student)
    assert service.get_visitor_request(store, reference)["status"] == "Pending Review"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_unknown_reference_is_not_decided(service, tmp_path, action):
    store = tmp_path / "visitors.sqlite3"
    assert decide(service, store, "unknown-reference", action, **REVIEWER) is False
