Implement AH-T12 in after_hours.py.

Follow the specification below. Change only after_hours.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q acceptance/ah_t12.py tests/test_after_hours.py acceptance/ah_t06.py acceptance/ah_t07.py acceptance/ah_t08.py acceptance/ah_t09.py acceptance/ah_t10.py acceptance/ah_t11.py

# Specification

### AH-T12 — Block decisions on outdated details · AH-R03, AH-R06, AH-R09 · CR-18

- **Source** — §6 says Facilities should "Open the full request details and approve or reject" and "Review edits to approved requests". A decision must therefore apply to the details Facilities reviewed. The PDF does not say how to do this, so the version check is our design.
- **Goal** — Stop Facilities from approving or rejecting a request whose details changed after they opened the queue.
- **Likely files** — `after_hours.py`.
- **Out of scope** — Live page updates, locking requests during review, and recurring requests.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t12.py`
- **Service contract** — Add a `version` number to each request, starting at 1. Increase it by 1 in the same transaction whenever `edit_request` or `edit_request_room` saves a change. Failed edits, and `edit_request` calls that change nothing, keep the same version. Include `version` in `get_request` and `list_pending_requests` results. Add `expected_version=None` to `approve_request` and `reject_request`. If it is provided, check it in the same database update that saves the decision. If it does not match, return `False` without changing the request, history, or notifications. Calls without a version must still work as before. When upgrading, keep existing requests and give them version 1.


# Acceptance tests

## acceptance/ah_t12.py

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


# Current after_hours.py

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, date, time, timezone
from zoneinfo import ZoneInfo

CAMPUS_TIME = ZoneInfo("Africa/Cairo")
CHANGEABLE_STATUSES = ("Pending Approval", "Approved")
REAPPROVAL_FIELDS = {"stay_date", "start_time", "expected_departure_time", "building", "room"}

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
                    status TEXT,
                    event TEXT,
                    created_at TIMESTAMP
                )
                """
            )
            notification_columns = {
                column[1] for column in conn.execute("PRAGMA table_info(student_notifications)")
            }
            if "event" not in notification_columns:
                conn.execute("ALTER TABLE student_notifications ADD COLUMN event TEXT")
            if "created_at" not in notification_columns:
                conn.execute("ALTER TABLE student_notifications ADD COLUMN created_at TIMESTAMP")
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
                    new_room TEXT,
                    changes TEXT
                )
                """
            )
            history_columns = {column[1] for column in conn.execute("PRAGMA table_info(request_history)")}
            if "old_room" not in history_columns:
                conn.execute("ALTER TABLE request_history ADD COLUMN old_room TEXT")
            if "new_room" not in history_columns:
                conn.execute("ALTER TABLE request_history ADD COLUMN new_room TEXT")
            if "changes" not in history_columns:
                conn.execute("ALTER TABLE request_history ADD COLUMN changes TEXT")
    except Exception:
        conn.close()
        raise
    return conn

def _campus_timestamp(value):
    if value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    return value.astimezone(CAMPUS_TIME)


def _has_started(request, now):
    stay_date, start_time = request["stay_date"], request["start_time"]
    if isinstance(stay_date, str):
        stay_date = date.fromisoformat(stay_date)
    if isinstance(start_time, str):
        start_time = time.fromisoformat(start_time)
    start = datetime.combine(stay_date, start_time, tzinfo=CAMPUS_TIME)
    return now.astimezone(timezone.utc) >= start.astimezone(timezone.utc)


def can_change_request(request, now):
    now = _campus_timestamp(now)
    return request["status"] in CHANGEABLE_STATUSES and not _has_started(request, now)


def _add_notification(conn, reference, event, created_at):
    """Notify the owner, using the request's current status."""
    conn.execute(
        "INSERT INTO student_notifications (student_id, reference, status, event, created_at) "
        "SELECT student_id, reference, status, ?, ? FROM requests WHERE reference = ?",
        (event, created_at, reference),
    )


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

    with closing(_get_db(store_path)) as conn, conn:
        conn.execute(
            "INSERT INTO requests (reference, student_id, submitted_at, stay_date, start_time, expected_departure_time, building, room, reason, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, student_id, submitted_at.isoformat(), stay_date.isoformat(),
             start_time.isoformat(), expected_departure_time.isoformat(), building, room, reason, status)
        )
        _add_notification(conn, reference, "Submitted", submitted_at.isoformat())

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
        _add_notification(conn, reference, "Approved", timestamp)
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
            return False
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
        if row["status"] not in CHANGEABLE_STATUSES:
            return False
        if _has_started(row, cancelled_at):
            raise ValueError("Cannot cancel at or after start time")

        conn.execute("UPDATE requests SET status = 'Cancelled' WHERE reference = ?", (reference,))
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status) "
            "VALUES (?, ?, ?, ?, ?)",
            (reference, student_id, _campus_timestamp(cancelled_at).isoformat(), row["status"], "Cancelled"),
        )
        return True


def reject_request(store_path, reference, *, actor_role, actor_id, decided_at, reason):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    
    timestamp = _campus_timestamp(decided_at).isoformat()
    with closing(_get_db(store_path)) as conn, conn:
        cursor = conn.execute(
            "UPDATE requests SET status = 'Rejected', decision_maker_id = ?, decided_at = ?, rejection_reason = ? "
            "WHERE reference = ? AND status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL",
            (actor_id, timestamp, reason, reference),
        )
        if cursor.rowcount == 0:
            return False
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status) "
            "VALUES (?, ?, ?, ?, ?)",
            (reference, actor_id, timestamp, "Pending Approval", "Rejected"),
        )
        _add_notification(conn, reference, "Rejected", timestamp)
        return True


def edit_request(store_path, reference, *, student_id, edited_at, stay_date, start_time,
                 expected_departure_time, building, room, reason):
    edited_at = _campus_timestamp(edited_at)
    with closing(_get_db(store_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM requests WHERE reference = ? AND parent_reference IS NULL AND end_date IS NULL",
            (reference,),
        ).fetchone()
        if row is None:
            return None
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
        if row["status"] not in CHANGEABLE_STATUSES:
            return None
        if _has_started(row, edited_at):
            raise ValueError("started")

        stay_date = _validate_request(
            stay_date, start_time, expected_departure_time, building, room, reason, edited_at
        )
        new = {
            "stay_date": stay_date.isoformat(),
            "start_time": start_time.isoformat(),
            "expected_departure_time": expected_departure_time.isoformat(),
            "building": building,
            "room": room,
            "reason": reason,
        }
        old = {field: row[field] for field in new}
        # Older rows may store times without seconds, so compare them as time values.
        for field in ("start_time", "expected_departure_time"):
            old[field] = time.fromisoformat(old[field]).isoformat()
        changes = {
            field: {"old": old[field], "new": value}
            for field, value in new.items() if old[field] != value
        }
        if not changes:
            return row["status"]

        needs_reapproval = row["status"] == "Approved" and not REAPPROVAL_FIELDS.isdisjoint(changes)
        status = "Pending Approval" if needs_reapproval else row["status"]
        conn.execute(
            "UPDATE requests SET stay_date = ?, start_time = ?, expected_departure_time = ?, "
            "building = ?, room = ?, reason = ?, status = ?, decision_maker_id = ?, decided_at = ? "
            "WHERE reference = ?",
            (*new.values(), status,
             None if needs_reapproval else row["decision_maker_id"],
             None if needs_reapproval else row["decided_at"], reference),
        )
        timestamp = edited_at.isoformat()
        room_change = changes.get("room", {"old": None, "new": None})
        conn.execute(
            "INSERT INTO request_history "
            "(reference, actor_id, decided_at, from_status, to_status, old_room, new_room, changes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, student_id, timestamp, row["status"], status,
             room_change["old"], room_change["new"], json.dumps(changes)),
        )
        _add_notification(
            conn, reference, "Reapproval required" if needs_reapproval else "Changed", timestamp
        )
        return status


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

        if _has_started(row, edited_at):
            raise ValueError("Edit at or after start")

        old_room = row["room"]
        conn.execute("UPDATE requests SET room = ? WHERE reference = ?", (room, reference))
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status, old_room, new_room, changes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, student_id, _campus_timestamp(edited_at).isoformat(), "Pending Approval", "Pending Approval", old_room, room,
             json.dumps({"room": {"old": old_room, "new": room}})),
        )
        _add_notification(conn, reference, "Changed", _campus_timestamp(edited_at).isoformat())

def get_request_history(store_path, reference, *, actor_role):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
        
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM request_history WHERE reference = ? ORDER BY rowid", (reference,)).fetchall()
    conn.close()
    
    results = []
    for row in rows:
        result = dict(row)
        result["decided_at"] = datetime.fromisoformat(result["decided_at"])
        result["changes"] = json.loads(result["changes"]) if result["changes"] else None
        results.append(result)
    return results

def list_student_notifications(store_path, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT reference, status, event, created_at FROM student_notifications WHERE student_id = ? ORDER BY id", (student_id,))
    rows = cursor.fetchall()
    conn.close()
    results = []
    for row in rows:
        result = dict(row)
        if result["created_at"]:
            result["created_at"] = datetime.fromisoformat(result["created_at"])
        results.append(result)
    return results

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

