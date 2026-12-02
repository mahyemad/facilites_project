"""AH-T11 acceptance checks: edits, reapproval, history, and notifications."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone

import pytest

import after_hours as service


CAMPUS_TIME = timezone(timedelta(hours=2))
START = datetime(2026, 12, 7, 18, tzinfo=CAMPUS_TIME)
SUBMITTED_AT = START - timedelta(days=3)
APPROVED_AT = START - timedelta(days=2)
EDITED_AT = START - timedelta(days=1)
REVIEWER = {"actor_role": "facilities", "actor_id": "reviewer-a", "decided_at": APPROVED_AT}
FIELDS = {
    "stay_date": date(2026, 12, 7),
    "start_time": time(18),
    "expected_departure_time": time(20),
    "building": "Synthetic Science Building",
    "room": "Room 101",
    "reason": "Group project meeting",
}


@pytest.fixture
def pending_request(tmp_path):
    store = tmp_path / "edits.sqlite3"
    receipt = service.submit_request(
        store, student_id="student-a", submitted_at=SUBMITTED_AT, **FIELDS
    )
    return store, receipt["reference"]


def edit(store, reference, *, student_id="student-a", edited_at=EDITED_AT, **changes):
    return service.edit_request(
        store, reference, student_id=student_id, edited_at=edited_at, **{**FIELDS, **changes}
    )


def history(store, reference):
    return service.get_request_history(store, reference, actor_role="facilities")


def notifications(store, student_id="student-a"):
    return service.list_student_notifications(store, student_id=student_id)


def snapshot(store, reference):
    return service.get_request(store, reference), history(store, reference), notifications(store)


def test_owner_can_edit_every_field_and_old_values_are_kept(pending_request):
    store, reference = pending_request
    new = {
        "stay_date": date(2026, 12, 8),
        "start_time": time(17),
        "expected_departure_time": time(21),
        "building": "Synthetic Library",
        "room": "Room 204",
        "reason": "Updated project meeting",
    }
    assert edit(store, reference, **new) == "Pending Approval"

    saved = service.get_student_request(store, reference, student_id="student-a")
    assert {field: saved[field] for field in new} == new
    events = history(store, reference)
    assert len(events) == 1
    event = events[0]
    assert event["actor_id"] == "student-a"
    assert event["decided_at"] == EDITED_AT
    assert event["from_status"] == event["to_status"] == "Pending Approval"
    assert (event["old_room"], event["new_room"]) == ("Room 101", "Room 204")
    changes = event["changes"]
    assert set(changes) == set(new)
    assert changes["building"] == {
        "old": "Synthetic Science Building", "new": "Synthetic Library"
    }
    assert changes["stay_date"] == {"old": "2026-12-07", "new": "2026-12-08"}
    for field in ("start_time", "expected_departure_time"):
        assert time.fromisoformat(changes[field]["old"]) == FIELDS[field]
        assert time.fromisoformat(changes[field]["new"]) == new[field]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("stay_date", date(2026, 12, 8)),
        ("start_time", time(17)),
        ("expected_departure_time", time(21)),
        ("building", "Synthetic Library"),
        ("room", "Room 204"),
    ],
)
def test_schedule_or_location_change_requires_reapproval(pending_request, field, value):
    store, reference = pending_request
    service.approve_request(store, reference, **REVIEWER)

    assert edit(store, reference, **{field: value}) == "Pending Approval"
    saved = service.get_request(store, reference)
    assert saved[field] == value
    assert saved["status"] == "Pending Approval"
    assert saved["decision_maker_id"] is None
    assert saved["decided_at"] is None

    approval, change = history(store, reference)
    assert approval["actor_id"] == "reviewer-a"
    assert approval["decided_at"] == APPROVED_AT
    assert approval["changes"] is None
    assert (change["from_status"], change["to_status"]) == ("Approved", "Pending Approval")
    assert set(change["changes"]) == {field}
    latest = notifications(store)[-1]
    assert (latest["event"], latest["status"]) == ("Reapproval required", "Pending Approval")
    queue = service.list_pending_requests(store, actor_role="facilities")
    assert [item["reference"] for item in queue] == [reference]


def test_reason_change_keeps_the_approval(pending_request):
    store, reference = pending_request
    service.approve_request(store, reference, **REVIEWER)

    assert edit(store, reference, reason="Updated reason") == "Approved"
    saved = service.get_request(store, reference)
    assert saved["reason"] == "Updated reason"
    assert saved["decision_maker_id"] == "reviewer-a"
    assert saved["decided_at"] == APPROVED_AT
    latest = notifications(store)[-1]
    assert (latest["event"], latest["status"]) == ("Changed", "Approved")


def test_saving_the_same_values_changes_nothing(pending_request):
    store, reference = pending_request
    service.approve_request(store, reference, **REVIEWER)
    before = snapshot(store, reference)

    assert edit(store, reference) == "Approved"
    assert snapshot(store, reference) == before


@pytest.mark.parametrize(
    ("changes", "error", "message"),
    [
        pytest.param({"student_id": "student-b"}, PermissionError, None, id="another-student"),
        pytest.param({"edited_at": START}, ValueError, "started", id="at-start"),
        pytest.param({"edited_at": datetime(2026, 12, 6, 18)}, ValueError, None, id="naive-time"),
        pytest.param({"stay_date": date(2026, 12, 5)}, ValueError, "stay_date", id="past-date"),
        pytest.param({"room": "  "}, ValueError, "room", id="blank-room"),
        pytest.param(
            {"expected_departure_time": time(17)}, ValueError, "expected_departure_time",
            id="departure-before-start",
        ),
    ],
)
def test_failed_edit_changes_nothing(pending_request, changes, error, message):
    store, reference = pending_request
    before = snapshot(store, reference)

    with pytest.raises(error, match=message):
        edit(store, reference, **{"building": "Synthetic Library", **changes})
    assert snapshot(store, reference) == before


@pytest.mark.parametrize("closed_status", ["Rejected", "Cancelled"])
def test_closed_request_cannot_be_edited(pending_request, closed_status):
    store, reference = pending_request
    if closed_status == "Rejected":
        service.reject_request(store, reference, reason="Synthetic reason", **REVIEWER)
    else:
        assert service.cancel_request(
            store, reference, student_id="student-a", cancelled_at=APPROVED_AT
        ) is True
        assert service.cancel_request(
            store, reference, student_id="student-a", cancelled_at=EDITED_AT
        ) is False
    before = snapshot(store, reference)

    assert edit(store, reference, room="Room 204") is None
    assert snapshot(store, reference) == before
    assert not service.can_change_request(before[0], EDITED_AT)
    assert edit(store, "unknown-reference") is None
    assert service.cancel_request(
        store, "unknown-reference", student_id="student-a", cancelled_at=EDITED_AT
    ) is False


def test_change_window_closes_at_the_start(pending_request):
    store, reference = pending_request
    request = service.get_request(store, reference)
    assert service.can_change_request(request, START - timedelta(minutes=1))
    assert not service.can_change_request(request, START)


def test_notifications_are_private_ordered_and_timed(pending_request):
    store, reference = pending_request
    service.edit_request_room(
        store, reference, student_id="student-a", room="Room 102",
        edited_at=SUBMITTED_AT + timedelta(hours=1),
    )
    service.approve_request(store, reference, **REVIEWER)
    edit(store, reference, room="Room 204")
    rejected_at = EDITED_AT + timedelta(hours=1)
    service.reject_request(
        store, reference, reason="Synthetic internal reason",
        **{**REVIEWER, "decided_at": rejected_at},
    )

    items = notifications(store)
    assert [(item["event"], item["status"], item["created_at"]) for item in items] == [
        ("Submitted", "Pending Approval", SUBMITTED_AT),
        ("Changed", "Pending Approval", SUBMITTED_AT + timedelta(hours=1)),
        ("Approved", "Approved", APPROVED_AT),
        ("Reapproval required", "Pending Approval", EDITED_AT),
        ("Rejected", "Rejected", rejected_at),
    ]
    for item in items:
        assert item["reference"] == reference
        assert "Synthetic internal reason" not in item.values()
    assert notifications(store, "student-b") == []


def block_inserts(store, table):
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            f"CREATE TRIGGER block_insert BEFORE INSERT ON {table} "
            "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
        )


@pytest.mark.parametrize("table", ["request_history", "student_notifications"])
@pytest.mark.parametrize("action", ["edit", "edit_room", "approve", "reject"])
def test_request_history_and_notification_are_saved_together(pending_request, table, action):
    store, reference = pending_request
    before = snapshot(store, reference)
    block_inserts(store, table)

    with pytest.raises(sqlite3.DatabaseError):
        if action == "edit":
            edit(store, reference, room="Room 204")
        elif action == "edit_room":
            service.edit_request_room(
                store, reference, student_id="student-a", room="Room 204", edited_at=EDITED_AT
            )
        elif action == "approve":
            service.approve_request(store, reference, **REVIEWER)
        else:
            service.reject_request(store, reference, reason="Synthetic reason", **REVIEWER)
    assert snapshot(store, reference) == before


def test_submission_and_notification_are_saved_together(pending_request):
    store, reference = pending_request
    block_inserts(store, "student_notifications")

    with pytest.raises(sqlite3.DatabaseError):
        service.submit_request(
            store, student_id="student-a", submitted_at=SUBMITTED_AT, **FIELDS
        )
    requests = service.list_student_requests(store, student_id="student-a")
    assert [item["reference"] for item in requests] == [reference]


def test_existing_history_and_notifications_survive_the_upgrade(tmp_path):
    store = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            "CREATE TABLE request_history (reference TEXT, actor_id TEXT, decided_at TIMESTAMP, "
            "from_status TEXT, to_status TEXT, old_room TEXT, new_room TEXT)"
        )
        connection.execute(
            "INSERT INTO request_history VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("legacy", "reviewer-a", APPROVED_AT.isoformat(), "Pending Approval", "Approved",
             None, None),
        )
        connection.execute(
            "CREATE TABLE student_notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "student_id TEXT, reference TEXT, status TEXT)"
        )
        connection.execute(
            "INSERT INTO student_notifications (student_id, reference, status) VALUES (?, ?, ?)",
            ("student-a", "legacy", "Approved"),
        )

    event, = history(store, "legacy")
    assert event["actor_id"] == "reviewer-a"
    assert event["decided_at"] == APPROVED_AT
    assert event["changes"] is None
    item, = notifications(store)
    assert (item["reference"], item["status"]) == ("legacy", "Approved")
    assert item["event"] is None
    assert item["created_at"] is None
