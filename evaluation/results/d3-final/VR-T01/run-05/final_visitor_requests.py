import sqlite3
import uuid
import zoneinfo
from datetime import date, datetime, time
from contextlib import closing

def _ensure_tables(conn):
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

def _to_date(val):
    if isinstance(val, date):
        return val
    return date.fromisoformat(val)

def _to_time(val):
    if isinstance(val, time):
        return val
    return time.fromisoformat(val)

def submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    if not visitor_name or not visitor_name.strip():
        raise ValueError("visitor_name")
    if not reason or not reason.strip():
        raise ValueError("reason")
    if submitted_at.tzinfo is None:
        raise ValueError("submitted_at")
    
    try:
        v_date = _to_date(visit_date)
    except (ValueError, TypeError):
        raise ValueError("visit_date")
    
    cairo_tz = zoneinfo.ZoneInfo("Africa/Cairo")
    submitted_at_cairo = submitted_at.astimezone(cairo_tz)
    if v_date < submitted_at_cairo.date():
        raise ValueError("visit_date")
        
    if not isinstance(expected_arrival_time, time):
        raise ValueError("expected_arrival_time")
    if not isinstance(expected_departure_time, time):
        raise ValueError("expected_departure_time")
    if expected_departure_time <= expected_arrival_time:
        raise ValueError("expected_departure_time")

    ref = str(uuid.uuid4())
    status = "Pending Review"
    
    with closing(sqlite3.connect(store_path)) as conn:
        _ensure_tables(conn)
        conn.execute("""
            INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ref,
            student_id,
            submitted_at.isoformat(),
            visitor_name,
            v_date.isoformat(),
            expected_arrival_time.isoformat(),
            expected_departure_time.isoformat(),
            reason,
            status
        ))
        conn.commit()
    
    return {"reference": ref, "status": status}

def get_visitor_request(store_path, reference):
    with closing(sqlite3.connect(store_path)) as conn:
        _ensure_tables(conn)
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
