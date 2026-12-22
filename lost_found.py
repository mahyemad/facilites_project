from facilities_common import as_date, campus, choice, connect, new_reference, optional_text, require_role, row, text

STAFF_ROLE = "facilities"
CATEGORIES = ("Keys", "Wallet", "Phone", "Stationery", "Clothing", "Bag", "Electronics", "ID card", "Other")
UNKNOWN_LOCATION = "Unknown"
# Found-item disposition -> starting status (§4).
DISPOSITIONS = {"handed_over": "Pending Review", "will_hand_over": "Awaiting Handover",
                "left_in_place": "Needs Retrieval"}
DISPOSITION_LABELS = {"handed_over": "Already handed to Facilities", "will_hand_over": "I have it and will hand it over",
                      "left_in_place": "Left at the found location"}

PENDING, NOT_FOUND, READY, COLLECTED = "Pending Review", "Not Yet Found", "Ready for Collection", "Collected"
AWAITING, RETRIEVAL, RECEIVED, MATCHED, CLOSED = (
    "Awaiting Handover", "Needs Retrieval", "Received", "Matched", "Closed")
OPEN_LOST = (PENDING, NOT_FOUND, READY)
OPEN_FOUND = (PENDING, AWAITING, RETRIEVAL, RECEIVED)
PICKUP_GUIDANCE = ("Your item is ready for collection. Visit the Facilities office with your university ID and "
                   "report ID {reference}.")

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS lf_reports (reference TEXT PRIMARY KEY, kind TEXT, student_id TEXT, "
    "submitted_at TEXT, category TEXT, item_name TEXT, description TEXT, item_date TEXT, location TEXT, "
    "disposition TEXT, status TEXT, received_at TEXT, collected_at TEXT, collected_by TEXT, collection_note TEXT)",
    "CREATE TABLE IF NOT EXISTS lf_matches (id INTEGER PRIMARY KEY, lost_reference TEXT, found_reference TEXT, "
    "reviewer_id TEXT, at TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS lf_history (id INTEGER PRIMARY KEY, reference TEXT, actor_id TEXT, at TEXT, "
    "from_status TEXT, to_status TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS lf_notifications (id INTEGER PRIMARY KEY, recipient TEXT, reference TEXT, "
    "status TEXT, message TEXT, priority INTEGER DEFAULT 0, created_at TEXT)",
]
STAFF_RECIPIENT = "role:facilities"


def _db(store):
    return connect(store, SCHEMA)


def _history(conn, reference, actor_id, at, from_status, to_status, note=None):
    conn.execute("INSERT INTO lf_history (reference, actor_id, at, from_status, to_status, note) "
                 "VALUES (?,?,?,?,?,?)", (reference, actor_id, at, from_status, to_status, note))


def _notify(conn, recipient, reference, status, message, at, priority=0):
    conn.execute("INSERT INTO lf_notifications (recipient, reference, status, message, priority, created_at) "
                 "VALUES (?,?,?,?,?,?)", (recipient, reference, status, message, priority, at))


def _submit(store, kind, student_id, submitted_at, category, item_name, description, item_date, date_field,
            location, disposition=None):
    submitted = campus(submitted_at, "submitted_at")
    category = choice(category, CATEGORIES, "category")
    item_name = text(item_name, "item_name")
    description = text(description, "description")
    item_date = as_date(item_date, date_field)
    if item_date > submitted.date():
        raise ValueError(date_field)
    location = text(location, "location")
    status = DISPOSITIONS[choice(disposition, DISPOSITIONS, "disposition")] if kind == "Found" else PENDING

    reference = new_reference()
    when = submitted.isoformat()
    with _db(store) as conn, conn:
        conn.execute("INSERT INTO lf_reports (reference, kind, student_id, submitted_at, category, item_name, "
                     "description, item_date, location, disposition, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (reference, kind, student_id, when, category, item_name, description, item_date.isoformat(),
                      location, disposition, status))
        _history(conn, reference, student_id, when, None, status, "Submitted")
        if status == RETRIEVAL:
            _notify(conn, STAFF_RECIPIENT, reference, status, "Found item needs retrieval", when, priority=1)
        else:
            _notify(conn, STAFF_RECIPIENT, reference, status, f"New {kind.lower()} report", when)
    return {"reference": reference, "status": status}


def submit_lost_report(store, *, student_id, submitted_at, category, item_name, description, date_lost, location):
    return _submit(store, "Lost", student_id, submitted_at, category, item_name, description, date_lost,
                   "date_lost", location)


def submit_found_report(store, *, student_id, submitted_at, category, item_name, description, date_found, location,
                        disposition):
    return _submit(store, "Found", student_id, submitted_at, category, item_name, description, date_found,
                   "date_found", location, disposition)


def _view(record, *, staff):
    result = row(record)
    day = result.pop("item_date")
    result["date_lost" if record["kind"] == "Lost" else "date_found"] = day
    if staff:
        result["finder_id" if record["kind"] == "Found" else "owner_id"] = record["student_id"]
    else:
        for key in ("collected_by", "collection_note"):
            result.pop(key, None)
    return result


def list_student_reports(store, *, student_id):
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM lf_reports WHERE student_id=? ORDER BY submitted_at, rowid",
                            (student_id,)).fetchall()
    return [_view(r, staff=False) for r in rows]


def get_student_report(store, reference, *, student_id):
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM lf_reports WHERE reference=? AND student_id=?",
                              (reference, student_id)).fetchone()
    return _view(record, staff=False) if record else None


def _queue(store, actor_role, kind, statuses):
    require_role(actor_role, STAFF_ROLE)
    marks = ",".join("?" * len(statuses))
    with _db(store) as conn:
        rows = conn.execute(f"SELECT * FROM lf_reports WHERE kind=? AND status IN ({marks}) "
                            "ORDER BY submitted_at, rowid", (kind, *statuses)).fetchall()
    return [_view(r, staff=True) for r in rows]


def list_lost_queue(store, *, actor_role):
    return _queue(store, actor_role, "Lost", OPEN_LOST)


def list_found_queue(store, *, actor_role):
    return _queue(store, actor_role, "Found", OPEN_FOUND)


def _move(conn, reference, kind, from_statuses, to_status, actor_id, when, note, extra_sql="", extra_args=()):
    marks = ",".join("?" * len(from_statuses))
    record = conn.execute(f"SELECT status FROM lf_reports WHERE reference=? AND kind=? AND status IN ({marks})",
                          (reference, kind, *from_statuses)).fetchone()
    if not record:
        return False
    cur = conn.execute(f"UPDATE lf_reports SET status=?{extra_sql} WHERE reference=? AND status=?",
                       (to_status, *extra_args, reference, record["status"]))
    if not cur.rowcount:
        return False
    _history(conn, reference, actor_id, when, record["status"], to_status, note)
    return True


def mark_not_yet_found(store, reference, *, actor_role, actor_id, at, note=None):
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    note = optional_text(note, "note") or None
    with _db(store) as conn, conn:
        return _move(conn, reference, "Lost", (PENDING,), NOT_FOUND, actor_id, when, note)


def confirm_found_custody(store, reference, *, actor_role, actor_id, at, note=None):
    """Record that Facilities physically holds the item. A student's selection alone does not prove custody."""
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    note = optional_text(note, "note") or None
    with _db(store) as conn, conn:
        return _move(conn, reference, "Found", (PENDING, AWAITING, RETRIEVAL), RECEIVED, actor_id, when, note,
                     ", received_at=?", (when,))


def match_reports(store, lost_reference, found_reference, *, actor_role, actor_id, at, note=None):
    """Link a found item in Facilities' custody to a lost report and tell the owner it is ready."""
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    note = optional_text(note, "note") or None
    with _db(store) as conn, conn:
        if not conn.execute("SELECT 1 FROM lf_reports WHERE reference=? AND kind='Found' AND status=?",
                            (found_reference, RECEIVED)).fetchone():
            return False
        if not _move(conn, lost_reference, "Lost", (PENDING, NOT_FOUND), READY, actor_id, when, note):
            return False
        _move(conn, found_reference, "Found", (RECEIVED,), MATCHED, actor_id, when,
              f"Matched to lost report {lost_reference}")
        conn.execute("INSERT INTO lf_matches (lost_reference, found_reference, reviewer_id, at, note) "
                     "VALUES (?,?,?,?,?)", (lost_reference, found_reference, actor_id, when, note))
        owner = conn.execute("SELECT student_id FROM lf_reports WHERE reference=?", (lost_reference,)).fetchone()
        _notify(conn, owner["student_id"], lost_reference, READY, PICKUP_GUIDANCE.format(reference=lost_reference),
                when)
    return True


def record_collection(store, lost_reference, *, actor_role, actor_id, collected_at, note=None):
    require_role(actor_role, STAFF_ROLE)
    when = campus(collected_at, "collected_at").isoformat()
    note = optional_text(note, "note") or None
    with _db(store) as conn, conn:
        return _move(conn, lost_reference, "Lost", (READY,), COLLECTED, actor_id, when, note,
                     ", collected_at=?, collected_by=?, collection_note=?", (when, actor_id, note))


def close_found_report(store, reference, *, actor_role, actor_id, at, reason):
    require_role(actor_role, STAFF_ROLE)
    reason = text(reason, "reason")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        return _move(conn, reference, "Found", OPEN_FOUND, CLOSED, actor_id, when, reason)


def get_report_history(store, reference, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(h) for h in conn.execute(
            "SELECT actor_id, at, from_status, to_status, note FROM lf_history WHERE reference=? ORDER BY id",
            (reference,))]


def list_student_lf_notifications(store, *, student_id):
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, status, message, created_at FROM lf_notifications WHERE recipient=? ORDER BY id",
            (student_id,))]


def list_staff_lf_notifications(store, *, actor_role):
    """New-report alerts for Facilities, with items needing retrieval first (§8)."""
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT n.reference, n.status, n.message, n.created_at, r.kind, r.location FROM lf_notifications n "
            "JOIN lf_reports r USING (reference) WHERE n.recipient=? ORDER BY n.priority DESC, n.id",
            (STAFF_RECIPIENT,))]
