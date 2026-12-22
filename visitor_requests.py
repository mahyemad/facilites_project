"""Visitor Requests service (VR-T01 to VR-T05).

Written with Claude Code. It is not the output of the team's agent, so it is not used as
evaluation evidence or as a starting point for evaluation tasks.
"""
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

CAMPUS_TIME = ZoneInfo("Africa/Cairo")


def _db(store):
    conn = sqlite3.connect(store)
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS visitor_requests (reference TEXT PRIMARY KEY, student_id TEXT, "
            "submitted_at TEXT, visitor_name TEXT, visit_date TEXT, expected_arrival_time TEXT, "
            "expected_departure_time TEXT, reason TEXT, status TEXT)")
        have = {c[1] for c in conn.execute("PRAGMA table_info(visitor_requests)")}
        for col in ("decision_maker_id", "decided_at", "rejection_reason"):
            if col not in have:
                conn.execute(f"ALTER TABLE visitor_requests ADD COLUMN {col} TEXT")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS visitor_request_history (id INTEGER PRIMARY KEY, reference TEXT, "
            "actor_id TEXT, decided_at TEXT, from_status TEXT, to_status TEXT)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS visitor_notifications (id INTEGER PRIMARY KEY, student_id TEXT, "
            "reference TEXT, status TEXT, created_at TEXT)")
    return conn


def _campus(value, field):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError(field)
    return value.astimezone(CAMPUS_TIME)


def _row(row):
    r = dict(row)
    for k in ("submitted_at", "decided_at", "created_at"):
        if r.get(k):
            r[k] = datetime.fromisoformat(r[k])
    if "visit_date" in r:
        r["visit_date"] = date.fromisoformat(r["visit_date"])
    for k in ("expected_arrival_time", "expected_departure_time"):
        if k in r:
            r[k] = time.fromisoformat(r[k])
    return r


def _student_row(row):
    r = _row(row)
    r.pop("rejection_reason", None)
    return r


def submit_visitor_request(store, *, student_id, submitted_at, visitor_name, visit_date,
                           expected_arrival_time, expected_departure_time, reason):
    submitted_at = _campus(submitted_at, "submitted_at")
    for field, value in (("visitor_name", visitor_name), ("reason", reason)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(field)
    if isinstance(visit_date, str):
        try:
            visit_date = date.fromisoformat(visit_date)
        except ValueError:
            raise ValueError("visit_date") from None
    if not isinstance(visit_date, date) or isinstance(visit_date, datetime) or visit_date < submitted_at.date():
        raise ValueError("visit_date")
    if not isinstance(expected_arrival_time, time) or expected_arrival_time.tzinfo is not None:
        raise ValueError("expected_arrival_time")
    if (
        not isinstance(expected_departure_time, time)
        or expected_departure_time.tzinfo is not None
        or expected_departure_time <= expected_arrival_time
    ):
        raise ValueError("expected_departure_time")
    ref = str(uuid.uuid4())
    with closing(_db(store)) as conn, conn:
        conn.execute(
            "INSERT INTO visitor_requests (reference, student_id, submitted_at, visitor_name, visit_date, "
            "expected_arrival_time, expected_departure_time, reason, status) VALUES (?,?,?,?,?,?,?,?,?)",
            (ref, student_id, submitted_at.isoformat(), visitor_name, visit_date.isoformat(),
             expected_arrival_time.isoformat(), expected_departure_time.isoformat(), reason, "Pending Review"))
        conn.execute("INSERT INTO visitor_notifications (student_id, reference, status, created_at) VALUES (?,?,?,?)",
                     (student_id, ref, "Pending Review", submitted_at.isoformat()))
    return {"reference": ref, "status": "Pending Review"}


def get_visitor_request(store, reference):
    with closing(_db(store)) as conn:
        row = conn.execute("SELECT * FROM visitor_requests WHERE reference = ?", (reference,)).fetchone()
    return _row(row) if row else None


def list_student_visitor_requests(store, *, student_id):
    with closing(_db(store)) as conn:
        rows = conn.execute("SELECT * FROM visitor_requests WHERE student_id = ?", (student_id,)).fetchall()
    return [_student_row(r) for r in rows]


def get_student_visitor_request(store, reference, *, student_id):
    with closing(_db(store)) as conn:
        row = conn.execute("SELECT * FROM visitor_requests WHERE reference = ? AND student_id = ?",
                           (reference, student_id)).fetchone()
    return _student_row(row) if row else None


def _staff(role):
    if role != "facilities":
        raise PermissionError("Unauthorized")


def list_pending_visitor_requests(store, *, actor_role):
    _staff(actor_role)
    with closing(_db(store)) as conn:
        rows = conn.execute("SELECT * FROM visitor_requests WHERE status = 'Pending Review' "
                            "ORDER BY visit_date, expected_arrival_time").fetchall()
    return [_row(r) for r in rows]


def _decide(store, reference, status, role, actor, when, reason):
    _staff(role)
    when = _campus(when, "decided_at").isoformat()
    with closing(_db(store)) as conn, conn:
        cur = conn.execute(
            "UPDATE visitor_requests SET status=?, decision_maker_id=?, decided_at=?, rejection_reason=? "
            "WHERE reference=? AND status='Pending Review'", (status, actor, when, reason, reference))
        if not cur.rowcount:
            return False
        conn.execute("INSERT INTO visitor_request_history (reference, actor_id, decided_at, from_status, to_status) "
                     "VALUES (?,?,?,?,?)", (reference, actor, when, "Pending Review", status))
        conn.execute("INSERT INTO visitor_notifications (student_id, reference, status, created_at) "
                     "SELECT student_id, reference, status, ? FROM visitor_requests WHERE reference=?",
                     (when, reference))
    return True


def approve_visitor_request(store, reference, *, actor_role, actor_id, decided_at):
    return _decide(store, reference, "Approved", actor_role, actor_id, decided_at, None)


def reject_visitor_request(store, reference, *, actor_role, actor_id, decided_at, reason=None):
    return _decide(store, reference, "Rejected", actor_role, actor_id, decided_at, reason)


def get_visitor_request_history(store, reference, *, actor_role):
    _staff(actor_role)
    with closing(_db(store)) as conn:
        rows = conn.execute("SELECT * FROM visitor_request_history WHERE reference=? ORDER BY id",
                            (reference,)).fetchall()
    return [_row(r) for r in rows]


def list_student_visitor_notifications(store, *, student_id):
    with closing(_db(store)) as conn:
        rows = conn.execute(
            "SELECT n.reference, n.status, n.created_at, r.visit_date, r.expected_arrival_time, "
            "r.expected_departure_time FROM visitor_notifications n JOIN visitor_requests r USING (reference) "
            "WHERE n.student_id=? ORDER BY n.id", (student_id,)).fetchall()
    return [_row(r) for r in rows]
