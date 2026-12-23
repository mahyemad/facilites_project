from datetime import timedelta

from facilities_common import campus, connect, require_role, row, text

STAFF_ROLE, FINANCE_ROLE = "facilities", "finance"
RESERVATION_HOURS = 24
AVAILABLE, RESERVED, TAKEN, MAINTENANCE = "Available", "Reserved", "Taken", "Under Maintenance"
ACTIVE, EXPIRED, PAID = "Active", "Expired", "Paid"
VERIFIED, FLAGGED, REJECTED = "Verified", "Pending Review", "Rejected / Not Matched"
NOT_COLLECTED, COLLECTED, RETURNED, LOST = "Not Collected", "Collected", "Returned", "Lost / Replacement Needed"

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS lockers (locker_id TEXT PRIMARY KEY, building TEXT, floor TEXT, "
    "locker_number TEXT, availability_status TEXT, active INTEGER DEFAULT 1, "
    "UNIQUE (building, floor, locker_number))",
    "CREATE TABLE IF NOT EXISTS locker_reservations (reference TEXT PRIMARY KEY, student_id TEXT, "
    "locker_id TEXT, created_at TEXT, expires_at TEXT, status TEXT)",
    "CREATE TABLE IF NOT EXISTS locker_payments (id INTEGER PRIMARY KEY, reference TEXT, payment_reference TEXT, "
    "finance_status TEXT, recorded_at TEXT, recorded_by TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS locker_rentals (rental_id INTEGER PRIMARY KEY, reference TEXT, locker_id TEXT, "
    "student_id TEXT, start_at TEXT, key_status TEXT, rental_status TEXT, collected_at TEXT, collected_by TEXT, "
    "returned_at TEXT, returned_by TEXT)",
    "CREATE TABLE IF NOT EXISTS locker_history (id INTEGER PRIMARY KEY, locker_id TEXT, reference TEXT, "
    "actor_id TEXT, at TEXT, action TEXT)",
    "CREATE TABLE IF NOT EXISTS locker_notifications (id INTEGER PRIMARY KEY, student_id TEXT, reference TEXT, "
    "message TEXT, created_at TEXT)",
]


def _db(store):
    return connect(store, SCHEMA)


def _history(conn, locker_id, actor_id, at, action, reference=None):
    conn.execute("INSERT INTO locker_history (locker_id, reference, actor_id, at, action) VALUES (?,?,?,?,?)",
                 (locker_id, reference, actor_id, at, action))


def _notify(conn, student_id, reference, message, at):
    conn.execute("INSERT INTO locker_notifications (student_id, reference, message, created_at) VALUES (?,?,?,?)",
                 (student_id, reference, message, at))


def _release_expired(conn, now):
    """Expire unpaid reservations whose 24 hours have passed and free their lockers."""
    for reservation in conn.execute("SELECT * FROM locker_reservations WHERE status=?", (ACTIVE,)).fetchall():
        expires = row(reservation)["expires_at"]
        if expires > now:
            continue
        cur = conn.execute("UPDATE locker_reservations SET status=? WHERE reference=? AND status=?",
                           (EXPIRED, reservation["reference"], ACTIVE))
        if cur.rowcount:
            conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=? AND availability_status=?",
                         (AVAILABLE, reservation["locker_id"], RESERVED))
            _history(conn, reservation["locker_id"], "system", expires.isoformat(), "Reservation expired",
                     reservation["reference"])
            _notify(conn, reservation["student_id"], reservation["reference"],
                    "Reservation expired; the locker was released", expires.isoformat())


def add_locker(store, *, actor_role, actor_id, building, floor, locker_number, at):
    require_role(actor_role, STAFF_ROLE)
    building, floor = text(building, "building"), text(floor, "floor")
    locker_number = text(locker_number, "locker_number")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        if conn.execute("SELECT 1 FROM lockers WHERE building=? AND floor=? AND locker_number=?",
                        (building, floor, locker_number)).fetchone():
            raise ValueError("locker_number")
        count = conn.execute("SELECT COUNT(*) FROM lockers").fetchone()[0]
        locker_id = f"LK-{count + 1:04d}"
        conn.execute("INSERT INTO lockers (locker_id, building, floor, locker_number, availability_status) "
                     "VALUES (?,?,?,?,?)", (locker_id, building, floor, locker_number, AVAILABLE))
        _history(conn, locker_id, actor_id, when, "Locker added")
    return locker_id


def _change_inventory(conn, locker_id, active, now):
    """Return the locker if it may be edited: known, in the given active state, and not reserved or taken."""
    _release_expired(conn, now)
    return conn.execute("SELECT * FROM lockers WHERE locker_id=? AND active=? AND availability_status IN (?,?)",
                        (locker_id, active, AVAILABLE, MAINTENANCE)).fetchone()


def update_locker(store, locker_id, *, actor_role, actor_id, building, floor, locker_number, at):
    """Correct an unrented locker's building, floor, or number (§5)."""
    require_role(actor_role, STAFF_ROLE)
    building, floor = text(building, "building"), text(floor, "floor")
    locker_number = text(locker_number, "locker_number")
    now = campus(at, "at")
    with _db(store) as conn, conn:
        if not _change_inventory(conn, locker_id, 1, now):
            return False
        if conn.execute("SELECT 1 FROM lockers WHERE building=? AND floor=? AND locker_number=? AND locker_id != ?",
                        (building, floor, locker_number, locker_id)).fetchone():
            raise ValueError("locker_number")
        conn.execute("UPDATE lockers SET building=?, floor=?, locker_number=? WHERE locker_id=?",
                     (building, floor, locker_number, locker_id))
        _history(conn, locker_id, actor_id, now.isoformat(), "Locker updated")
    return True


def deactivate_locker(store, locker_id, *, actor_role, actor_id, at):
    """Take an unrented locker out of use. It is hidden from students and cannot be reserved (§5)."""
    require_role(actor_role, STAFF_ROLE)
    now = campus(at, "at")
    with _db(store) as conn, conn:
        if not _change_inventory(conn, locker_id, 1, now):
            return False
        conn.execute("UPDATE lockers SET active=0 WHERE locker_id=?", (locker_id,))
        _history(conn, locker_id, actor_id, now.isoformat(), "Locker deactivated")
    return True


def locker_exists(store, locker_id):
    with _db(store) as conn:
        return conn.execute("SELECT 1 FROM lockers WHERE locker_id=? AND active=1", (locker_id,)).fetchone() is not None


def list_lockers(store, *, now):
    now = campus(now, "now")
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        rows = conn.execute("SELECT locker_id, building, floor, locker_number, availability_status FROM lockers "
                            "WHERE active=1 ORDER BY building, floor, locker_number").fetchall()
    return [row(r) for r in rows]


def reserve_locker(store, locker_id, *, student_id, reserved_at):
    now = campus(reserved_at, "reserved_at")
    expires = now + timedelta(hours=RESERVATION_HOURS)
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        cur = conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=? AND availability_status=? "
                           "AND active=1", (RESERVED, locker_id, AVAILABLE))
        if not cur.rowcount:
            return None
        count = conn.execute("SELECT COUNT(*) FROM locker_reservations").fetchone()[0]
        reference = f"RSV-{count + 1:05d}"
        conn.execute("INSERT INTO locker_reservations (reference, student_id, locker_id, created_at, expires_at, "
                     "status) VALUES (?,?,?,?,?,?)",
                     (reference, student_id, locker_id, now.isoformat(), expires.isoformat(), ACTIVE))
        _history(conn, locker_id, student_id, now.isoformat(), "Reserved", reference)
        _notify(conn, student_id, reference, "Locker reserved; pay before the deadline", now.isoformat())
    return {"reference": reference, "expires_at": expires}


RESERVATION_VIEW = (
    "SELECT r.reference, r.student_id, r.locker_id, r.created_at, r.expires_at, r.status, l.building, l.floor, "
    "l.locker_number, (SELECT finance_status FROM locker_payments p WHERE p.reference=r.reference "
    "ORDER BY p.id DESC LIMIT 1) AS payment_status, k.rental_id, k.key_status "
    "FROM locker_reservations r JOIN lockers l USING (locker_id) "
    "LEFT JOIN locker_rentals k ON k.reference = r.reference ")


def list_student_locker_reservations(store, *, student_id, now):
    now = campus(now, "now")
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        rows = conn.execute(RESERVATION_VIEW + "WHERE r.student_id=? ORDER BY r.created_at, r.rowid",
                            (student_id,)).fetchall()
    return [row(r, drop=("rental_id",)) for r in rows]


def get_student_locker_reservation(store, reference, *, student_id, now):
    now = campus(now, "now")
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        record = conn.execute(RESERVATION_VIEW + "WHERE r.reference=? AND r.student_id=?",
                              (reference, student_id)).fetchone()
    return row(record, drop=("rental_id",)) if record else None


def list_finance_reservations(store, *, actor_role, now):
    require_role(actor_role, FINANCE_ROLE)
    now = campus(now, "now")
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        rows = conn.execute(RESERVATION_VIEW + "WHERE r.status=? ORDER BY r.expires_at, r.rowid",
                            (ACTIVE,)).fetchall()
    return [row(r) for r in rows]


def verify_payment(store, reference, *, actor_role, actor_id, payment_reference, verified_at):
    """Return Verified, Flagged (late or duplicate payment), or None for an unknown reservation."""
    require_role(actor_role, FINANCE_ROLE)
    payment_reference = text(payment_reference, "payment_reference")
    now = campus(verified_at, "verified_at")
    when = now.isoformat()
    with _db(store) as conn, conn:
        # Serialize receipt checks and allocations even across different reservations.
        conn.execute("BEGIN IMMEDIATE")
        _release_expired(conn, now)
        reservation = conn.execute("SELECT * FROM locker_reservations WHERE reference=?", (reference,)).fetchone()
        if not reservation:
            return None
        duplicate = conn.execute(
            "SELECT 1 FROM locker_payments WHERE payment_reference=? AND finance_status=? LIMIT 1",
            (payment_reference, VERIFIED)).fetchone()
        if duplicate or reservation["status"] != ACTIVE:
            note = ("Payment reference already verified" if duplicate else
                    "Reservation was no longer active when the payment was confirmed")
            conn.execute("INSERT INTO locker_payments (reference, payment_reference, finance_status, recorded_at, "
                         "recorded_by, note) VALUES (?,?,?,?,?,?)",
                         (reference, payment_reference, FLAGGED, when, actor_id, note))
            _history(conn, reservation["locker_id"], actor_id, when, "Payment flagged for review", reference)
            return "Flagged"
        conn.execute("UPDATE locker_reservations SET status=? WHERE reference=?", (PAID, reference))
        conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=?", (TAKEN, reservation["locker_id"]))
        conn.execute("INSERT INTO locker_payments (reference, payment_reference, finance_status, recorded_at, "
                     "recorded_by) VALUES (?,?,?,?,?)", (reference, payment_reference, VERIFIED, when, actor_id))
        conn.execute("INSERT INTO locker_rentals (reference, locker_id, student_id, start_at, key_status, "
                     "rental_status) VALUES (?,?,?,?,?,?)",
                     (reference, reservation["locker_id"], reservation["student_id"], when, NOT_COLLECTED, ACTIVE))
        _history(conn, reservation["locker_id"], actor_id, when, "Payment verified", reference)
        _notify(conn, reservation["student_id"], reference, "Payment confirmed; collect your key from Facilities",
                when)
    return VERIFIED


def reject_payment(store, reference, *, actor_role, actor_id, payment_reference, note, at):
    require_role(actor_role, FINANCE_ROLE)
    payment_reference = text(payment_reference, "payment_reference")
    note = text(note, "note")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        reservation = conn.execute("SELECT locker_id FROM locker_reservations WHERE reference=?",
                                   (reference,)).fetchone()
        if not reservation:
            return False
        conn.execute("INSERT INTO locker_payments (reference, payment_reference, finance_status, recorded_at, "
                     "recorded_by, note) VALUES (?,?,?,?,?,?)",
                     (reference, payment_reference, REJECTED, when, actor_id, note))
        _history(conn, reservation["locker_id"], actor_id, when, "Payment rejected", reference)
    return True


def list_locker_admin(store, *, actor_role, now):
    require_role(actor_role, STAFF_ROLE)
    now = campus(now, "now")
    with _db(store) as conn, conn:
        _release_expired(conn, now)
        lockers = conn.execute(
            "SELECT l.locker_id, l.building, l.floor, l.locker_number, l.availability_status, "
            "r.reference, r.expires_at, r.student_id AS reserved_by, k.rental_id, k.student_id, k.key_status "
            "FROM lockers l "
            "LEFT JOIN locker_reservations r ON r.locker_id = l.locker_id AND r.status = 'Active' "
            "LEFT JOIN locker_rentals k ON k.locker_id = l.locker_id AND k.rental_status = 'Active' "
            "WHERE l.active=1 ORDER BY l.building, l.floor, l.locker_number").fetchall()
        flagged = conn.execute(
            "SELECT p.reference, p.payment_reference, p.recorded_at, p.recorded_by, p.note, p.finance_status, r.student_id, "
            "r.locker_id FROM locker_payments p JOIN locker_reservations r USING (reference) "
            "WHERE p.finance_status IN (?, ?) ORDER BY p.id", (FLAGGED, REJECTED)).fetchall()
        deactivated = conn.execute(
            "SELECT locker_id, building, floor, locker_number, availability_status FROM lockers WHERE active=0 "
            "ORDER BY building, floor, locker_number").fetchall()
    return {"lockers": [row(r) for r in lockers], "flagged_payments": [row(p) for p in flagged],
            "deactivated": [row(d) for d in deactivated]}


def _change_key(store, rental_id, actor_role, actor_id, at, from_key, to_key, action):
    """Move an active rental's key from `from_key` to `to_key`. Return True if it changed."""
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        rental = conn.execute("SELECT * FROM locker_rentals WHERE rental_id=? AND rental_status=? AND key_status=?",
                              (rental_id, ACTIVE, from_key)).fetchone()
        if not rental:
            return False
        extra = ", collected_at=?, collected_by=?" if to_key == COLLECTED else ""
        args = (when, actor_id) if extra else ()
        conn.execute(f"UPDATE locker_rentals SET key_status=?{extra} WHERE rental_id=?", (to_key, *args, rental_id))
        _history(conn, rental["locker_id"], actor_id, when, action, rental["reference"])
    return True


def record_key_handover(store, rental_id, *, actor_role, actor_id, at):
    return _change_key(store, rental_id, actor_role, actor_id, at, NOT_COLLECTED, COLLECTED, "Key collected")


def record_key_lost(store, rental_id, *, actor_role, actor_id, at):
    return _change_key(store, rental_id, actor_role, actor_id, at, COLLECTED, LOST, "Key lost")


def record_key_return(store, rental_id, *, actor_role, actor_id, at, damaged=False):
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        rental = conn.execute("SELECT * FROM locker_rentals WHERE rental_id=? AND rental_status=?",
                              (rental_id, ACTIVE)).fetchone()
        if not rental or rental["key_status"] not in (COLLECTED, LOST):
            return False
        conn.execute("UPDATE locker_rentals SET key_status=?, rental_status='Closed', returned_at=?, returned_by=? "
                     "WHERE rental_id=?", (RETURNED, when, actor_id, rental_id))
        _history(conn, rental["locker_id"], actor_id, when, "Key returned", rental["reference"])
        status = MAINTENANCE if damaged else AVAILABLE
        conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=? AND availability_status=?",
                     (status, rental["locker_id"], TAKEN))
        if damaged:
            _history(conn, rental["locker_id"], actor_id, when, "Under Maintenance", rental["reference"])
    return True


def set_locker_under_maintenance(store, locker_id, *, actor_role, actor_id, at):
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at")
    with _db(store) as conn, conn:
        _release_expired(conn, when)
        cur = conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=? AND availability_status=?",
                           (MAINTENANCE, locker_id, AVAILABLE))
        if not cur.rowcount:
            return False
        _history(conn, locker_id, actor_id, when.isoformat(), "Under Maintenance")
    return True


def return_locker_to_service(store, locker_id, *, actor_role, actor_id, at):
    """Make a repaired locker Available again, if no repair is open and nobody rents it."""
    require_role(actor_role, STAFF_ROLE)
    import maintenance  # imported here because maintenance also checks lockers
    when = campus(at, "at").isoformat()
    if maintenance.has_open_locker_issue(store, locker_id):
        return False
    with _db(store) as conn, conn:
        if conn.execute("SELECT 1 FROM locker_rentals WHERE locker_id=? AND rental_status=?",
                        (locker_id, ACTIVE)).fetchone():
            return False
        cur = conn.execute("UPDATE lockers SET availability_status=? WHERE locker_id=? AND availability_status=?",
                           (AVAILABLE, locker_id, MAINTENANCE))
        if not cur.rowcount:
            return False
        _history(conn, locker_id, actor_id, when, "Returned to service")
    return True


def get_locker_history(store, locker_id, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(h) for h in conn.execute(
            "SELECT reference, actor_id, at, action FROM locker_history WHERE locker_id=? ORDER BY id", (locker_id,))]


def list_student_locker_notifications(store, *, student_id):
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, message, created_at FROM locker_notifications WHERE student_id=? ORDER BY id",
            (student_id,))]
