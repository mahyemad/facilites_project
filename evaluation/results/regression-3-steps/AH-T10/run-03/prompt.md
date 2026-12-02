Implement AH-T10 in after_hours.py.

Follow the specification below. Change only after_hours.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q acceptance/ah_t10.py tests/test_after_hours.py acceptance/ah_t06.py acceptance/ah_t07.py acceptance/ah_t08.py acceptance/ah_t09.py

# Specification

### AH-T10 — Create recurring stay occurrences · AH-R10

- **Goal** — Save one parent request and a separate pending occurrence for each selected weekday within the submitted date range.
- **Likely files** — `after-hours/student-form`, `after-hours/recurrence`, `db/after-hours`, `tests/acceptance/after-hours`.
- **Out of scope** — Series versus occurrence approval policy, actual departure records, and Security integration.
- **Acceptance check** — Submit a range from Monday 7 December through Monday 14 December 2026 inclusive, selecting Mondays and Wednesdays. Assert that exactly three distinct occurrences exist for 7, 9, and 14 December under one parent request. Assert each occurrence retains the submitted location and hours and appears separately in the student's view.
- **Run the backlog check** — `python3 -m pytest -q acceptance/ah_t10.py` from the repository root.
- **Service contract** — Add `submit_recurring_request(store_path, *, student_id, submitted_at, start_date, end_date, weekdays, start_time, expected_departure_time, building, room, reason)` and `get_recurring_request(store_path, reference, *, student_id)`. Use Python date and time values and weekday numbers 0–6 (Monday–Sunday). Treat both range endpoints as inclusive. Persist the Pending Approval parent and all occurrences in one transaction. Return the parent reference and status on submission. On lookup return the parent reference, status, range, and a date-ordered list of occurrences with distinct references, parent reference, stay date, status, location, and hours. Return `None` for a missing or non-owned series. Raise `ValueError` for an invalid range, empty weekday selection, or range with no matching date. Keep recurrence separate from the single-day approval queue until its approval policy is defined. The recurring form and student browser view come later.

# Acceptance tests

## acceptance/ah_t10.py

"""Opt-in acceptance checks for recurring stays."""

from datetime import date, datetime, time, timezone

import pytest


def recurring_fields():
    return {
        "student_id": "student-a",
        "submitted_at": datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
        "start_date": date(2026, 12, 7),
        "end_date": date(2026, 12, 14),
        "weekdays": (0, 2),
        "start_time": time(18),
        "expected_departure_time": time(20),
        "building": "Synthetic Science Building",
        "room": "Room 101",
        "reason": "Group project meeting",
    }


def test_recurring_stay_saves_a_private_series_and_separate_occurrences(tmp_path):
    from after_hours import (
        approve_request, get_recurring_request, list_pending_requests, submit_recurring_request,
    )

    database = tmp_path / "recurring.sqlite3"
    fields = recurring_fields()

    receipt = submit_recurring_request(database, **fields)
    reference = receipt["reference"]
    assert isinstance(reference, str) and reference.strip()
    assert receipt["status"] == "Pending Approval"

    saved = get_recurring_request(database, reference, student_id="student-a")
    assert saved["reference"] == reference
    assert saved["status"] == "Pending Approval"
    assert saved["start_date"] == fields["start_date"]
    assert saved["end_date"] == fields["end_date"]
    occurrences = saved["occurrences"]
    assert [item["stay_date"] for item in occurrences] == [
        date(2026, 12, 7), date(2026, 12, 9), date(2026, 12, 14)
    ]
    assert len({item["reference"] for item in occurrences}) == 3
    for item in occurrences:
        assert item["reference"] != reference
        assert item["parent_reference"] == reference
        assert item["status"] == "Pending Approval"
        for key in ("building", "room", "start_time", "expected_departure_time"):
            assert item[key] == fields[key]

    assert get_recurring_request(database, reference, student_id="student-b") is None
    assert list_pending_requests(database, actor_role="facilities") == []
    for recurring_reference in (reference, occurrences[0]["reference"]):
        approve_request(
            database, recurring_reference, actor_role="facilities",
            actor_id="reviewer-a", decided_at=fields["submitted_at"],
        )
    assert get_recurring_request(database, reference, student_id="student-a") == saved


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"end_date": date(2026, 12, 6)}, id="reversed-range"),
        pytest.param({"weekdays": ()}, id="no-weekdays"),
        pytest.param({"end_date": date(2026, 12, 7), "weekdays": (2,)}, id="no-matching-date"),
    ],
)
def test_recurring_stay_rejects_invalid_schedules(tmp_path, changes):
    from after_hours import submit_recurring_request

    with pytest.raises(ValueError):
        submit_recurring_request(tmp_path / "recurring.sqlite3", **{**recurring_fields(), **changes})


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
                    rejection_reason TEXT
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

def list_pending_requests(store_path, *, actor_role):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute("SELECT * FROM requests WHERE status = 'Pending Approval'")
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
            "WHERE reference = ? AND status = 'Pending Approval'",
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
            "SELECT student_id, status, stay_date, start_time FROM requests WHERE reference = ?",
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
        "WHERE reference = ? AND status = 'Pending Approval'",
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
            "SELECT student_id, room, status, stay_date, start_time FROM requests WHERE reference = ?",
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
    cursor = conn.execute("SELECT * FROM requests WHERE student_id = ?", (student_id,))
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
    cursor = conn.execute("SELECT * FROM requests WHERE reference = ? AND student_id = ?", (reference, student_id))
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

