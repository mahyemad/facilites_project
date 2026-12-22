from facilities_common import campus, choice, connect, new_reference, optional_text, require_role, row, text

STAFF_ROLE, TECH_ROLE = "facilities", "technician"
CATEGORIES = ("Electrical issues", "Plumbing and bathrooms", "Air conditioning and ventilation",
              "Furniture and classroom equipment", "Doors, windows and locks", "Lockers",
              "Building damage (walls, ceilings, floors)", "Other maintenance issues")
LOCKER_CATEGORY = "Lockers"
PRIORITIES = ("Low", "Medium", "High", "Emergency")
TECHNICIANS = ("technician-a", "technician-b")
# Locations are typed by the reporter: the campus location registry is not known yet (CR-51).

PENDING, REJECTED, ASSIGNED, IN_PROGRESS = "Pending Review", "Rejected", "Assigned", "In Progress"
AWAITING, RESOLVED, REASSIGNED = "Awaiting Verification", "Resolved", "Reassigned"
OPEN_TASK = (ASSIGNED, IN_PROGRESS, AWAITING)

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS mt_reports (reference TEXT PRIMARY KEY, reporter_id TEXT, submitted_at TEXT, "
    "building TEXT, floor TEXT, room TEXT, category TEXT, description TEXT, asset_id TEXT, status TEXT, "
    "issue_id INTEGER, rejection_reason TEXT, decided_by TEXT, decided_at TEXT)",
    "CREATE TABLE IF NOT EXISTS mt_issues (issue_id INTEGER PRIMARY KEY, building TEXT, floor TEXT, room TEXT, "
    "category TEXT, asset_id TEXT, priority TEXT, status TEXT, created_at TEXT, created_by TEXT)",
    "CREATE TABLE IF NOT EXISTS mt_tasks (task_id INTEGER PRIMARY KEY, issue_id INTEGER, assignee_type TEXT, "
    "assignee TEXT, assigned_at TEXT, assigned_by TEXT, status TEXT)",
    "CREATE TABLE IF NOT EXISTS mt_task_updates (id INTEGER PRIMARY KEY, task_id INTEGER, actor_id TEXT, "
    "at TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS mt_history (id INTEGER PRIMARY KEY, kind TEXT, issue_id INTEGER, reference TEXT, "
    "actor_id TEXT, at TEXT, from_status TEXT, to_status TEXT, note TEXT)",
    "CREATE TABLE IF NOT EXISTS mt_notifications (id INTEGER PRIMARY KEY, recipient TEXT, reference TEXT, "
    "issue_id INTEGER, task_id INTEGER, status TEXT, message TEXT, created_at TEXT)",
]
STAFF_RECIPIENT = "role:facilities"


def _db(store):
    return connect(store, SCHEMA)


def _history(conn, kind, *, issue_id=None, reference=None, actor_id, at, from_status, to_status, note=None):
    conn.execute("INSERT INTO mt_history (kind, issue_id, reference, actor_id, at, from_status, to_status, note) "
                 "VALUES (?,?,?,?,?,?,?,?)", (kind, issue_id, reference, actor_id, at, from_status, to_status, note))


def _notify(conn, recipient, message, at, *, reference=None, issue_id=None, task_id=None, status=None):
    conn.execute("INSERT INTO mt_notifications (recipient, reference, issue_id, task_id, status, message, "
                 "created_at) VALUES (?,?,?,?,?,?,?)", (recipient, reference, issue_id, task_id, status, message, at))


def submit_maintenance_report(store, *, reporter_id, submitted_at, building, floor, room, category, description,
                              asset_id=None):
    """Save a report. Reporters never choose a priority (§3.3)."""
    submitted = campus(submitted_at, "submitted_at")
    building = text(building, "building")
    floor = optional_text(floor, "floor")
    room = text(room, "room")
    category = choice(category, CATEGORIES, "category")
    description = text(description, "description")
    asset_id = optional_text(asset_id, "asset_id") or None
    if category == LOCKER_CATEGORY:
        import lockers  # imported here because lockers also checks maintenance
        if not asset_id or not lockers.locker_exists(store, asset_id):
            raise ValueError("asset_id")

    reference = new_reference()
    when = submitted.isoformat()
    with _db(store) as conn, conn:
        conn.execute("INSERT INTO mt_reports (reference, reporter_id, submitted_at, building, floor, room, category, "
                     "description, asset_id, status) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (reference, reporter_id, when, building, floor, room, category, description, asset_id, PENDING))
        _history(conn, "report", reference=reference, actor_id=reporter_id, at=when, from_status=None,
                 to_status=PENDING, note="Submitted")
        _notify(conn, STAFF_RECIPIENT, "New maintenance report", when, reference=reference, status=PENDING)
    return {"reference": reference, "status": PENDING}


STUDENT_FIELDS = ("reference", "submitted_at", "building", "floor", "room", "category", "description", "asset_id",
                  "status")


def _student_view(record):
    return {key: value for key, value in row(record).items() if key in STUDENT_FIELDS}


def list_student_maintenance_reports(store, *, reporter_id):
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM mt_reports WHERE reporter_id=? ORDER BY submitted_at, rowid",
                            (reporter_id,)).fetchall()
    return [_student_view(r) for r in rows]


def get_student_maintenance_report(store, reference, *, reporter_id):
    with _db(store) as conn:
        record = conn.execute("SELECT * FROM mt_reports WHERE reference=? AND reporter_id=?",
                              (reference, reporter_id)).fetchone()
    return _student_view(record) if record else None


def list_maintenance_queue(store, *, actor_role):
    """Reports that still need triage: not rejected and not linked to an issue."""
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        rows = conn.execute("SELECT * FROM mt_reports WHERE status=? AND issue_id IS NULL "
                            "ORDER BY submitted_at, rowid", (PENDING,)).fetchall()
    return [row(r) for r in rows]


def _active_task(conn, issue_id):
    marks = ",".join("?" * len(OPEN_TASK))
    return conn.execute(f"SELECT * FROM mt_tasks WHERE issue_id=? AND status IN ({marks}) ORDER BY task_id DESC",
                        (issue_id, *OPEN_TASK)).fetchone()


def list_open_issues(store, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        issues = conn.execute("SELECT * FROM mt_issues WHERE status != ? ORDER BY issue_id", (RESOLVED,)).fetchall()
        result = []
        for issue in issues:
            item = row(issue)
            task = _active_task(conn, issue["issue_id"])
            item.update(task_id=task and task["task_id"], assignee_type=task and task["assignee_type"],
                        assignee=task and task["assignee"])
            reports = conn.execute("SELECT reference, description FROM mt_reports WHERE issue_id=? ORDER BY rowid",
                                   (issue["issue_id"],)).fetchall()
            item["report_count"] = len(reports)
            item["descriptions"] = [r["description"] for r in reports]
            result.append(item)
    return result


def reject_maintenance_report(store, reference, *, actor_role, actor_id, at, reason):
    require_role(actor_role, STAFF_ROLE)
    reason = text(reason, "reason")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        cur = conn.execute("UPDATE mt_reports SET status=?, rejection_reason=?, decided_by=?, decided_at=? "
                           "WHERE reference=? AND status=? AND issue_id IS NULL",
                           (REJECTED, reason, actor_id, when, reference, PENDING))
        if not cur.rowcount:
            return False
        _history(conn, "report", reference=reference, actor_id=actor_id, at=when, from_status=PENDING,
                 to_status=REJECTED, note=reason)
        reporter = conn.execute("SELECT reporter_id FROM mt_reports WHERE reference=?", (reference,)).fetchone()
        _notify(conn, reporter["reporter_id"], "Report rejected", when, reference=reference, status=REJECTED)
    return True


def create_issue(store, reference, *, actor_role, actor_id, at, priority):
    """Create an issue from an untriaged report. Return the issue ID, or None."""
    require_role(actor_role, STAFF_ROLE)
    priority = choice(priority, PRIORITIES, "priority")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        report = conn.execute("SELECT * FROM mt_reports WHERE reference=? AND status=? AND issue_id IS NULL",
                              (reference, PENDING)).fetchone()
        if not report:
            return None
        cur = conn.execute("INSERT INTO mt_issues (building, floor, room, category, asset_id, priority, status, "
                           "created_at, created_by) VALUES (?,?,?,?,?,?,?,?,?)",
                           (report["building"], report["floor"], report["room"], report["category"],
                            report["asset_id"], priority, PENDING, when, actor_id))
        issue_id = cur.lastrowid
        conn.execute("UPDATE mt_reports SET issue_id=? WHERE reference=?", (issue_id, reference))
        _history(conn, "issue", issue_id=issue_id, actor_id=actor_id, at=when, from_status=None, to_status=PENDING,
                 note=f"Created from report {reference} with {priority} priority")
        _history(conn, "report", reference=reference, issue_id=issue_id, actor_id=actor_id, at=when,
                 from_status=PENDING, to_status=PENDING, note=f"Linked to new issue {issue_id}")
    return issue_id


def link_report_to_issue(store, reference, issue_id, *, actor_role, actor_id, at):
    """Link a likely duplicate report to an open issue, without exposing other reporters."""
    require_role(actor_role, STAFF_ROLE)
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        issue = conn.execute("SELECT status FROM mt_issues WHERE issue_id=? AND status != ?",
                             (issue_id, RESOLVED)).fetchone()
        if not issue:
            return False
        cur = conn.execute("UPDATE mt_reports SET issue_id=?, status=? WHERE reference=? AND status=? "
                           "AND issue_id IS NULL", (issue_id, issue["status"], reference, PENDING))
        if not cur.rowcount:
            return False
        _history(conn, "report", reference=reference, issue_id=issue_id, actor_id=actor_id, at=when,
                 from_status=PENDING, to_status=issue["status"], note=f"Linked to issue {issue_id}")
        if issue["status"] != PENDING:
            reporter = conn.execute("SELECT reporter_id FROM mt_reports WHERE reference=?", (reference,)).fetchone()
            _notify(conn, reporter["reporter_id"], f"Report is now {issue['status']}", when, reference=reference,
                    status=issue["status"])
    return True


def _set_issue_status(conn, issue_id, new_status, actor_id, when, note=None):
    """Move the issue, its open task, and its linked reports to `new_status`, and tell each reporter."""
    old = conn.execute("SELECT status FROM mt_issues WHERE issue_id=?", (issue_id,)).fetchone()["status"]
    conn.execute("UPDATE mt_issues SET status=? WHERE issue_id=?", (new_status, issue_id))
    _history(conn, "issue", issue_id=issue_id, actor_id=actor_id, at=when, from_status=old, to_status=new_status,
             note=note)
    for report in conn.execute("SELECT reference, reporter_id FROM mt_reports WHERE issue_id=? AND status != ?",
                               (issue_id, REJECTED)).fetchall():
        conn.execute("UPDATE mt_reports SET status=? WHERE reference=?", (new_status, report["reference"]))
        _notify(conn, report["reporter_id"], f"Report is now {new_status}", when, reference=report["reference"],
                status=new_status)


def assign_issue(store, issue_id, *, actor_role, actor_id, at, technician_id=None, contractor_name=None):
    require_role(actor_role, STAFF_ROLE)
    if bool(technician_id) == bool(contractor_name):
        raise ValueError("assignee")
    if technician_id:
        assignee_type, assignee = "technician", choice(technician_id, TECHNICIANS, "technician_id")
    else:
        assignee_type, assignee = "contractor", text(contractor_name, "contractor_name")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        issue = conn.execute("SELECT status FROM mt_issues WHERE issue_id=? AND status IN (?,?,?)",
                             (issue_id, PENDING, ASSIGNED, IN_PROGRESS)).fetchone()
        if not issue:
            return False
        previous = _active_task(conn, issue_id)
        if previous:
            conn.execute("UPDATE mt_tasks SET status=? WHERE task_id=?", (REASSIGNED, previous["task_id"]))
        cur = conn.execute("INSERT INTO mt_tasks (issue_id, assignee_type, assignee, assigned_at, assigned_by, status) "
                           "VALUES (?,?,?,?,?,?)", (issue_id, assignee_type, assignee, when, actor_id, ASSIGNED))
        note = f"Assigned to {assignee}" + (" (reassigned)" if previous else "")
        _set_issue_status(conn, issue_id, ASSIGNED, actor_id, when, note)
        if assignee_type == "technician":
            _notify(conn, assignee, "Task assigned", when, issue_id=issue_id, task_id=cur.lastrowid, status=ASSIGNED)
    return True


def _task_for_actor(conn, task_id, actor_role, actor_id, statuses):
    marks = ",".join("?" * len(statuses))
    task = conn.execute(f"SELECT * FROM mt_tasks WHERE task_id=? AND status IN ({marks})",
                        (task_id, *statuses)).fetchone()
    if not task:
        return None
    # Technicians update only their own tasks; Facilities records progress for contractors (§2, §4).
    if actor_role == TECH_ROLE and (task["assignee_type"], task["assignee"]) != ("technician", actor_id):
        return None
    if actor_role == STAFF_ROLE and task["assignee_type"] != "contractor":
        return None
    return task


def add_task_update(store, task_id, *, actor_role, actor_id, at, note):
    require_role(actor_role, TECH_ROLE, STAFF_ROLE)
    note = text(note, "note")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        task = _task_for_actor(conn, task_id, actor_role, actor_id, (ASSIGNED, IN_PROGRESS))
        if not task:
            return False
        conn.execute("INSERT INTO mt_task_updates (task_id, actor_id, at, note) VALUES (?,?,?,?)",
                     (task_id, actor_id, when, note))
        if task["status"] == ASSIGNED:
            conn.execute("UPDATE mt_tasks SET status=? WHERE task_id=?", (IN_PROGRESS, task_id))
            _set_issue_status(conn, task["issue_id"], IN_PROGRESS, actor_id, when, note)
    return True


def complete_task(store, task_id, *, actor_role, actor_id, at, note):
    """Mark the work done. Only Facilities can then verify and close it."""
    require_role(actor_role, TECH_ROLE, STAFF_ROLE)
    note = text(note, "note")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        task = _task_for_actor(conn, task_id, actor_role, actor_id, (ASSIGNED, IN_PROGRESS))
        if not task:
            return False
        conn.execute("INSERT INTO mt_task_updates (task_id, actor_id, at, note) VALUES (?,?,?,?)",
                     (task_id, actor_id, when, note))
        conn.execute("UPDATE mt_tasks SET status=? WHERE task_id=?", (AWAITING, task_id))
        _set_issue_status(conn, task["issue_id"], AWAITING, actor_id, when, note)
    return True


def verify_issue(store, issue_id, *, actor_role, actor_id, at, approved, reason=None):
    require_role(actor_role, STAFF_ROLE)
    reason = optional_text(reason, "reason")
    if not approved and not reason:
        raise ValueError("reason")
    when = campus(at, "at").isoformat()
    with _db(store) as conn, conn:
        if not conn.execute("SELECT 1 FROM mt_issues WHERE issue_id=? AND status=?", (issue_id, AWAITING)).fetchone():
            return False
        task = _active_task(conn, issue_id)
        if approved:
            conn.execute("UPDATE mt_tasks SET status=? WHERE task_id=?", (RESOLVED, task["task_id"]))
            _set_issue_status(conn, issue_id, RESOLVED, actor_id, when, reason or "Repair verified")
        else:
            conn.execute("UPDATE mt_tasks SET status=? WHERE task_id=?", (IN_PROGRESS, task["task_id"]))
            _set_issue_status(conn, issue_id, IN_PROGRESS, actor_id, when, reason)
            if task["assignee_type"] == "technician":
                _notify(conn, task["assignee"], "Rework requested", when, issue_id=issue_id,
                        task_id=task["task_id"], status=IN_PROGRESS)
    return True


def list_technician_tasks(store, *, actor_role, technician_id):
    """The technician's open tasks, with location and work details but no reporter identities."""
    require_role(actor_role, TECH_ROLE)
    with _db(store) as conn:
        marks = ",".join("?" * len(OPEN_TASK))
        tasks = conn.execute(
            f"SELECT t.task_id, t.issue_id, t.status, t.assigned_at, i.building, i.floor, i.room, i.category, "
            f"i.asset_id, i.priority FROM mt_tasks t JOIN mt_issues i USING (issue_id) WHERE t.assignee_type="
            f"'technician' AND t.assignee=? AND t.status IN ({marks}) ORDER BY t.task_id",
            (technician_id, *OPEN_TASK)).fetchall()
        result = []
        for task in tasks:
            item = row(task)
            item["descriptions"] = [r["description"] for r in conn.execute(
                "SELECT description FROM mt_reports WHERE issue_id=? ORDER BY rowid", (task["issue_id"],))]
            item["updates"] = [row(u) for u in conn.execute(
                "SELECT at, note FROM mt_task_updates WHERE task_id=? ORDER BY id", (task["task_id"],))]
            result.append(item)
    return result


def has_open_locker_issue(store, locker_id):
    with _db(store) as conn:
        return conn.execute("SELECT 1 FROM mt_issues WHERE category=? AND asset_id=? AND status != ?",
                            (LOCKER_CATEGORY, locker_id, RESOLVED)).fetchone() is not None


def get_issue_history(store, issue_id, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(h) for h in conn.execute(
            "SELECT actor_id, at, from_status, to_status, note FROM mt_history WHERE kind='issue' AND issue_id=? "
            "ORDER BY id", (issue_id,))]


def get_report_history(store, reference, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(h) for h in conn.execute(
            "SELECT actor_id, at, from_status, to_status, note FROM mt_history WHERE kind='report' AND reference=? "
            "ORDER BY id", (reference,))]


def list_student_maintenance_notifications(store, *, reporter_id):
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, status, message, created_at FROM mt_notifications WHERE recipient=? "
            "AND reference IS NOT NULL ORDER BY id", (reporter_id,))]


def list_technician_notifications(store, *, actor_role, technician_id):
    require_role(actor_role, TECH_ROLE)
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT issue_id, task_id, status, message, created_at FROM mt_notifications WHERE recipient=? "
            "AND task_id IS NOT NULL ORDER BY id", (technician_id,))]


def list_facilities_maintenance_notifications(store, *, actor_role):
    require_role(actor_role, STAFF_ROLE)
    with _db(store) as conn:
        return [row(n) for n in conn.execute(
            "SELECT reference, status, message, created_at FROM mt_notifications WHERE recipient=? ORDER BY id",
            (STAFF_RECIPIENT,))]
