"""VR-T05 acceptance checks: private visitor request notifications."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone
from importlib.util import find_spec

import pytest


SUBMITTED_AT = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
DECIDED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
REVIEWER = {"actor_role": "facilities", "actor_id": "reviewer-a", "decided_at": DECIDED_AT}
REJECTION_REASON = "Synthetic internal reason"


@pytest.fixture
def service():
    if find_spec("visitor_requests") is None:
        pytest.fail("VR-T05 requires the visitor_requests module from VR-T01.")
    import visitor_requests
    return visitor_requests


def submit(service, store, student_id="student-a"):
    return service.submit_visitor_request(
        store,
        student_id=student_id,
        submitted_at=SUBMITTED_AT,
        visitor_name="Synthetic Visitor One",
        visit_date=date(2026, 12, 7),
        expected_arrival_time=time(10),
        expected_departure_time=time(12),
        reason="Synthetic project showcase",
    )["reference"]


def decide(service, store, reference, action):
    if action == "approve":
        return service.approve_visitor_request(store, reference, **REVIEWER)
    return service.reject_visitor_request(store, reference, reason=REJECTION_REASON, **REVIEWER)


def block_notifications(store):
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            "CREATE TRIGGER block_notifications BEFORE INSERT ON visitor_notifications "
            "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
        )


@pytest.mark.parametrize(
    ("action", "status"), [("approve", "Approved"), ("reject", "Rejected")]
)
def test_owner_is_notified_once_on_submission_and_decision(service, tmp_path, action, status):
    store = tmp_path / "visitors.sqlite3"
    reference = submit(service, store)
    other_reference = submit(service, store, "student-b")
    assert decide(service, store, reference, action) is True
    assert decide(service, store, reference, action) is False

    notifications = service.list_student_visitor_notifications(store, student_id="student-a")
    assert [
        (item["reference"], item["status"], item["created_at"]) for item in notifications
    ] == [
        (reference, "Pending Review", SUBMITTED_AT),
        (reference, status, DECIDED_AT),
    ]
    for item in notifications:
        assert item["visit_date"] == date(2026, 12, 7)
        assert item["expected_arrival_time"] == time(10)
        assert item["expected_departure_time"] == time(12)
        assert "rejection_reason" not in item
        assert REJECTION_REASON not in item.values()

    others = service.list_student_visitor_notifications(store, student_id="student-b")
    assert [(item["reference"], item["status"]) for item in others] == [
        (other_reference, "Pending Review")
    ]


def test_submission_rolls_back_when_notification_cannot_be_saved(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    existing = submit(service, store)
    block_notifications(store)

    with pytest.raises(sqlite3.DatabaseError):
        submit(service, store)
    with closing(sqlite3.connect(store)) as connection:
        assert connection.execute("SELECT reference FROM visitor_requests").fetchall() == [(existing,)]


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_decision_rolls_back_when_notification_cannot_be_saved(service, tmp_path, action):
    store = tmp_path / "visitors.sqlite3"
    reference = submit(service, store)
    block_notifications(store)

    with pytest.raises(sqlite3.DatabaseError):
        decide(service, store, reference, action)
    assert service.get_visitor_request(store, reference)["status"] == "Pending Review"
    assert service.get_visitor_request_history(store, reference, actor_role="facilities") == []
