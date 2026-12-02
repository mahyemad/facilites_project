"""VR-T04 acceptance checks: visitor decisions are audited."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from importlib.util import find_spec

import pytest


DECIDED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
REVIEWER = {"actor_role": "facilities", "actor_id": "reviewer-a", "decided_at": DECIDED_AT}
REJECTION_REASON = "Synthetic internal reason"


@pytest.fixture
def service():
    if find_spec("visitor_requests") is None:
        pytest.fail("VR-T04 requires the visitor_requests module from VR-T01.")
    import visitor_requests
    return visitor_requests


@pytest.fixture
def pending_request(service, tmp_path):
    store = tmp_path / "visitors.sqlite3"
    receipt = service.submit_visitor_request(
        store,
        student_id="student-a",
        submitted_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
        visitor_name="Synthetic Visitor One",
        visit_date=date(2026, 12, 7),
        expected_arrival_time=time(10),
        expected_departure_time=time(12),
        reason="Synthetic project showcase",
    )
    return store, receipt["reference"]


def decide(service, store, reference, action, **actor):
    if action == "approve":
        return service.approve_visitor_request(store, reference, **actor)
    return service.reject_visitor_request(store, reference, reason=REJECTION_REASON, **actor)


@pytest.mark.parametrize(
    ("action", "status", "reason"),
    [("approve", "Approved", None), ("reject", "Rejected", REJECTION_REASON)],
)
def test_decision_and_one_history_event_are_saved(service, pending_request, action, status, reason):
    store, reference = pending_request
    assert decide(service, store, reference, action, **REVIEWER) is True
    later = {
        **REVIEWER, "actor_id": "reviewer-b", "decided_at": DECIDED_AT + timedelta(minutes=5),
    }
    assert decide(service, store, reference, action, **later) is False

    saved = service.get_visitor_request(store, reference)
    assert saved["status"] == status
    assert saved["decision_maker_id"] == "reviewer-a"
    assert saved["decided_at"] == DECIDED_AT
    assert saved["rejection_reason"] == reason

    history = service.get_visitor_request_history(store, reference, actor_role="facilities")
    assert len(history) == 1
    expected = {
        "reference": reference,
        "actor_id": "reviewer-a",
        "decided_at": DECIDED_AT,
        "from_status": "Pending Review",
        "to_status": status,
    }
    assert {field: history[0][field] for field in expected} == expected


def test_history_and_rejection_reason_are_staff_only(service, pending_request):
    store, reference = pending_request
    decide(service, store, reference, "reject", **REVIEWER)

    with pytest.raises(PermissionError):
        service.get_visitor_request_history(store, reference, actor_role="student")
    detail = service.get_student_visitor_request(store, reference, student_id="student-a")
    listed = service.list_student_visitor_requests(store, student_id="student-a")[0]
    for view in (detail, listed):
        assert view["status"] == "Rejected"
        assert "rejection_reason" not in view
        assert REJECTION_REASON not in view.values()


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_naive_decision_time_changes_nothing(service, pending_request, action):
    store, reference = pending_request
    actor = {**REVIEWER, "decided_at": datetime(2026, 12, 2, 9, 30)}

    with pytest.raises(ValueError, match="decided_at"):
        decide(service, store, reference, action, **actor)
    assert service.get_visitor_request(store, reference)["status"] == "Pending Review"
    assert service.get_visitor_request_history(store, reference, actor_role="facilities") == []


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_decision_rolls_back_when_history_cannot_be_saved(service, pending_request, action):
    store, reference = pending_request
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            "CREATE TRIGGER block_history BEFORE INSERT ON visitor_request_history "
            "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
        )

    with pytest.raises(sqlite3.DatabaseError):
        decide(service, store, reference, action, **REVIEWER)
    saved = service.get_visitor_request(store, reference)
    assert saved["status"] == "Pending Review"
    assert saved["decision_maker_id"] is None
    assert saved["decided_at"] is None


def test_existing_vr_t01_database_keeps_its_request_after_upgrade(service, tmp_path):
    store = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            "CREATE TABLE visitor_requests (reference TEXT PRIMARY KEY, student_id TEXT, "
            "submitted_at TEXT, visitor_name TEXT, visit_date TEXT, "
            "expected_arrival_time TEXT, expected_departure_time TEXT, reason TEXT, status TEXT)"
        )
        connection.execute(
            "INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy", "student-a", "2026-12-01T10:00:00+00:00", "Synthetic Visitor One",
             "2026-12-07", "10:00:00", "12:00:00", "Synthetic visit", "Pending Review"),
        )

    assert decide(service, store, "legacy", "reject", **REVIEWER) is True
    saved = service.get_visitor_request(store, "legacy")
    assert saved["student_id"] == "student-a"
    assert saved["visitor_name"] == "Synthetic Visitor One"
    assert saved["status"] == "Rejected"
    assert saved["decision_maker_id"] == "reviewer-a"
    assert saved["rejection_reason"] == REJECTION_REASON
