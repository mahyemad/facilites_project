import sqlite3
import uuid
import zoneinfo
from datetime import date, datetime, time, timedelta
from contextlib import closing

def _get_cairo_date(dt):
    cairo_tz = zoneinfo.ZoneInfo("Africa/Cairo")
    cairo_dt = dt.astimezone(cairo_tz)
    return cairo_dt.date()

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

def submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    if not (isinstance(visitor_name, str) and visitor_name.strip()):
        raise ValueError("visitor_name")
    if not (isinstance(reason, str) and reason.strip()):
        raise ValueError("reason")
    
    if submitted_at.tzinfo is None:
        raise ValueError("submitted_at")
    
    cairo_date = _get_cairo_date(submitted_at)
    
    parsed_visit_date = None
    if isinstance(visit_date, str):
        try:
            parsed_visit_date = date.fromisoformat(visit_date)
        except ValueError:
            raise ValueError("visit_date")
    elif isinstance(visit_date, date):
        parsed_visit_date = visit_date
    else:
        raise ValueError("visit_date")
        
    if parsed_visit_date < cairo_date:
        raise ValueError("visit_date")
        
    if not isinstance(expected_arrival_time, time):
        raise ValueError("expected_arrival_time")
        
    if not isinstance(expected_departure_time, time):
        raise ValueError("expected_departure_time")
        
    if expected_departure_time <= expected_arrival_time:
        raise ValueError("expected_departure_time")

    reference = str(uuid.uuid4())
    
    with closing(sqlite3.connect(store_path)) as conn:
        _ensure_tables(conn)
        conn.execute("""
            INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            reference,
            student_id,
            submitted_at.isoformat(),
            visitor_name,
            parsed_visit_date.isoformat(),
            expected_arrival_time.isoformat(),
            expected_departure_time.isoformat(),
            reason,
            "Pending Review"
        ))
        conn.commit()
        
    return {"reference": reference, "status": "Pending Review"}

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
