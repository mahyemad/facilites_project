Implement AH-T11 in after_hours.py.

Follow the specification below. Change only after_hours.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q acceptance/ah_t11.py tests/test_after_hours.py acceptance/ah_t06.py acceptance/ah_t07.py acceptance/ah_t08.py acceptance/ah_t09.py acceptance/ah_t10.py

# Specification

### AH-T11 — Edit a request and send change notifications · AH-R07, AH-R09

- **Goal** — Let owners edit the details of an upcoming single-day request, send approved requests back for review when needed, and add the missing notifications.
- **Likely files** — `after_hours.py`.
- **Out of scope** — Recurring requests, reversed decisions, read status, reminders, email, and recording departures. Keep `edit_request_room` working as described in AH-T09.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t11.py`
- **Edit contract** — Add `edit_request(store_path, reference, *, student_id, edited_at, stay_date, start_time, expected_departure_time, building, room, reason)`. It replaces all six editable fields and returns the resulting status. Return `None` if the single-day request does not exist or is not Pending Approval or Approved. Raise `PermissionError` for another student's request. Raise `ValueError("started")` at or after the saved start in Africa/Cairo time. Validate the new values with the submission rules, using the edit date for the past-date check. `edited_at` must be timezone-aware. Failed edits must not change any data.
- **Reapproval** — If the date, start time, departure time, building, or room of an approved request changes, return it to Pending Approval and clear its current decision maker and decision time. Keep the earlier decision in history. Changing only the reason does not affect the status. Saving the same values again returns the current status without adding history or a notification.
- **History** — Save the actor, edit time, old status, and new status. Add `changes` to the staff-only history results. For edits, it maps each changed field to its `old` and `new` text values, using ISO format for dates and times. It is `None` for events without saved changes. Return events in the order they were saved. If the room changed, also set `old_room` and `new_room`.
- **Notifications** — Keep `reference` and `status`, and add `event` and `created_at`. Use the events `Submitted`, `Approved`, `Rejected`, `Changed`, and `Reapproval required`. A single-day submission creates `Submitted`. An edit creates `Reapproval required` if it sends an approved request back to pending, or `Changed` otherwise. `edit_request_room` also creates `Changed`. Use the time of the action for `created_at`, and return notifications in the order they were saved. Notifications saved before this upgrade have no event or time, so return `None` for both. Never include rejection reasons.
- **Transactions and upgrades** — Save each request change with its history and notification in one transaction. A submission has no history event, so save the request and notification together. Keep all existing data when upgrading the database.
- **Helpers for the app** — `cancel_request` returns `True` when it cancels a request and `False` when the request is missing or cannot be cancelled. Its existing errors stay the same. Add `can_change_request(request, now)`, which returns `True` only for a Pending Approval or Approved request before its saved start.

# Acceptance tests

## acceptance/ah_t11.py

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


# Current after_hours.py

import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, date, time, timezone
from zoneinfo import ZoneInfo

CAMPUS_TIME = ZoneInfo("Africa/Cairo")

def _get_db(store_path):
    conn = sqlite3.connect(store_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS requests (
                    reference TEXT PRIMARY KEY,
                    student_id TEXT,
                    submitted_at TIMESTAMP,
                    stay_date DATE,
                    start_time TIME,
                    expected_departure_time TIME,
                    building TEXT,
                    room TEXT,
                    reason TEXT,
                    status TEXT,
                    decision_maker_id TEXT,
                    decided_at TIMESTAMP,
                    rejection_reason TEXT,
                    parent_reference TEXT,
                    end_date DATE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS student_notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT,
                    reference TEXT,
                    status TEXT
                )
                """
            )
            columns = {column[1] for column in conn.execute("PRAGMA table_info(requests)")}
            if "decision_maker_id" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN decision_maker_id TEXT")
            if "decided_at" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN decided_at TIMESTAMP")
            if "rejection_reason" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN rejection_reason TEXT")
            if "parent_reference" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN parent_reference TEXT")
            if "end_date" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN end_date DATE")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS request_history (
                    reference TEXT,
                    actor_id TEXT,
                    decided_at TIMESTAMP,
                    from_status TEXT,
                    to_status TEXT,
                    old_room TEXT,
                    new_room TEXT
                )
                """
            )
            history_columns = {column[1] for column in conn.execute("PRAGMA table_info(request_history)")}
            if "old_room" not in history_columns:
                conn.execute("ALTER TABLE request_history ADD COLUMN old_room TEXT")
            if "new_room" not in history_columns:
                conn.execute("ALTER TABLE request_history ADD COLUMN new_room TEXT")
    except Exception:
        conn.close()
        raise
    return conn

def _campus_timestamp(value):
    if value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    return value.astimezone(CAMPUS_TIME)


def _validate_request(stay_date, start_time, expected_departure_time, building, room, reason, submitted_at):
    if not isinstance(building, str) or not building.strip():
        raise ValueError("building")
    if not isinstance(room, str) or not room.strip():
        raise ValueError("room")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason")
    if not isinstance(start_time, time) or start_time.tzinfo is not None:
        raise ValueError("start_time")
    if (
        not isinstance(expected_departure_time, time)
        or expected_departure_time.tzinfo is not None
        or expected_departure_time <= start_time
    ):
        raise ValueError("expected_departure_time")
    
    if isinstance(stay_date, str):
        try:
            stay_date = date.fromisoformat(stay_date)
        except ValueError:
            raise ValueError("stay_date") from None
    if not isinstance(stay_date, date) or isinstance(stay_date, datetime):
        raise ValueError("stay_date")
    if stay_date < submitted_at.date():
        raise ValueError("stay_date")
    return stay_date


def submit_request(store_path, *, student_id, submitted_at, stay_date, start_time, expected_departure_time, building, room, reason):
    submitted_at = _campus_timestamp(submitted_at)
    stay_date = _validate_request(
        stay_date, start_time, expected_departure_time, building, room, reason, submitted_at
    )
    reference = str(uuid.uuid4())
    status = "Pending Approval"

    conn = _get_db(store_path)
    conn.execute(
        "INSERT INTO requests (reference, student_id, submitted_at, stay_date, start_time, expected_departure_time, building, room, reason, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, student_id, submitted_at.isoformat(), stay_date.isoformat(),
         start_time.isoformat(), expected_departure_time.isoformat(), building, room, reason, status)
    )
    conn.commit()
    conn.close()
    
    return {"reference": reference, "status": status}

def get_request(store_path, reference):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT * FROM requests WHERE reference = ?", (reference,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return None
    
    result = dict(row)
    # Convert back to types
    result["submitted_at"] = datetime.fromisoformat(result["submitted_at"])
    result["stay_date"] = date.fromisoformat(result["stay_date"])
    result["start_time"] = time.fromisoformat(result["start_time"])
    result["expected_departure_time"] = time.fromisoformat(result["expected_departure_time"])
    if result.get("decided_at"):
        result["decided_at"] = datetime.fromisoformat(result["decided_at"])
    
    return result

def submit_recurring_request(store_path, *, student_id, submitted_at, start_date, end_date, weekdays, start_time, expected_departure_time, building, room, reason):
    submitted_at = _campus_timestamp(submitted_at)
    start_date = _validate_request(
        start_date, start_time, expected_departure_time, building, room, reason, submitted_at
    )
    if end_date < start_date:
        raise ValueError("Invalid range")
    weekdays = set(weekdays)
    if any(type(day) is not int or not 0 <= day <= 6 for day in weekdays):
        raise ValueError("Invalid weekday")
    if not weekdays:
        raise ValueError("Empty weekday selection")

    dates = []
    current = start_date
    while current <= end_date:
        if current.weekday() in weekdays:
            dates.append(current)
        if current == end_date:
            break
        current = date.fromordinal(current.toordinal() + 1)

    if not dates:
        raise ValueError("No matching date")

    parent_reference = str(uuid.uuid4())
    status = "Pending Approval"

    with closing(_get_db(store_path)) as conn, conn:
        # Parent row
        conn.execute(
            "INSERT INTO requests (reference, student_id, submitted_at, status, start_time, expected_departure_time, building, room, reason, stay_date, end_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (parent_reference, student_id, submitted_at.isoformat(), status, start_time.isoformat(), expected_departure_time.isoformat(), building, room, reason, start_date.isoformat(), end_date.isoformat())
        )
        # Occurrences
        for d in dates:
            conn.execute(
                "INSERT INTO requests (reference, student_id, submitted_at, stay_date, start_time, expected_departure_time, building, room, reason, status, parent_reference) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), student_id, submitted_at.isoformat(), d.isoformat(), start_time.isoformat(), expected_departure_time.isoformat(), building, room, reason, status, parent_reference)
            )
    return {"reference": parent_reference, "status": status}

def get_recurring_request(store_path, reference, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    parent = conn.execute("SELECT * FROM requests WHERE reference = ? AND student_id = ? AND end_date IS NOT NULL AND parent_reference IS NULL", (reference, student_id)).fetchone()
    if not parent:
        conn.close()
        return None

    occurrences = conn.execute("SELECT * FROM requests WHERE parent_reference = ? ORDER BY stay_date", (reference,)).fetchall()
    conn.close()

    res = dict(parent)
    res["start_date"] = date.fromisoformat(res["stay_date"])
    res["end_date"] = date.fromisoformat(res["end_date"])

    res_occurrences = []
    for occ in occurrences:
        o = dict(occ)
        o["stay_date"] = date.fromisoformat(o["stay_date"])
        o["start_time"] = time.fromisoformat(o["start_time"])
        o["expected_departure_time"] = time.fromisoformat(o["expected_departure_time"])
        res_occurrences.append(o)

    res["occurrences"] = res_occurrences
    return res

def list_pending_requests(store_path, *, actor_role):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT * FROM requests WHERE status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL")
    rows = cursor.fetchall()
    conn.close()
    
    results = []
    for row in rows:
        result = dict(row)
        result["submitted_at"] = datetime.fromisoformat(result["submitted_at"])
        result["stay_date"] = date.fromisoformat(result["stay_date"])
        result["start_time"] = time.fromisoformat(result["start_time"])
        result["expected_departure_time"] = time.fromisoformat(result["expected_departure_time"])
        results.append(result)
    return results

def approve_request(store_path, reference, *, actor_role, actor_id, decided_at):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")

    timestamp = _campus_timestamp(decided_at).isoformat()
    with closing(_get_db(store_path)) as conn, conn:
        cursor = conn.execute(
            "UPDATE requests SET status = 'Approved', decision_maker_id = ?, decided_at = ? "
            "WHERE reference = ? AND status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL",
            (actor_id, timestamp, reference),
        )
        if cursor.rowcount == 0:
            return False
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status) "
            "VALUES (?, ?, ?, ?, ?)",
            (reference, actor_id, timestamp, "Pending Approval", "Approved"),
        )
        conn.execute(
            "INSERT INTO student_notifications (student_id, reference, status) "
            "SELECT student_id, reference, 'Approved' FROM requests WHERE reference = ?",
            (reference,),
        )
        return True


def cancel_request(store_path, reference, *, student_id, cancelled_at):
    if cancelled_at.utcoffset() is None:
        raise ValueError("Cancellation time must be timezone-aware")

    with closing(_get_db(store_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT student_id, status, stay_date, start_time FROM requests WHERE reference = ? AND parent_reference IS NULL AND end_date IS NULL",
            (reference,),
        ).fetchone()
        if row is None:
            return
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
        if row["status"] not in ("Pending Approval", "Approved"):
            return

        start = datetime.combine(
            date.fromisoformat(row["stay_date"]),
            time.fromisoformat(row["start_time"]),
            tzinfo=CAMPUS_TIME,
        )
        if cancelled_at.astimezone(timezone.utc) >= start.astimezone(timezone.utc):
            raise ValueError("Cannot cancel at or after start time")

        conn.execute("UPDATE requests SET status = 'Cancelled' WHERE reference = ?", (reference,))
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status) "
            "VALUES (?, ?, ?, ?, ?)",
            (reference, student_id, _campus_timestamp(cancelled_at).isoformat(), row["status"], "Cancelled"),
        )


def reject_request(store_path, reference, *, actor_role, actor_id, decided_at, reason):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    
    conn = _get_db(store_path)
    cursor = conn.execute(
        "UPDATE requests SET status = 'Rejected', decision_maker_id = ?, decided_at = ?, rejection_reason = ? "
        "WHERE reference = ? AND status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL",
        (actor_id, _campus_timestamp(decided_at).isoformat(), reason, reference),
    )
    
    rejected = cursor.rowcount > 0
    if rejected:
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status) "
            "VALUES (?, ?, ?, ?, ?)",
            (reference, actor_id, _campus_timestamp(decided_at).isoformat(), "Pending Approval", "Rejected")
        )
        # Fetch student_id from current row instead of reopening connection
        cursor = conn.execute("SELECT student_id FROM requests WHERE reference = ?", (reference,))
        student_id = cursor.fetchone()[0]
        conn.execute(
            "INSERT INTO student_notifications (student_id, reference, status) VALUES (?, ?, ?)",
            (student_id, reference, "Rejected")
        )
        
    conn.commit()
    conn.close()
    return rejected

def edit_request_room(store_path, reference, *, student_id, room, edited_at):
    if not isinstance(room, str) or not room.strip():
        raise ValueError("room")
    if edited_at.utcoffset() is None:
        raise ValueError("Edit time must be timezone-aware")

    with closing(_get_db(store_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT student_id, room, status, stay_date, start_time FROM requests WHERE reference = ? AND parent_reference IS NULL AND end_date IS NULL",
            (reference,),
        ).fetchone()

        if row is None:
            return
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
        if row["status"] != "Pending Approval":
            return

        start = datetime.combine(
            date.fromisoformat(row["stay_date"]),
            time.fromisoformat(row["start_time"]),
            tzinfo=CAMPUS_TIME,
        )
        if edited_at.astimezone(timezone.utc) >= start.astimezone(timezone.utc):
            raise ValueError("Edit at or after start")

        old_room = row["room"]
        conn.execute("UPDATE requests SET room = ? WHERE reference = ?", (room, reference))
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status, old_room, new_room) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (reference, student_id, _campus_timestamp(edited_at).isoformat(), "Pending Approval", "Pending Approval", old_room, room),
        )

def get_request_history(store_path, reference, *, actor_role):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
        
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM request_history WHERE reference = ?", (reference,)).fetchall()
    conn.close()
    
    results = []
    for row in rows:
        result = dict(row)
        result["decided_at"] = datetime.fromisoformat(result["decided_at"])
        results.append(result)
    return results

def list_student_notifications(store_path, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT reference, status FROM student_notifications WHERE student_id = ?", (student_id,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def list_student_requests(store_path, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT * FROM requests WHERE student_id = ? AND parent_reference IS NULL AND end_date IS NULL", (student_id,))
    rows = cursor.fetchall()
    conn.close()
    
    results = []
    for row in rows:
        result = dict(row)
        result.pop("rejection_reason", None)
        result["submitted_at"] = datetime.fromisoformat(result["submitted_at"])
        result["stay_date"] = date.fromisoformat(result["stay_date"])
        result["start_time"] = time.fromisoformat(result["start_time"])
        result["expected_departure_time"] = time.fromisoformat(result["expected_departure_time"])
        results.append(result)
    return results

def get_student_request(store_path, reference, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT * FROM requests WHERE reference = ? AND student_id = ? AND parent_reference IS NULL AND end_date IS NULL", (reference, student_id))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return None
    
    result = dict(row)
    result.pop("rejection_reason", None)
    result["submitted_at"] = datetime.fromisoformat(result["submitted_at"])
    result["stay_date"] = date.fromisoformat(result["stay_date"])
    result["start_time"] = time.fromisoformat(result["start_time"])
    result["expected_departure_time"] = time.fromisoformat(result["expected_departure_time"])
    
    return result

