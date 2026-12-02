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

def get_dashboard(store_path, *, actor_role, as_of, stay_date):

    if actor_role != "facilities":
        raise PermissionError("Unauthorized")
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    as_of_utc = as_of.astimezone(timezone.utc)

    with closing(_get_db(store_path)) as conn:
        conn.row_factory = sqlite3.Row
        
        # 1. Status counts
        statuses = ["Pending Approval", "Approved", "Rejected", "Cancelled"]
        rows = conn.execute("SELECT status, count(*) FROM requests WHERE parent_reference IS NULL AND end_date IS NULL GROUP BY status").fetchall()
        status_counts = {s: 0 for s in statuses}
        for row in rows:
            if row[0] in status_counts:
                status_counts[row[0]] = row[1]
        
        # 2. Groupings
        def get_groups(column):
            sql = f"SELECT {column}, count(*) FROM requests WHERE parent_reference IS NULL AND end_date IS NULL GROUP BY {column} ORDER BY count(*) DESC, {column} ASC"
            results = []
            for row in conn.execute(sql):
                val = row[0].strip()
                count = row[1]
                if not results or results[-1]["value"] != val:
                    results.append({"value": val, "count": count})
                else:
                    results[-1]["count"] += count
            
            # Re-sort if we merged some
            results.sort(key=lambda x: (-x["count"], x["value"]))
            return results

        # For by_day we need all statuses for non-recurring single-day
        by_day_data = conn.execute("SELECT stay_date, count(*) FROM requests WHERE parent_reference IS NULL AND end_date IS NULL GROUP BY stay_date ORDER BY stay_date").fetchall()
        by_day = [{"value": date.fromisoformat(row[0]), "count": row[1]} for row in by_day_data]
        by_building = get_groups("building")
        by_reason = get_groups("reason")

        # 3. Approved stays
        approved_stays = []
        rows = conn.execute("SELECT * FROM requests WHERE status = 'Approved' AND parent_reference IS NULL AND end_date IS NULL AND stay_date = ? ORDER BY start_time", (stay_date.isoformat(),)).fetchall()
        for row in rows:
            r = dict(row)
            approved_stays.append({
                "reference": r["reference"],
                "student_id": r["student_id"],
                "stay_date": date.fromisoformat(r["stay_date"]),
                "start_time": time.fromisoformat(r["start_time"]),
                "expected_departure_time": time.fromisoformat(r["expected_departure_time"]),
                "building": r["building"],
                "room": r["room"],
            })

        # 4. Upcoming occurrences
        upcoming_occurrences = []
        rows = conn.execute("SELECT * FROM requests WHERE parent_reference IS NOT NULL AND status = 'Pending Approval'").fetchall()
        for row in rows:
            r = dict(row)
            d = date.fromisoformat(r["stay_date"])
            t = time.fromisoformat(r["start_time"])
            if as_of_utc < datetime.combine(d, t, tzinfo=CAMPUS_TIME).astimezone(timezone.utc):
                upcoming_occurrences.append({
                    "reference": r["reference"],
                    "parent_reference": r["parent_reference"],
                    "student_id": r["student_id"],
                    "stay_date": d,
                    "start_time": t,
                    "expected_departure_time": time.fromisoformat(r["expected_departure_time"]),
                    "building": r["building"],
                    "room": r["room"],
                    "status": r["status"],
                })
        upcoming_occurrences.sort(key=lambda x: (x["stay_date"], x["start_time"]))

        # 5. Upcoming cancellations
        upcoming_cancellations = []
        # Need history for cancelled_at and from_status
        rows = conn.execute("SELECT r.*, h.from_status, h.decided_at as cancelled_at FROM requests r JOIN request_history h ON r.reference = h.reference WHERE r.status = 'Cancelled' AND h.to_status = 'Cancelled'").fetchall()
        for row in rows:
            r = dict(row)
            d = date.fromisoformat(r["stay_date"])
            t = time.fromisoformat(r["start_time"])
            if as_of_utc < datetime.combine(d, t, tzinfo=CAMPUS_TIME).astimezone(timezone.utc):
                upcoming_cancellations.append({
                    "reference": r["reference"],
                    "student_id": r["student_id"],
                    "stay_date": d,
                    "start_time": t,
                    "expected_departure_time": time.fromisoformat(r["expected_departure_time"]),
                    "building": r["building"],
                    "room": r["room"],
                    "from_status": r["from_status"],
                    "cancelled_at": datetime.fromisoformat(r["cancelled_at"]),
                })
        upcoming_cancellations.sort(key=lambda x: x["cancelled_at"], reverse=True)

    return {
        "status_counts": status_counts,
        "by_day": by_day,
        "by_building": by_building,
        "by_reason": by_reason,
        "approved_stays": approved_stays,
        "upcoming_occurrences": upcoming_occurrences,
        "upcoming_cancellations": upcoming_cancellations,
    }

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
