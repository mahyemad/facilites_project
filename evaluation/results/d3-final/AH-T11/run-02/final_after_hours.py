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
                    status TEXT,
                    event TEXT,
                    created_at TIMESTAMP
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
            notif_columns = {column[1] for column in conn.execute("PRAGMA table_info(student_notifications)")}
            if "event" not in notif_columns:
                conn.execute("ALTER TABLE student_notifications ADD COLUMN event TEXT")
            if "created_at" not in notif_columns:
                conn.execute("ALTER TABLE student_notifications ADD COLUMN created_at TIMESTAMP")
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
    conn.execute(
        "INSERT INTO student_notifications (student_id, reference, status, event, created_at) VALUES (?, ?, ?, ?, ?)",
        (student_id, reference, status, "Submitted", submitted_at.isoformat())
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
            "INSERT INTO student_notifications (student_id, reference, status, event, created_at) "
            "SELECT student_id, reference, 'Approved', 'Approved', ? FROM requests WHERE reference = ?",
            (timestamp, reference),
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
            return False
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
        if row["status"] not in ("Pending Approval", "Approved"):
            return False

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
        return True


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
            "INSERT INTO student_notifications (student_id, reference, status, event, created_at) VALUES (?, ?, ?, ?, ?)",
            (student_id, reference, "Rejected", "Rejected", _campus_timestamp(decided_at).isoformat())
        )
        
    conn.commit()
    conn.close()
    return rejected

def can_change_request(request, now):
    if request["status"] not in ("Pending Approval", "Approved"):
        return False
    start = datetime.combine(
        request["stay_date"],
        request["start_time"],
        tzinfo=CAMPUS_TIME,
    )
    return now.astimezone(timezone.utc) < start.astimezone(timezone.utc)

def edit_request(store_path, reference, *, student_id, edited_at, stay_date, start_time, expected_departure_time, building, room, reason):
    import json
    if edited_at.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    edited_at_campus = _campus_timestamp(edited_at)
    
    with closing(_get_db(store_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM requests WHERE reference = ? AND parent_reference IS NULL AND end_date IS NULL",
            (reference,),
        ).fetchone()
        
        if row is None or row["status"] not in ("Pending Approval", "Approved"):
            return None
        if row["student_id"] != student_id:
            raise PermissionError("Unauthorized")
            
        start = datetime.combine(
            date.fromisoformat(row["stay_date"]),
            time.fromisoformat(row["start_time"]),
            tzinfo=CAMPUS_TIME,
        )
        if edited_at_campus.astimezone(timezone.utc) >= start.astimezone(timezone.utc):
            raise ValueError("started")
            
        new_stay_date = _validate_request(stay_date, start_time, expected_departure_time, building, room, reason, edited_at_campus)
        
        old_values = {
            "stay_date": row["stay_date"],
            "start_time": row["start_time"],
            "expected_departure_time": row["expected_departure_time"],
            "building": row["building"],
            "room": row["room"],
            "reason": row["reason"],
        }
        new_values = {
            "stay_date": new_stay_date.isoformat(),
            "start_time": start_time.isoformat(),
            "expected_departure_time": expected_departure_time.isoformat(),
            "building": building,
            "room": room,
            "reason": reason,
        }
        
        changes = {}
        for k, v in new_values.items():
            if v != old_values[k]:
                changes[k] = {"old": old_values[k], "new": v}
        
        if not changes:
            return row["status"]
            
        new_status = row["status"]
        reapproval_fields = {"stay_date", "start_time", "expected_departure_time", "building", "room"}
        if row["status"] == "Approved" and any(f in changes for f in reapproval_fields):
            new_status = "Pending Approval"
            conn.execute(
                "UPDATE requests SET status = ?, decision_maker_id = NULL, decided_at = NULL, "
                "stay_date = ?, start_time = ?, expected_departure_time = ?, building = ?, room = ?, reason = ? "
                "WHERE reference = ?",
                (new_status, new_values["stay_date"], new_values["start_time"], new_values["expected_departure_time"], 
                 new_values["building"], new_values["room"], new_values["reason"], reference)
            )
            event = "Reapproval required"
        else:
            conn.execute(
                "UPDATE requests SET status = ?, stay_date = ?, start_time = ?, expected_departure_time = ?, building = ?, room = ?, reason = ? "
                "WHERE reference = ?",
                (new_status, new_values["stay_date"], new_values["start_time"], new_values["expected_departure_time"], 
                 new_values["building"], new_values["room"], new_values["reason"], reference)
            )
            event = "Changed"
            
        history_vals = {
            "reference": reference,
            "actor_id": student_id,
            "decided_at": edited_at_campus.isoformat(),
            "from_status": row["status"],
            "to_status": new_status,
            "changes": json.dumps(changes),
            "old_room": row["room"] if "room" in changes else None,
            "new_room": room if "room" in changes else None,
        }
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status, changes, old_room, new_room) "
            "VALUES (:reference, :actor_id, :decided_at, :from_status, :to_status, :changes, :old_room, :new_room)",
            history_vals
        )
        conn.execute(
            "INSERT INTO student_notifications (student_id, reference, status, event, created_at) VALUES (?, ?, ?, ?, ?)",
            (student_id, reference, new_status, event, edited_at_campus.isoformat())
        )
        
        return new_status

def edit_request_room(store_path, reference, *, student_id, room, edited_at):
    import json
    if not isinstance(room, str) or not room.strip():
        raise ValueError("room")
    if edited_at.utcoffset() is None:
        raise ValueError("Edit time must be timezone-aware")
    edited_at_campus = _campus_timestamp(edited_at)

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
        if edited_at_campus.astimezone(timezone.utc) >= start.astimezone(timezone.utc):
            raise ValueError("Edit at or after start")

        old_room = row["room"]
        if old_room == room:
            return

        conn.execute("UPDATE requests SET room = ? WHERE reference = ?", (room, reference))
        changes = json.dumps({"room": {"old": old_room, "new": room}})
        conn.execute(
            "INSERT INTO request_history (reference, actor_id, decided_at, from_status, to_status, old_room, new_room, changes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, student_id, edited_at_campus.isoformat(), "Pending Approval", "Pending Approval", old_room, room, changes),
        )
        conn.execute(
            "INSERT INTO student_notifications (student_id, reference, status, event, created_at) VALUES (?, ?, ?, ?, ?)",
            (student_id, reference, "Pending Approval", "Changed", edited_at_campus.isoformat())
        )

def get_request_history(store_path, reference, *, actor_role):
    import json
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
        result["changes"] = json.loads(result["changes"]) if result.get("changes") else None
        results.append(result)
    return results

def list_student_notifications(store_path, *, student_id):
    conn = _get_db(store_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.execute(
        "SELECT reference, status, event, created_at FROM student_notifications WHERE student_id = ? ORDER BY rowid",
        (student_id,)
    )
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
