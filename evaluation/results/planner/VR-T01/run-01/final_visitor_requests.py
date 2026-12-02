import sqlite3
import uuid
from datetime import datetime, date, time
from zoneinfo import ZoneInfo

def _ensure_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visitor_requests (
            reference TEXT PRIMARY KEY,
            student_id TEXT,
            submitted_at TEXT,
            visitor_name TEXT,
            visit_date TEXT,
            expected_arrival_time TEXT,
            expected_departure_time TEXT,
            reason TEXT,
            status TEXT
        )
    """)

def submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    if not visitor_name or not visitor_name.strip():
        raise ValueError("visitor_name")
    if not reason or not reason.strip():
        raise ValueError("reason")
    if expected_arrival_time is None:
        raise ValueError("expected_arrival_time")
    if expected_departure_time is None:
        raise ValueError("expected_departure_time")
    if expected_departure_time <= expected_arrival_time:
        raise ValueError("expected_departure_time")
    if submitted_at.tzinfo is None:
        raise ValueError("submitted_at")
    
    if isinstance(visit_date, str):
        try:
            visit_date_obj = date.fromisoformat(visit_date)
        except ValueError:
            raise ValueError("visit_date")
    else:
        visit_date_obj = visit_date
    
    cairo_now = submitted_at.astimezone(ZoneInfo("Africa/Cairo"))
    if visit_date_obj < cairo_now.date():
        raise ValueError("visit_date")

    with sqlite3.connect(store_path) as conn:
        _ensure_db(conn)
        reference = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reference,
                student_id,
                submitted_at.isoformat(),
                visitor_name,
                visit_date_obj.isoformat(),
                expected_arrival_time.isoformat(),
                expected_departure_time.isoformat(),
                reason,
                "Pending Review"
            )
        )
    return {"reference": reference, "status": "Pending Review"}

def get_visitor_request(store_path, reference):
    with sqlite3.connect(store_path) as conn:
        row = conn.execute("SELECT * FROM visitor_requests WHERE reference = ?", (reference,)).fetchone()
        if not row:
            return None
        return {
            "reference": row[0],
            "student_id": row[1],
            "submitted_at": datetime.fromisoformat(row[2]),
            "visitor_name": row[3],
            "visit_date": date.fromisoformat(row[4]),
            "expected_arrival_time": time.fromisoformat(row[5]),
            "expected_departure_time": time.fromisoformat(row[6]),
            "reason": row[7],
            "status": row[8]
        }
