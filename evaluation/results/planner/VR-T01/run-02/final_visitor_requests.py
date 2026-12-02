import sqlite3
import uuid
from datetime import datetime, date, time, timezone, timedelta
from contextlib import closing

def _init_db(conn):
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

def _get_cairo_date(dt):
    cairo_tz = timezone(timedelta(hours=2))
    return dt.astimezone(cairo_tz).date()

def _validate_request(fields):
    if not isinstance(fields["submitted_at"], datetime) or fields["submitted_at"].tzinfo is None:
        raise ValueError("submitted_at")
    
    if not isinstance(fields["visitor_name"], str) or not fields["visitor_name"].strip():
        raise ValueError("visitor_name")
        
    if not isinstance(fields["reason"], str) or not fields["reason"].strip():
        raise ValueError("reason")
        
    try:
        visit_date = fields["visit_date"]
        if isinstance(visit_date, str):
            visit_date = date.fromisoformat(visit_date)
    except ValueError:
        raise ValueError("visit_date")
    
    cairo_date = _get_cairo_date(fields["submitted_at"])
    if visit_date < cairo_date:
        raise ValueError("visit_date")
        
    arr = fields["expected_arrival_time"]
    dep = fields["expected_departure_time"]
    
    if not isinstance(arr, time) or not isinstance(dep, time):
        # We need to distinguish between arrival and departure for the error match
        # but the test calls them arrival/departure time
        # Let's check which one failed
        if not isinstance(arr, time):
            raise ValueError("expected_arrival_time")
        if not isinstance(dep, time):
            raise ValueError("expected_departure_time")
        
    if dep <= arr:
        raise ValueError("expected_departure_time")

def submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason):
    fields = {
        "student_id": student_id,
        "submitted_at": submitted_at,
        "visitor_name": visitor_name,
        "visit_date": visit_date,
        "expected_arrival_time": expected_arrival_time,
        "expected_departure_time": expected_departure_time,
        "reason": reason
    }
    _validate_request(fields)
    
    reference = str(uuid.uuid4())
    status = "Pending Review"
    
    with closing(sqlite3.connect(store_path)) as conn:
        with conn:
            _init_db(conn)
            conn.execute("""
                INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                reference,
                student_id,
                submitted_at.isoformat(),
                visitor_name,
                visit_date.isoformat() if isinstance(visit_date, date) else visit_date,
                expected_arrival_time.isoformat(),
                expected_departure_time.isoformat(),
                reason,
                status
            ))
            
    return {"reference": reference, "status": status}

def get_visitor_request(store_path, reference):
    with closing(sqlite3.connect(store_path)) as conn:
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
