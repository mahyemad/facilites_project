Implement AH-T04 in after_hours.py.

Follow the specification below. Change only after_hours.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q tests/test_after_hours.py acceptance/ah_t07.py acceptance/ah_t10.py

# Specification

### AH-T04 — Show the owner's saved decision · AH-R04

- **Goal** — Show the student's request and current status in My Requests and enforce ownership on both list and detail reads.
- **Likely files** — `after-hours/my-requests`, `after-hours/requests`, `tests/acceptance/after-hours`.
- **Out of scope** — Notifications and administrative reporting.
- **Acceptance check** — As Student A, submit a request and see Pending Approval in My Requests. Approve it as Facilities, sign back in as A, and assert the same reference now shows Approved after reload. Sign in as Student B and assert A's request is absent from the list and its direct detail URL returns no request data.

- **Run the service check** — `python3 -m pytest -q tests/test_after_hours.py`. The browser view and authenticated session come with the app.
- **Service contract** — Add `list_student_requests(store_path, *, student_id)` and `get_student_request(store_path, reference, *, student_id)`. Return only records owned by the supplied student ID, with the current saved status. Return `None` from the detail function for unknown references and references owned by another student. The app must supply the signed-in student's ID from the session. Preserve the existing internal service functions.

# Acceptance tests

## tests/test_after_hours.py

"""Acceptance checks for submitting and validating a single-day request."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone, timedelta
from importlib.util import find_spec

import pytest


DECIDED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)


def test_single_day_request_is_saved_with_a_unique_pending_reference(tmp_path):
    if find_spec("after_hours") is None:
        pytest.fail("AH-T01 requires an after_hours module with submit_request and get_request.")

    from after_hours import get_request, submit_request

    store_path = tmp_path / "after-hours.sqlite3"
    submitted_at = datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=2)))
    fields = {
        "stay_date": date(2026, 12, 7),
        "start_time": time(18, 0),
        "expected_departure_time": time(20, 0),
        "building": "Synthetic Science Building",
        "room": "Room 101",
        "reason": "Group project meeting",
    }

    receipt = submit_request(
        store_path, student_id="student-a", submitted_at=submitted_at, **fields
    )

    reference = receipt["reference"]
    assert isinstance(reference, str) and reference.strip()
    assert receipt["status"] == "Pending Approval"

    saved = get_request(store_path, reference)
    assert saved is not None
    assert saved["reference"] == reference
    assert saved["student_id"] == "student-a"
    assert saved["submitted_at"] == submitted_at
    assert saved["status"] == "Pending Approval"
    for field, expected in fields.items():
        assert saved[field] == expected, field

    next_date = date(2026, 12, 8)
    second = submit_request(
        store_path,
        student_id="student-a",
        submitted_at=submitted_at,
        **{**fields, "stay_date": next_date},
    )

    assert second["reference"] != reference
    assert get_request(store_path, reference)["stay_date"] == fields["stay_date"]
    assert get_request(store_path, second["reference"])["stay_date"] == next_date


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        pytest.param("room", "", id="missing-room"),
        pytest.param("reason", "   ", id="missing-reason"),
        pytest.param("stay_date", "2026-02-30", id="nonexistent-date"),
        pytest.param("expected_departure_time", time(17, 0), id="departure-before-start"),
    ],
)
def test_invalid_request_reports_the_field_and_saves_no_record(tmp_path, field, invalid_value):
    from after_hours import submit_request

    store_path = tmp_path / "after-hours.sqlite3"
    fields = {
        "student_id": "student-a",
        "submitted_at": datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
        "stay_date": date(2026, 12, 7),
        "start_time": time(18, 0),
        "expected_departure_time": time(20, 0),
        "building": "Synthetic Science Building",
        "room": "Room 101",
        "reason": "Group project meeting",
    }
    existing = submit_request(store_path, **fields)

    with pytest.raises(ValueError, match=field):
        submit_request(store_path, **{**fields, field: invalid_value})

    with closing(sqlite3.connect(store_path)) as connection:
        assert connection.execute("SELECT reference FROM requests").fetchall() == [
            (existing["reference"],)
        ]


@pytest.fixture
def pending_request(tmp_path):
    from after_hours import submit_request

    store_path = tmp_path / "after-hours.sqlite3"
    receipt = submit_request(
        store_path,
        student_id="student-a",
        submitted_at=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
        stay_date=date(2026, 12, 7),
        start_time=time(18, 0),
        expected_departure_time=time(20, 0),
        building="Synthetic Science Building",
        room="Room 101",
        reason="Group project meeting",
    )
    return store_path, receipt["reference"]


def test_facilities_approves_a_pending_request(pending_request):
    from after_hours import approve_request, get_request, list_pending_requests

    store_path, reference = pending_request
    pending = list_pending_requests(store_path, actor_role="facilities")
    assert [request["reference"] for request in pending] == [reference]

    approve_request(
        store_path, reference, actor_role="facilities", actor_id="reviewer-a", decided_at=DECIDED_AT
    )

    assert get_request(store_path, reference)["status"] == "Approved"
    assert list_pending_requests(store_path, actor_role="facilities") == []


def test_student_cannot_review_or_approve_a_pending_request(pending_request):
    from after_hours import approve_request, get_request, list_pending_requests

    store_path, reference = pending_request
    with pytest.raises(PermissionError):
        list_pending_requests(store_path, actor_role="student")
    with pytest.raises(PermissionError):
        approve_request(
            store_path, reference, actor_role="student", actor_id="student-a", decided_at=DECIDED_AT
        )
    assert get_request(store_path, reference)["status"] == "Pending Approval"


def test_owner_sees_the_saved_approval_in_list_and_detail(pending_request):
    from after_hours import approve_request, get_student_request, list_student_requests

    store_path, reference = pending_request
    requests = list_student_requests(store_path, student_id="student-a")
    assert [(request["reference"], request["status"]) for request in requests] == [
        (reference, "Pending Approval")
    ]

    approve_request(
        store_path, reference, actor_role="facilities", actor_id="reviewer-a", decided_at=DECIDED_AT
    )

    requests = list_student_requests(store_path, student_id="student-a")
    assert [(request["reference"], request["status"]) for request in requests] == [
        (reference, "Approved")
    ]
    detail = get_student_request(store_path, reference, student_id="student-a")
    assert detail["reference"] == reference
    assert detail["status"] == "Approved"


def test_other_student_cannot_see_private_request_in_list_or_detail(pending_request):
    from after_hours import get_student_request, list_student_requests

    store_path, reference = pending_request
    assert list_student_requests(store_path, student_id="student-b") == []
    assert get_student_request(store_path, reference, student_id="student-b") is None
    assert get_student_request(store_path, "unknown-reference", student_id="student-a") is None


def test_approval_records_reviewer_time_and_one_status_transition(pending_request):
    from after_hours import approve_request, get_request, get_request_history

    store_path, reference = pending_request
    approve_request(
        store_path, reference, actor_role="facilities", actor_id="reviewer-a", decided_at=DECIDED_AT
    )
    approve_request(
        store_path,
        reference,
        actor_role="facilities",
        actor_id="reviewer-b",
        decided_at=DECIDED_AT + timedelta(minutes=5),
    )

    saved = get_request(store_path, reference)
    assert saved["status"] == "Approved"
    assert saved["decision_maker_id"] == "reviewer-a"
    assert saved["decided_at"] == DECIDED_AT

    history = get_request_history(store_path, reference, actor_role="facilities")
    assert len(history) == 1
    assert {
        field: history[0][field]
        for field in ("reference", "actor_id", "decided_at", "from_status", "to_status")
    } == {
        "reference": reference,
        "actor_id": "reviewer-a",
        "decided_at": DECIDED_AT,
        "from_status": "Pending Approval",
        "to_status": "Approved",
    }
    with pytest.raises(PermissionError):
        get_request_history(store_path, reference, actor_role="student")


def test_approval_upgrades_an_existing_database(tmp_path):
    from after_hours import approve_request, get_request

    store_path = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(store_path)) as connection, connection:
        connection.execute(
            "CREATE TABLE requests (reference TEXT PRIMARY KEY, student_id TEXT, "
            "submitted_at TIMESTAMP, stay_date DATE, start_time TIME, "
            "expected_departure_time TIME, building TEXT, room TEXT, reason TEXT, status TEXT)"
        )
        connection.execute(
            "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy", "student-a", "2026-12-01T10:00:00+00:00", "2026-12-07",
             "18:00", "20:00", "Test building", "Room 101", "Test reason", "Pending Approval"),
        )

    approve_request(
        store_path, "legacy", actor_role="facilities", actor_id="reviewer-a", decided_at=DECIDED_AT
    )

    saved = get_request(store_path, "legacy")
    assert saved["student_id"] == "student-a"
    assert saved["status"] == "Approved"
    assert saved["decision_maker_id"] == "reviewer-a"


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

