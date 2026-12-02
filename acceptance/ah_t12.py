"""AH-T12 acceptance checks: decisions apply only to the reviewed details."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone

import pytest

import after_hours as service


SUBMITTED_AT = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
EDITED_AT = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
REVIEWER = {
    "actor_role": "facilities",
    "actor_id": "reviewer-a",
    "decided_at": datetime(2026, 12, 3, 10, tzinfo=timezone.utc),
}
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
    store = tmp_path / "versions.sqlite3"
    receipt = service.submit_request(
        store, student_id="student-a", submitted_at=SUBMITTED_AT, **FIELDS
    )
    return store, receipt["reference"]


def edit(store, reference, **changes):
    return service.edit_request(
        store, reference, student_id="student-a", edited_at=EDITED_AT, **{**FIELDS, **changes}
    )


def edit_room(store, reference, room):
    service.edit_request_room(
        store, reference, student_id="student-a", room=room, edited_at=EDITED_AT
    )


def decide(store, reference, action, **options):
    if action == "approve":
        return service.approve_request(store, reference, **REVIEWER, **options)
    return service.reject_request(
        store, reference, reason="Synthetic reason", **REVIEWER, **options
    )


def version(store, reference):
    return service.get_request(store, reference)["version"]


def snapshot(store, reference):
    return (
        service.get_request(store, reference),
        service.get_request_history(store, reference, actor_role="facilities"),
        service.list_student_notifications(store, student_id="student-a"),
    )


def test_version_changes_only_when_details_change(pending_request):
    store, reference = pending_request
    assert version(store, reference) == 1
    edit(store, reference)
    with pytest.raises(ValueError):
        edit(store, reference, room=" ")
    assert version(store, reference) == 1

    edit(store, reference, reason="Updated reason")
    assert version(store, reference) == 2
    edit_room(store, reference, "Room 204")
    assert version(store, reference) == 3
    queue = service.list_pending_requests(store, actor_role="facilities")
    assert [item["version"] for item in queue] == [3]


@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("editor", ["edit", "edit_room"])
def test_outdated_decision_changes_nothing(pending_request, action, editor):
    store, reference = pending_request
    reviewed = version(store, reference)
    if editor == "edit":
        edit(store, reference, building="Synthetic Library")
    else:
        edit_room(store, reference, "Room 204")
    before = snapshot(store, reference)

    assert decide(store, reference, action, expected_version=reviewed) is False
    assert snapshot(store, reference) == before
    assert decide(store, reference, action, expected_version=reviewed + 1) is True


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_version_from_before_reapproval_is_outdated(pending_request, action):
    store, reference = pending_request
    reviewed = version(store, reference)
    assert decide(store, reference, "approve", expected_version=reviewed) is True
    assert edit(store, reference, room="Room 204") == "Pending Approval"
    before = snapshot(store, reference)

    assert decide(store, reference, action, expected_version=reviewed) is False
    assert snapshot(store, reference) == before


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_decision_without_a_version_still_works(pending_request, action):
    store, reference = pending_request
    edit(store, reference, room="Room 204")
    assert decide(store, reference, action) is True


def test_existing_request_starts_at_version_one(tmp_path):
    store = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(store)) as connection, connection:
        connection.execute(
            "CREATE TABLE requests (reference TEXT PRIMARY KEY, student_id TEXT, "
            "submitted_at TIMESTAMP, stay_date DATE, start_time TIME, "
            "expected_departure_time TIME, building TEXT, room TEXT, reason TEXT, status TEXT)"
        )
        connection.execute(
            "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy", "student-a", SUBMITTED_AT.isoformat(), "2026-12-07", "18:00", "20:00",
             "Test building", "Room 101", "Test reason", "Pending Approval"),
        )

    saved = service.get_request(store, "legacy")
    assert (saved["student_id"], saved["room"], saved["version"]) == ("student-a", "Room 101", 1)
    assert decide(store, "legacy", "approve", expected_version=2) is False
    assert decide(store, "legacy", "approve", expected_version=1) is True
