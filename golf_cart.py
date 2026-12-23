from datetime import timedelta

from facilities_common import (as_date, as_time, at_campus, campus, choice, connect, new_reference,
                               optional_text, require_role, row, text)

STAFF_ROLE = "facilities"
# Campus pickup points and destinations chosen by the team (CR-50).
CAMPUS_POINTS = ("Main Building", "NTI", "NAID", "Quick", "Bus Stop", "Madinet El Maarefa Main Gate")
REQUEST_TYPES = ("single", "multiple", "recurring")
MAX_RECURRING_DAYS = 120
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
OUTCOMES = ("Completed", "Not Fulfilled")

PENDING, APPROVED, DECLINED, CANCELLED = "Pending Review", "Approved", "Declined", "Cancelled"
SCHEDULED = "Scheduled"
ACTIVE_TRIP = (PENDING, SCHEDULED)

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS transport_requests (reference TEXT PRIMARY KEY, student_id TEXT, "
    "submitted_at TEXT, request_type TEXT, reason TEXT, lecture_schedule TEXT, notes TEXT, start_date TEXT, "
    "end_date TEXT, weekdays TEXT, status TEXT, decided_by TEXT, decided_at TEXT, decline_reason TEXT)",
    "CREATE TABLE IF NOT EXISTS transport_trips (trip_id INTEGER PRIMARY KEY, reference TEXT, leg_number "
    "INTEGER, trip_date TEXT, pickup TEXT, destination TEXT, requested_time TEXT, confirmed_time TEXT, "
    "status TEXT, outcome_reason TEXT)",
    "CREATE TABLE IF NOT EXISTS transport_history (id INTEGER PRIMARY KEY, reference TEXT, trip_id INTEGER, "
    "actor_id TEXT, at TEXT, from_status TEXT, to_status TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS transport_notifications (id INTEGER PRIMARY KEY, recipient TEXT, "
    "reference TEXT, trip_id INTEGER, message TEXT, created_at TEXT)",
]
STAFF_RECIPIENT = "role:facilities"


def _db(store):
    return connect(store, SCHEMA)


def _history(conn, reference, trip_id, actor_id, at, from_status, to_status, note=None):
    conn.execute("INSERT INTO transport_history (reference, trip_id, actor_id, at, from_status, to_status, note) "
                 "VALUES (?,?,?,?,?,?,?)", (reference, trip_id, actor_id, at, from_status, to_status, note))


def _notify(conn, recipient, reference, message, at, trip_id=None):
    conn.execute("INSERT INTO transport_notifications (recipient, reference, trip_id, message, created_at) "
                 "VALUES (?,?,?,?,?)", (recipient, reference, trip_id, message, at))


def _leg(leg):
    if not isinstance(leg, dict):
        raise ValueError("legs")
    pickup = choice(leg.get("pickup"), CAMPUS_POINTS, "pickup")
    destination = choice(leg.get("destination"), CAMPUS_POINTS, "destination")
    if destination == pickup:
        raise ValueError("destination")
    return pickup, destination, as_time(leg.get("pickup_time"), "pickup_time")


def _trip_dates(request_type, submitted, trip_date, start_date, end_date, weekdays):
    if request_type != "recurring":
        if trip_date is None:
            raise ValueError("trip_date")
        trip_date = as_date(trip_date, "trip_date")
        if trip_date < submitted.date():
            raise ValueError("trip_date")
        return [trip_date], None
    if start_date is None:
        raise ValueError("start_date")
    start = as_date(start_date, "start_date")
    if start < submitted.date():
        raise ValueError("start_date")
    if end_date is None:
        raise ValueError("end_date")
    end = as_date(end_date, "end_date")
    if end < start or (end - start).days > MAX_RECURRING_DAYS:
        raise ValueError("end_date")
    try:
        days = sorted({int(d) for d in weekdays})
    except (TypeError, ValueError):
        raise ValueError("weekdays") from None
    if not days or any(d < 0 or d > 6 for d in days):
        raise ValueError("weekdays")
    dates = [start + timedelta(n) for n in range((end - start).days + 1)]
    return [d for d in dates if d.weekday() in days], (start, end, days)


def submit_transport_request(store, *, student_id, submitted_at, request_type, reason, legs, trip_date=None,
                             start_date=None, end_date=None, weekdays=(), lecture_schedule="", notes=""):
    submitted = campus(submitted_at, "submitted_at")
    request_type = choice(request_type, REQUEST_TYPES, "request_type")
    reason = text(reason, "reason")
    legs = list(legs or [])
    if (request_type == "single" and len(legs) != 1) or (request_type == "multiple" and len(legs) < 2) or not legs:
        raise ValueError("legs")
    parsed = [_leg(leg) for leg in legs]
    if request_type == "multiple" and any(a[2] >= b[2] for a, b in zip(parsed, parsed[1:])):
        raise ValueError("pickup_time")
    dates, pattern = _trip_dates(request_type, submitted, trip_date, start_date, end_date, weekdays)
    trips = [(day, number, *leg) for day in dates for number, leg in enumerate(parsed, 1)
             if at_campus(day, leg[2]) > submitted]
    if request_type != "recurring" and len(trips) != len(parsed):
        raise ValueError("pickup_time")
    if not trips:
        raise ValueError("weekdays")
    lecture_schedule = optional_text(lecture_schedule, "lecture_schedule")
    notes = optional_text(notes, "notes")

    reference = new_reference()
    when = submitted.isoformat()
    start, end, days = pattern or (None, None, None)
    with _db(store) as conn, conn:
        conn.execute(
            "INSERT INTO transport_requests (reference, student_id, submitted_at, request_type, reason, "
            "lecture_schedule, notes, start_date, end_date, weekdays, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (reference, student_id, when, request_type, reason, lecture_schedule, notes,
             start and start.isoformat(), end and end.isoformat(),
             ",".join(map(str, days)) if days else None, PENDING))
        for day, number, pickup, destination, clock in trips:
            conn.execute("INSERT INTO transport_trips (reference, leg_number, trip_date, pickup, destination, "
                         "requested_time, status) VALUES (?,?,?,?,?,?,?)",
                         (reference, number, day.isoformat(), pickup, destination, clock.isoformat(), PENDING))
        _history(conn, reference, None, student_id, when, None, PENDING, "Submitted")
        _notify(conn, student_id, reference, "Request submitted", when)
        _notify(conn, STAFF_RECIPIENT, reference, "New request awaits review", when)
    return {"reference": reference, "status": PENDING, "trip_count": len(trips)}


def _trips(conn, reference):
    return [row(t) for t in conn.execute("SELECT * FROM transport_trips WHERE reference=? "
                                         "ORDER BY trip_date, COALESCE(confirmed_time, requested_time), trip_id",
                                         (reference,))]


def _request(conn, record, *, staff):
    result = row(record, drop=() if staff else ("decline_reason", "decided_by"))
    result["weekdays"] = [int(d) for d in record["weekdays"].split(",")] if record["weekdays"] else []
    result["trips"] = _trips(conn, record["reference"])
    return result


def get_transport_request(store, reference):
    """Full request for internal use, including the staff-only decline reason."""
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM transport_requests WHERE reference=?", (reference,)).fetchone()
        return _request(conn, record, staff=True) if record else None


def list_student_transport_requests(store, *, student_id):
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM transport_requests WHERE student_id=? ORDER BY submitted_at, rowid",
                            (student_id,)).fetchall()
        return [_request(conn, r, staff=False) for r in rows]


def get_student_transport_request(store, reference, *, student_id):
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM transport_requests WHERE reference=? AND student_id=?",
                              (reference, student_id)).fetchone()
        return _request(conn, record, staff=False) if record else None


def list_transport_queue(store, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        pending = conn.execute("SELECT * FROM transport_requests WHERE status=? ORDER BY submitted_at, rowid",
                               (PENDING,)).fetchall()
        changed = conn.execute(
            "SELECT t.*, r.student_id FROM transport_trips t JOIN transport_requests r USING (reference) "
            "WHERE r.status=? AND t.status=? ORDER BY t.trip_date, t.requested_time, t.trip_id",
            (APPROVED, PENDING)).fetchall()
        return {"requests": [_request(conn, r, staff=True) for r in pending],
                "changed_trips": [row(t) for t in changed]}


def list_scheduled_trips(store, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        rows = conn.execute(
            "SELECT t.*, r.student_id FROM transport_trips t JOIN transport_requests r USING (reference) "
            "WHERE t.status=? ORDER BY t.trip_date, t.confirmed_time, t.trip_id", (SCHEDULED,)).fetchall()
        return [row(t) for t in rows]


def approve_transport_request(store, reference, *, actor_role, actor_id, decided_at, adjusted_times=None):
    require_role(actor_role, STAFF_ROLE)
    when = campus(decided_at, "decided_at").isoformat()
    adjusted = {int(k): as_time(v, "adjusted_times") for k, v in (adjusted_times or {}).items()}
    with _db(store) as conn, conn:
        student = conn.execute("SELECT student_id FROM transport_requests WHERE reference=? AND status=?",
                               (reference, PENDING)).fetchone()
        if not student:
            return False
        trips = conn.execute("SELECT trip_id, requested_time FROM transport_trips WHERE reference=? AND status=?",
                             (reference, PENDING)).fetchall()
        if set(adjusted) - {t["trip_id"] for t in trips}:
            raise ValueError("adjusted_times")
        cur = conn.execute("UPDATE transport_requests SET status=?, decided_by=?, decided_at=? "
                           "WHERE reference=? AND status=?", (APPROVED, actor_id, when, reference, PENDING))
        if not cur.rowcount:
            return False
        changed = False
        for trip in trips:
            confirmed = adjusted.get(trip["trip_id"])
            confirmed = confirmed.isoformat() if confirmed else trip["requested_time"]
            changed = changed or confirmed != trip["requested_time"]
            conn.execute("UPDATE transport_trips SET status=?, confirmed_time=? WHERE trip_id=?",
                         (SCHEDULED, confirmed, trip["trip_id"]))
            _history(conn, reference, trip["trip_id"], actor_id, when, PENDING, SCHEDULED,
                     f"Pickup confirmed at {confirmed[:5]}")
        _history(conn, reference, None, actor_id, when, PENDING, APPROVED)
        message = "Approved; pickup times adjusted" if changed else "Approved; pickup times confirmed"
        _notify(conn, student["student_id"], reference, message, when)
    return True


def decline_transport_request(store, reference, *, actor_role, actor_id, decided_at, reason=None):
    require_role(actor_role, STAFF_ROLE)
    when = campus(decided_at, "decided_at").isoformat()
    reason = optional_text(reason, "reason") or None
    with _db(store) as conn, conn:
        cur = conn.execute("UPDATE transport_requests SET status=?, decided_by=?, decided_at=?, decline_reason=? "
                           "WHERE reference=? AND status=?", (DECLINED, actor_id, when, reason, reference, PENDING))
        if not cur.rowcount:
            return False
        pending = conn.execute("SELECT trip_id FROM transport_trips WHERE reference=? AND status=?",
                               (reference, PENDING)).fetchall()
        conn.execute("UPDATE transport_trips SET status=? WHERE reference=? AND status=?",
                     (CANCELLED, reference, PENDING))
        for trip in pending:
            _history(conn, reference, trip["trip_id"], actor_id, when, PENDING, CANCELLED, "Request declined")
        _history(conn, reference, None, actor_id, when, PENDING, DECLINED, reason)
        student = conn.execute("SELECT student_id FROM transport_requests WHERE reference=?",
                               (reference,)).fetchone()
        _notify(conn, student["student_id"], reference, "Declined", when)
    return True


def _owned_trip(conn, trip_id, student_id):
    return conn.execute(
        "SELECT t.*, r.student_id, r.status AS request_status FROM transport_trips t "
        "JOIN transport_requests r USING (reference) WHERE t.trip_id=? AND r.student_id=?",
        (trip_id, student_id)).fetchone()


def _pickup(trip):
    return at_campus(as_date(trip["trip_date"], "trip_date"),
                     as_time(trip["confirmed_time"] or trip["requested_time"], "pickup_time"))


def _close_if_all_cancelled(conn, reference, actor_id, when):
    left = conn.execute("SELECT COUNT(*) FROM transport_trips WHERE reference=? AND status != ?",
                        (reference, CANCELLED)).fetchone()[0]
    if left == 0:
        old = conn.execute("SELECT status FROM transport_requests WHERE reference=?", (reference,)).fetchone()
        if old["status"] in (PENDING, APPROVED):
            conn.execute("UPDATE transport_requests SET status=? WHERE reference=?", (CANCELLED, reference))
            _history(conn, reference, None, actor_id, when, old["status"], CANCELLED)


def cancel_transport_trip(store, trip_id, *, student_id, cancelled_at):
    now = campus(cancelled_at, "cancelled_at")
    when = now.isoformat()
    with _db(store) as conn, conn:
        trip = _owned_trip(conn, trip_id, student_id)
        if not trip or trip["status"] not in ACTIVE_TRIP or _pickup(trip) <= now:
            return False
        cur = conn.execute("UPDATE transport_trips SET status=? WHERE trip_id=? AND status=?",
                           (CANCELLED, trip_id, trip["status"]))
        if not cur.rowcount:
            return False
        _history(conn, trip["reference"], trip_id, student_id, when, trip["status"], CANCELLED, "Cancelled by student")
        _notify(conn, STAFF_RECIPIENT, trip["reference"], "Trip cancelled by student", when, trip_id)
        _notify(conn, student_id, trip["reference"], "Trip cancelled", when, trip_id)
        _close_if_all_cancelled(conn, trip["reference"], student_id, when)
    return True


def cancel_transport_request(store, reference, *, student_id, cancelled_at):
    now = campus(cancelled_at, "cancelled_at")
    when = now.isoformat()
    with _db(store) as conn, conn:
        owner = conn.execute("SELECT 1 FROM transport_requests WHERE reference=? AND student_id=? AND status IN "
                             "(?,?)", (reference, student_id, PENDING, APPROVED)).fetchone()
        if not owner:
            return 0
        upcoming = [t for t in conn.execute("SELECT * FROM transport_trips WHERE reference=? AND status IN (?,?)",
                                            (reference, *ACTIVE_TRIP)) if _pickup(t) > now]
        for trip in upcoming:
            conn.execute("UPDATE transport_trips SET status=? WHERE trip_id=?", (CANCELLED, trip["trip_id"]))
            _history(conn, reference, trip["trip_id"], student_id, when, trip["status"], CANCELLED,
                     "Cancelled by student")
        if upcoming:
            _notify(conn, STAFF_RECIPIENT, reference, "Request cancelled by student", when)
            _notify(conn, student_id, reference, "Request cancelled", when)
            _close_if_all_cancelled(conn, reference, student_id, when)
    return len(upcoming)


def change_transport_trip(store, trip_id, *, student_id, changed_at, pickup, destination, pickup_time,
                          trip_date=None):
    now = campus(changed_at, "changed_at")
    pickup, destination, clock = _leg({"pickup": pickup, "destination": destination, "pickup_time": pickup_time})
    when = now.isoformat()
    with _db(store) as conn, conn:
        trip = _owned_trip(conn, trip_id, student_id)
        if not trip or trip["status"] not in ACTIVE_TRIP or _pickup(trip) <= now:
            return False
        day = as_date(trip_date, "trip_date") if trip_date else as_date(trip["trip_date"], "trip_date")
        if at_campus(day, clock) <= now:
            raise ValueError("pickup_time")
        cur = conn.execute(
            "UPDATE transport_trips SET trip_date=?, pickup=?, destination=?, requested_time=?, confirmed_time=NULL, "
            "status=? WHERE trip_id=? AND status=?",
            (day.isoformat(), pickup, destination, clock.isoformat(), PENDING, trip_id, trip["status"]))
        if not cur.rowcount:
            return False
        _history(conn, trip["reference"], trip_id, student_id, when, trip["status"], PENDING, "Changed by student")
        _notify(conn, STAFF_RECIPIENT, trip["reference"], "Trip change awaits confirmation", when, trip_id)
    return True


def confirm_trip_change(store, trip_id, *, actor_role, actor_id, decided_at, confirmed_time=None):
    require_role(actor_role, STAFF_ROLE)
    when = campus(decided_at, "decided_at").isoformat()
    confirmed = as_time(confirmed_time, "confirmed_time") if confirmed_time else None
    with _db(store) as conn, conn:
        trip = conn.execute(
            "SELECT t.*, r.student_id FROM transport_trips t JOIN transport_requests r USING (reference) "
            "WHERE t.trip_id=? AND t.status=? AND r.status=?", (trip_id, PENDING, APPROVED)).fetchone()
        if not trip:
            return False
        value = confirmed.isoformat() if confirmed else trip["requested_time"]
        conn.execute("UPDATE transport_trips SET status=?, confirmed_time=? WHERE trip_id=?",
                     (SCHEDULED, value, trip_id))
        _history(conn, trip["reference"], trip_id, actor_id, when, PENDING, SCHEDULED,
                 f"Pickup confirmed at {value[:5]}")
        message = "Trip change confirmed; pickup time adjusted" if value != trip["requested_time"] else (
            "Trip change confirmed")
        _notify(conn, trip["student_id"], trip["reference"], message, when, trip_id)
    return True


def record_trip_outcome(store, trip_id, *, actor_role, actor_id, outcome, recorded_at, reason=None):
    require_role(actor_role, STAFF_ROLE)
    now = campus(recorded_at, "recorded_at")
    outcome = choice(outcome, OUTCOMES, "outcome")
    reason = optional_text(reason, "reason") or None
    with _db(store) as conn, conn:
        trip = conn.execute("SELECT * FROM transport_trips WHERE trip_id=? AND status=?",
                            (trip_id, SCHEDULED)).fetchone()
        if not trip:
            return False
        if now < _pickup(trip):
            raise ValueError("recorded_at")
        conn.execute("UPDATE transport_trips SET status=?, outcome_reason=? WHERE trip_id=?",
                     (outcome, reason, trip_id))
        _history(conn, trip["reference"], trip_id, actor_id, now.isoformat(), SCHEDULED, outcome, reason)
    return True


def get_transport_history(store, reference, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(h) for h in conn.execute(
            "SELECT trip_id, actor_id, at, from_status, to_status, note FROM transport_history "
            "WHERE reference=? ORDER BY id", (reference,))]


def list_student_transport_notifications(store, *, student_id):
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, trip_id, message, created_at FROM transport_notifications WHERE recipient=? "
            "ORDER BY id", (student_id,))]


def list_facilities_transport_notifications(store, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, trip_id, message, created_at FROM transport_notifications WHERE recipient=? "
            "ORDER BY id", (STAFF_RECIPIENT,))]
