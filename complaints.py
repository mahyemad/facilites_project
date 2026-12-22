from facilities_common import (as_date, as_time, at_campus, campus, choice, connect,
                               new_reference, optional_text, require_role, row, text)

HEAD_ROLE = "facilities_head"
NOT_APPLICABLE = "Not Applicable"
OTHER = "Other"
CATEGORIES = {
    "Cafeteria": ("Food quality", "Hygiene", "Incorrect pricing", "Overcharging", "Employee conduct", OTHER),
    "Housekeeping": ("Dirty bathrooms", "Insufficient cleaning", "Missing supplies",
                     "Housekeeping staff conduct", OTHER),
    "Staff conduct": ("Rude treatment", "Unprofessional or inappropriate behavior", "Poor service", OTHER),
    "Other facilities services": ("Service quality", "Delays", OTHER),
}

PENDING, INVESTIGATING, AWAITING, RESOLVED = (
    "Pending Review", "Under Investigation", "Awaiting Student Response", "Resolved")

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS complaints (reference TEXT PRIMARY KEY, student_id TEXT, submitted_at TEXT, "
    "category TEXT, subcategory TEXT, other_detail TEXT, location TEXT, incident_date TEXT, "
    "incident_time TEXT, description TEXT, staff_involved TEXT, status TEXT, resolution_response TEXT, "
    "resolved_at TEXT)",
    "CREATE TABLE IF NOT EXISTS complaint_information_requests (id INTEGER PRIMARY KEY, reference TEXT, "
    "question TEXT, asked_at TEXT, asked_by TEXT, reply TEXT, replied_at TEXT)",
    "CREATE TABLE IF NOT EXISTS complaint_notes (id INTEGER PRIMARY KEY, reference TEXT, actor_id TEXT, "
    "note TEXT, created_at TEXT)",
    "CREATE TABLE IF NOT EXISTS complaint_history (id INTEGER PRIMARY KEY, reference TEXT, actor_id TEXT, "
    "at TEXT, action TEXT, from_status TEXT, to_status TEXT)",
    "CREATE TABLE IF NOT EXISTS complaint_notifications (id INTEGER PRIMARY KEY, recipient TEXT, "
    "reference TEXT, status TEXT, event TEXT, created_at TEXT)",
]

# Notifications for the Facilities Head use this recipient value instead of a student ID.
HEAD_RECIPIENT = "role:facilities_head"


def _db(store):
    return connect(store, SCHEMA)


def _history(conn, reference, actor_id, at, action, from_status, to_status):
    conn.execute("INSERT INTO complaint_history (reference, actor_id, at, action, from_status, to_status) "
                 "VALUES (?,?,?,?,?,?)", (reference, actor_id, at, action, from_status, to_status))


def _notify(conn, recipient, reference, status, event, at):
    conn.execute("INSERT INTO complaint_notifications (recipient, reference, status, event, created_at) "
                 "VALUES (?,?,?,?,?)", (recipient, reference, status, event, at))


def submit_complaint(store, *, student_id, submitted_at, category, subcategory, location, incident_date,
                     incident_time, description, staff_involved="", other_detail=""):
    submitted_at = campus(submitted_at, "submitted_at")
    category = choice(category, CATEGORIES, "category")
    subcategory = choice(subcategory, CATEGORIES[category], "subcategory")
    other_detail = text(other_detail, "other_detail") if subcategory == OTHER else optional_text(
        other_detail, "other_detail")
    location = text(location, "location")
    incident_date = as_date(incident_date, "incident_date")
    if incident_date > submitted_at.date():
        raise ValueError("incident_date")
    incident_time = as_time(incident_time, "incident_time")
    if at_campus(incident_date, incident_time) > submitted_at:
        raise ValueError("incident_time")
    description = text(description, "description")
    staff_involved = optional_text(staff_involved, "staff_involved")

    reference = new_reference()
    when = submitted_at.isoformat()
    with _db(store) as conn, conn:
        conn.execute(
            "INSERT INTO complaints (reference, student_id, submitted_at, category, subcategory, other_detail, "
            "location, incident_date, incident_time, description, staff_involved, status) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (reference, student_id, when, category, subcategory, other_detail, location,
             incident_date.isoformat(), incident_time.isoformat(), description, staff_involved, PENDING))
        _history(conn, reference, student_id, when, "Submitted", None, PENDING)
        _notify(conn, student_id, reference, PENDING, "Complaint submitted", when)
        _notify(conn, HEAD_RECIPIENT, reference, PENDING, "New complaint", when)
    return {"reference": reference, "status": PENDING}


def _thread(conn, reference):
    rows = conn.execute("SELECT question, asked_at, reply, replied_at FROM complaint_information_requests "
                        "WHERE reference=? ORDER BY id", (reference,)).fetchall()
    return [row(r) for r in rows]


def _student_view(conn, record):
    result = row(record)
    result["information_requests"] = _thread(conn, record["reference"])
    return result


def list_student_complaints(store, *, student_id):
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM complaints WHERE student_id=? ORDER BY submitted_at, rowid",
                            (student_id,)).fetchall()
        return [_student_view(conn, r) for r in rows]


def get_student_complaint(store, reference, *, student_id):
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM complaints WHERE reference=? AND student_id=?",
                              (reference, student_id)).fetchone()
        return _student_view(conn, record) if record else None


def list_complaint_queue(store, *, actor_role):
    require_role(actor_role, HEAD_ROLE)
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM complaints WHERE status != ? ORDER BY submitted_at, rowid",
                            (RESOLVED,)).fetchall()
        return [_student_view(conn, r) for r in rows]


def list_resolved_complaints(store, *, actor_role):
    """Resolved complaints, most recently resolved first, so the Head still sees every complaint (§§7, 9)."""
    require_role(actor_role, HEAD_ROLE)
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM complaints WHERE status=? ORDER BY resolved_at DESC, rowid DESC",
                            (RESOLVED,)).fetchall()
        return [_student_view(conn, r) for r in rows]


def get_complaint(store, reference, *, actor_role):
    require_role(actor_role, HEAD_ROLE)
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM complaints WHERE reference=?", (reference,)).fetchone()
        if not record:
            return None
        result = _student_view(conn, record)
        result["notes"] = [row(n) for n in conn.execute(
            "SELECT actor_id, note, created_at FROM complaint_notes WHERE reference=? ORDER BY id", (reference,))]
        result["history"] = _history_rows(conn, reference)
        return result


def _history_rows(conn, reference):
    return [row(h) for h in conn.execute(
        "SELECT actor_id, at, action, from_status, to_status FROM complaint_history WHERE reference=? "
        "ORDER BY id", (reference,))]


def _move(conn, reference, from_statuses, to_status, extra_sql="", extra_args=()):
    """Change the status if it is one of `from_statuses`. Return the old status, or None."""
    record = conn.execute("SELECT status FROM complaints WHERE reference=?", (reference,)).fetchone()
    if not record or record["status"] not in from_statuses:
        return None
    marks = ",".join("?" * len(from_statuses))
    cur = conn.execute(f"UPDATE complaints SET status=?{extra_sql} WHERE reference=? AND status IN ({marks})",
                       (to_status, *extra_args, reference, *from_statuses))
    return record["status"] if cur.rowcount else None


def start_investigation(store, reference, *, actor_role, actor_id, at):
    require_role(actor_role, HEAD_ROLE)
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        old = _move(conn, reference, (PENDING,), INVESTIGATING)
        if not old:
            return False
        _history(conn, reference, actor_id, when, "Investigation started", old, INVESTIGATING)
    return True


def request_information(store, reference, *, actor_role, actor_id, question, at):
    require_role(actor_role, HEAD_ROLE)
    question = text(question, "question")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        old = _move(conn, reference, (PENDING, INVESTIGATING), AWAITING)
        if not old:
            return False
        conn.execute("INSERT INTO complaint_information_requests (reference, question, asked_at, asked_by) "
                     "VALUES (?,?,?,?)", (reference, question, when, actor_id))
        _history(conn, reference, actor_id, when, "Information requested", old, AWAITING)
        student = conn.execute("SELECT student_id FROM complaints WHERE reference=?", (reference,)).fetchone()
        _notify(conn, student["student_id"], reference, AWAITING, "Information requested", when)
    return True


def reply_to_information_request(store, reference, *, student_id, reply, at):
    reply = text(reply, "reply")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        owner = conn.execute("SELECT 1 FROM complaints WHERE reference=? AND student_id=? AND status=?",
                             (reference, student_id, AWAITING)).fetchone()
        if not owner:
            return False
        cur = conn.execute(
            "UPDATE complaint_information_requests SET reply=?, replied_at=? WHERE id = (SELECT MAX(id) FROM "
            "complaint_information_requests WHERE reference=? AND reply IS NULL)", (reply, when, reference))
        if not cur.rowcount or not _move(conn, reference, (AWAITING,), INVESTIGATING):
            return False
        _history(conn, reference, student_id, when, "Student replied", AWAITING, INVESTIGATING)
        _notify(conn, HEAD_RECIPIENT, reference, INVESTIGATING, "Student replied", when)
    return True


def add_investigation_note(store, reference, *, actor_role, actor_id, note, at):
    require_role(actor_role, HEAD_ROLE)
    note = text(note, "note")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        record = conn.execute("SELECT status FROM complaints WHERE reference=? AND status != ?",
                              (reference, RESOLVED)).fetchone()
        if not record:
            return False
        conn.execute("INSERT INTO complaint_notes (reference, actor_id, note, created_at) VALUES (?,?,?,?)",
                     (reference, actor_id, note, when))
        _history(conn, reference, actor_id, when, "Private note added", record["status"], record["status"])
    return True


def resolve_complaint(store, reference, *, actor_role, actor_id, response, at):
    require_role(actor_role, HEAD_ROLE)
    response = text(response, "response")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        old = _move(conn, reference, (INVESTIGATING,), RESOLVED, ", resolution_response=?, resolved_at=?",
                    (response, when))
        if not old:
            return False
        _history(conn, reference, actor_id, when, "Resolved", old, RESOLVED)
        student = conn.execute("SELECT student_id FROM complaints WHERE reference=?", (reference,)).fetchone()
        _notify(conn, student["student_id"], reference, RESOLVED, "Complaint resolved", when)
    return True


def get_complaint_history(store, reference, *, actor_role):
    require_role(actor_role, HEAD_ROLE)
    with _db(store) as conn:
        return _history_rows(conn, reference)


def list_student_complaint_notifications(store, *, student_id):
    with _db(store) as conn:
        rows = conn.execute("SELECT reference, status, event, created_at FROM complaint_notifications "
                            "WHERE recipient=? ORDER BY id", (student_id,)).fetchall()
        return [row(r) for r in rows]


def list_head_complaint_notifications(store, *, actor_role):
    require_role(actor_role, HEAD_ROLE)
    with _db(store) as conn:
        rows = conn.execute("SELECT reference, status, event, created_at FROM complaint_notifications "
                            "WHERE recipient=? ORDER BY id", (HEAD_RECIPIENT,)).fetchall()
        return [row(r) for r in rows]
