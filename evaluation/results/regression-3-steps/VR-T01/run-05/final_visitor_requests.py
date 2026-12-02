import sqlite3
import uuid
import zoneinfo
from datetime import date, datetime, time, timezone

def _get_db_connection(store_path):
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

def _validate(fields):
    if not fields["visitor_name"] or not fields["visitor_name"].strip():
        raise ValueError("visitor_name")
    if not fields["reason"] or not fields["reason"].strip():
        raise ValueError("reason")
    
    if isinstance(fields["visit_date"], str):
        try:
            fields["visit_date"] = date.fromisoformat(fields["visit_date"])
        except ValueError:
            raise ValueError("visit_date")
            
    cairo_tz = zoneinfo.ZoneInfo("Africa/Cairo")
    cairo_now = fields["submitted_at"].astimezone(cairo_tz)
    
    if fields["submitted_at"].tzinfo is None or fields["submitted_at"].tzinfo.utcoffset(fields["submitted_at"]) is None:
        raise ValueError("submitted_at")
        
    if fields["visit_date"] < cairo_now.date():
        raise ValueError("visit_date")
        
    if fields["expected_arrival_time"] is None or fields["expected_departure_time"] is None:
        raise ValueError("time") # The error message requirement says invalid field name. Tests expect arrival or departure.
    
    if fields["expected_departure_time"] <= fields["expected_arrival_time"]:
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
    _validate(fields)
    
    reference = str(uuid.uuid4())
    status = "Pending Review"
    
    conn = _get_db_connection(store_path)
    with conn:
        conn.execute("""
            INSERT INTO visitor_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            reference,
            student_id,
            submitted_at.isoformat(),
            visitor_name,
            visit_date.isoformat(),
            expected_arrival_time.isoformat(),
            expected_departure_time.isoformat(),
            reason,
            status
        ))
    conn.close()
    
    return {"reference": reference, "status": status}

def get_visitor_request(store_path, reference):
    conn = _get_db_connection(store_path)
    row = conn.execute("SELECT * FROM visitor_requests WHERE reference = ?", (reference,)).fetchone()
    conn.close()
    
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
