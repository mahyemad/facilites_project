Implement AH-T13 in after_hours.py.

Follow the specification below. Change only after_hours.py. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q acceptance/ah_t13.py tests/test_after_hours.py acceptance/ah_t06.py acceptance/ah_t07.py acceptance/ah_t08.py acceptance/ah_t09.py acceptance/ah_t10.py acceptance/ah_t11.py acceptance/ah_t12.py

# Specification

### AH-T13 — Get dashboard data · AH-R13

- **Goal** — Give Facilities the §14 information in one read-only result.
- **Likely files** — `after_hours.py`.
- **Out of scope** — Faculty, the optional §14 items, charts, exports, and approving or cancelling recurring requests.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t13.py`
- **Service contract** — Add `get_dashboard(store_path, *, actor_role, as_of, stay_date)`. Only the `"facilities"` role can use it. Raise `PermissionError` for any other role. `as_of` must be timezone-aware. Read all the data in one transaction and do not change any requests, history, or notifications. Never include rejection reasons. Return Python date, time, and timezone-aware datetime values in these fields:
  - `status_counts`: the number of single-day requests with each status: Pending Approval, Approved, Rejected, and Cancelled. Include statuses with a count of zero.
  - `by_day`, `by_building`, and `by_reason`: lists of `value` and `count` for single-day requests of every status. Sort days by date. Sort buildings and reasons by highest count, then by value. Ignore spaces at the start and end of building and reason values.
  - `approved_stays`: currently approved single-day requests for `stay_date`, sorted by start time. Include `reference`, `student_id`, `stay_date`, `start_time`, `expected_departure_time`, `building`, and `room`.
  - `upcoming_occurrences`: recurring dates that have not reached their start time at `as_of`, sorted by date and start time. Include the `approved_stays` fields plus `parent_reference` and `status`. Do not include the parent request.
  - `upcoming_cancellations`: cancelled single-day requests that had not reached their start time at `as_of`, with the latest cancellation first. Include the `approved_stays` fields plus `from_status` and `cancelled_at`.

# Acceptance tests

## acceptance/ah_t13.py

"""AH-T13 acceptance checks: Facilities dashboard data."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

import after_hours as service


CAMPUS_TIME = timezone(timedelta(hours=2))
SUBMITTED_AT = datetime(2026, 12, 1, 10, tzinfo=CAMPUS_TIME)
DECIDED_AT = datetime(2026, 12, 1, 12, tzinfo=CAMPUS_TIME)
CANCELLED_AT = datetime(2026, 12, 2, 9, tzinfo=CAMPUS_TIME)
AS_OF = datetime(2026, 12, 5, 12, tzinfo=CAMPUS_TIME)
STAY_DATE = date(2026, 12, 7)
REVIEWER = {"actor_role": "facilities", "actor_id": "reviewer-a", "decided_at": DECIDED_AT}
REJECTION_REASON = "Synthetic internal reason"


def fields(**changes):
    return {
        "stay_date": STAY_DATE,
        "start_time": time(18),
        "expected_departure_time": time(20),
        "building": "Science",
        "room": "Room 101",
        "reason": "Study",
        **changes,
    }


def submit(store, student_id="student-a", **changes):
    return service.submit_request(
        store, student_id=student_id, submitted_at=SUBMITTED_AT, **fields(**changes)
    )["reference"]


def cancel(store, reference, cancelled_at=CANCELLED_AT):
    assert service.cancel_request(
        store, reference, student_id="student-a", cancelled_at=cancelled_at
    )


def dashboard(store, *, actor_role="facilities", as_of=AS_OF, stay_date=STAY_DATE):
    return service.get_dashboard(
        store, actor_role=actor_role, as_of=as_of, stay_date=stay_date
    )


def pairs(groups):
    return [(group["value"], group["count"]) for group in groups]


@pytest.fixture
def populated(tmp_path):
    store = tmp_path / "dashboard.sqlite3"
    refs = {
        "pending": submit(store, stay_date=date(2026, 12, 8), building=" Library "),
        "late": submit(store, start_time=time(18)),
        "early": submit(store, "student-b", start_time=time(17), building="Library", reason=" Lab "),
        "rejected": submit(store),
        "cancelled": submit(store, stay_date=date(2026, 12, 9)),
        "cancelled_later": submit(store, stay_date=date(2026, 12, 8)),
        "past_cancelled": submit(store, stay_date=date(2026, 12, 3)),
        "other_day": submit(store, stay_date=date(2026, 12, 8)),
    }
    for name in ("late", "early", "cancelled", "other_day"):
        assert service.approve_request(store, refs[name], **REVIEWER)
    assert service.reject_request(store, refs["rejected"], reason=REJECTION_REASON, **REVIEWER)
    cancel(store, refs["cancelled"])
    cancel(store, refs["cancelled_later"], CANCELLED_AT + timedelta(hours=1))
    cancel(store, refs["past_cancelled"])
    refs["series"] = service.submit_recurring_request(
        store,
        student_id="student-b",
        submitted_at=SUBMITTED_AT,
        start_date=date(2026, 12, 2),
        end_date=date(2026, 12, 9),
        weekdays=(0, 2),
        start_time=time(18),
        expected_departure_time=time(20),
        building="Recurring Hall",
        room="Room 5",
        reason="Recurring reason",
    )["reference"]
    return store, refs


def test_counts_and_groups_cover_single_day_requests(populated):
    store, _ = populated
    result = dashboard(store)

    assert result["status_counts"] == {
        "Pending Approval": 1, "Approved": 3, "Rejected": 1, "Cancelled": 3,
    }
    assert pairs(result["by_day"]) == [
        (date(2026, 12, 3), 1), (date(2026, 12, 7), 3),
        (date(2026, 12, 8), 3), (date(2026, 12, 9), 1),
    ]
    assert pairs(result["by_building"]) == [("Science", 6), ("Library", 2)]
    assert pairs(result["by_reason"]) == [("Study", 7), ("Lab", 1)]


def test_equal_groups_are_sorted_by_value(tmp_path):
    store = tmp_path / "ties.sqlite3"
    for value in ("Beta", "Alpha"):
        submit(store, building=value, reason=value)
    result = dashboard(store)
    for group in ("by_building", "by_reason"):
        assert pairs(result[group]) == [("Alpha", 1), ("Beta", 1)]


def test_approved_stays_match_the_selected_date(populated):
    store, refs = populated
    stays = dashboard(store)["approved_stays"]

    assert [stay["reference"] for stay in stays] == [refs["early"], refs["late"]]
    expected = {
        "student_id": "student-b",
        "stay_date": STAY_DATE,
        "start_time": time(17),
        "expected_departure_time": time(20),
        "building": "Library",
        "room": "Room 101",
    }
    assert {name: stays[0][name] for name in expected} == expected
    other = dashboard(store, stay_date=date(2026, 12, 8))["approved_stays"]
    assert [stay["reference"] for stay in other] == [refs["other_day"]]


def test_stay_needing_reapproval_is_not_listed_as_approved(populated):
    store, refs = populated
    service.edit_request(
        store, refs["late"], student_id="student-a", edited_at=AS_OF, **fields(room="Room 204")
    )
    result = dashboard(store)
    assert [stay["reference"] for stay in result["approved_stays"]] == [refs["early"]]
    assert result["status_counts"]["Pending Approval"] == 2
    assert result["status_counts"]["Approved"] == 2


def test_upcoming_recurring_dates_stop_at_their_start_time(populated):
    store, refs = populated
    items = dashboard(store)["upcoming_occurrences"]

    assert [item["stay_date"] for item in items] == [date(2026, 12, 7), date(2026, 12, 9)]
    for item in items:
        assert item["reference"] != refs["series"]
        assert item["parent_reference"] == refs["series"]
        assert item["student_id"] == "student-b"
        assert item["status"] == "Pending Approval"
        assert item["start_time"] == time(18)
        assert item["expected_departure_time"] == time(20)
        assert (item["building"], item["room"]) == ("Recurring Hall", "Room 5")

    start = datetime(2026, 12, 7, 18, tzinfo=CAMPUS_TIME)
    just_before = dashboard(store, as_of=start - timedelta(minutes=1))["upcoming_occurrences"]
    at_start = dashboard(store, as_of=start)["upcoming_occurrences"]
    assert [item["stay_date"] for item in just_before] == [date(2026, 12, 7), date(2026, 12, 9)]
    assert [item["stay_date"] for item in at_start] == [date(2026, 12, 9)]


def test_upcoming_cancellations_show_the_latest_first(populated):
    store, refs = populated
    items = dashboard(store)["upcoming_cancellations"]

    assert [
        (item["reference"], item["from_status"], item["cancelled_at"]) for item in items
    ] == [
        (refs["cancelled_later"], "Pending Approval", CANCELLED_AT + timedelta(hours=1)),
        (refs["cancelled"], "Approved", CANCELLED_AT),
    ]
    assert items[1]["student_id"] == "student-a"
    assert items[1]["stay_date"] == date(2026, 12, 9)
    assert items[1]["start_time"] == time(18)
    assert items[1]["expected_departure_time"] == time(20)
    assert (items[1]["building"], items[1]["room"]) == ("Science", "Room 101")
    at_start = dashboard(store, as_of=datetime(2026, 12, 8, 18, tzinfo=CAMPUS_TIME))
    assert [item["reference"] for item in at_start["upcoming_cancellations"]] == [refs["cancelled"]]


def test_dashboard_is_read_only_and_hides_rejection_reasons(populated):
    store, refs = populated

    def saved_data():
        return (
            [service.get_request(store, ref) for ref in refs.values()],
            [service.get_request_history(store, ref, actor_role="facilities")
             for ref in refs.values()],
            [service.list_student_notifications(store, student_id=student)
             for student in ("student-a", "student-b")],
        )

    before = saved_data()
    assert REJECTION_REASON not in repr(dashboard(store))
    assert saved_data() == before


def test_empty_dashboard_includes_zero_counts(tmp_path):
    result = dashboard(tmp_path / "empty.sqlite3")
    assert result["status_counts"] == {
        "Pending Approval": 0, "Approved": 0, "Rejected": 0, "Cancelled": 0,
    }
    for name in (
        "by_day", "by_building", "by_reason", "approved_stays",
        "upcoming_occurrences", "upcoming_cancellations",
    ):
        assert result[name] == []


def test_dashboard_requires_facilities_and_a_timezone(tmp_path):
    store = tmp_path / "access.sqlite3"
    with pytest.raises(PermissionError):
        dashboard(store, actor_role="student")
    with pytest.raises(ValueError):
        dashboard(store, as_of=datetime(2026, 12, 5, 12))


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
                    end_date DATE,
                    version INTEGER NOT NULL DEFAULT 1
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
            if "version" not in columns:
                conn.execute("ALTER TABLE requests ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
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

def approve_request(store_path, reference, *, actor_role, actor_id, decided_at, expected_version=None):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")

    timestamp = _campus_timestamp(decided_at).isoformat()
    # Compare as text so invalid or very large form values simply do not match.
    version = None if expected_version is None else str(expected_version)
    with closing(_get_db(store_path)) as conn, conn:
        cursor = conn.execute(
            "UPDATE requests SET status = 'Approved', decision_maker_id = ?, decided_at = ? "
            "WHERE reference = ? AND status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL "
            "AND (? IS NULL OR CAST(version AS TEXT) = ?)",
            (actor_id, timestamp, reference, version, version),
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


def reject_request(store_path, reference, *, actor_role, actor_id, decided_at, reason, expected_version=None):
    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    
    timestamp = _campus_timestamp(decided_at).isoformat()
    # Compare as text so invalid or very large form values simply do not match.
    version = None if expected_version is None else str(expected_version)
    with closing(_get_db(store_path)) as conn, conn:
        cursor = conn.execute(
            "UPDATE requests SET status = 'Rejected', decision_maker_id = ?, decided_at = ?, rejection_reason = ? "
            "WHERE reference = ? AND status = 'Pending Approval' AND parent_reference IS NULL AND end_date IS NULL "
            "AND (? IS NULL OR CAST(version AS TEXT) = ?)",
            (actor_id, timestamp, reason, reference, version, version),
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
            "building = ?, room = ?, reason = ?, status = ?, decision_maker_id = ?, decided_at = ?, "
            "version = version + 1 "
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
        conn.execute("UPDATE requests SET room = ?, version = version + 1 WHERE reference = ?", (room, reference))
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

