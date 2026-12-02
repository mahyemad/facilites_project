import sqlite3
import uuid
import zoneinfo
from datetime import date, datetime, time, timezone

def _get_db(store_path):
    conn = sqlite3.connect(store_path)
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
    return conn

def _validate(student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    if not visitor_name or not visitor_name.strip():
        raise ValueError("visitor_name")
    if not reason or not reason.strip():
        raise ValueError("reason")
    
    if submitted_at.tzinfo is None or submitted_at.tzinfo.utcoffset(submitted_at) is None:
        raise ValueError("submitted_at")
        
    if isinstance(visit_date, str):
        try:
            visit_date = date.fromisoformat(visit_date)
        except ValueError:
            raise ValueError("visit_date")
    
    cairo_tz = zoneinfo.ZoneInfo("Africa/Cairo")
    submitted_at_cairo = submitted_at.astimezone(cairo_tz)
    if visit_date < submitted_at_cairo.date():
        raise ValueError("visit_date")
        
    if not expected_arrival_time or not isinstance(expected_arrival_time, time):
        raise ValueError("expected_arrival_time")
        
    if not expected_departure_time or not isinstance(expected_departure_time, time):
        raise ValueError("expected_departure_time")
        
    if expected_departure_time <= expected_arrival_time:
        raise ValueError("expected_departure_time")

def submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    _validate(student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason)
    
    reference = str(uuid.uuid4())
    status = "Pending Review"
    
    cairo_tz = zoneinfo.ZoneInfo("Africa/Cairo")
    submitted_at_str = submitted_at.astimezone(cairo_tz).isoformat()
    
    with _get_db(store_path) as conn:
        conn.execute("""
            INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            reference, student_id, submitted_at_str, visitor_name, 
            visit_date.isoformat(), expected_arrival_time.isoformat(), 
            expected_departure_time.isoformat(), reason, status
        ))
        
    return {"reference": reference, "status": status}

def get_visitor_request(store_path, reference):
    with _get_db(store_path) as conn:
        row = conn.execute("SELECT * FROM visitor_requests WHERE reference = ?", (reference,)).fetchone()
        if not row:
            return None
        
        # Mapping back to the dictionary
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
