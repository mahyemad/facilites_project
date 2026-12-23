"""Facilities Department demo: all seven Facilities modules (CR-26).

Every page uses the same layout: the Facilities Department header, the signed-in account and the
module menu, then a heading that starts with the module name, that module's own links, and the
page content. The app uses only the Python standard library and synthetic accounts.
"""

import html
import re
import urllib.parse
from datetime import datetime, time
from http.cookies import SimpleCookie
from secrets import token_urlsafe

import after_hours
import complaints
import golf_cart
import lockers
import lost_found
import maintenance
import visitor_requests
from facilities_common import CAMPUS_TIME


# ---------------------------------------------------------------------------
# Accounts, modules, and menus
# ---------------------------------------------------------------------------

ACCOUNTS = {"student-a": "student", "student-b": "student", "reviewer-a": "facilities",
            "head-a": "facilities_head", "finance-a": "finance",
            "technician-a": "technician", "technician-b": "technician"}
ACCOUNT_NAMES = {"student-a": "Student A", "student-b": "Student B", "reviewer-a": "Facilities reviewer",
                 "head-a": "Facilities Head", "finance-a": "Finance officer",
                 "technician-a": "Technician A", "technician-b": "Technician B"}

AFTER_HOURS = "After-Hours Access"
VISITORS = "Visitor Requests"

# The links for each module and role, in the order they appear in the menu and on the pages.
AFTER_HOURS_STUDENT = (("/requests", "My requests"), ("/requests/new", "New request"),
                       ("/notifications", "Notifications"))
VISITORS_STUDENT = (("/visitors", "My requests"), ("/visitors/new", "New request"),
                    ("/visitors/notifications", "Notifications"))
AFTER_HOURS_STAFF = (("/facilities", "Pending requests"),)
VISITORS_STAFF = (("/facilities/visitors", "Pending requests"),)
# The other five modules' names and links are at the top of their page sections below.

# Which role may open each part of the site. A path matches a prefix when it equals the prefix or
# continues it with "/".
PATH_ROLES = (
    ("/requests", "student"), ("/notifications", "student"), ("/visitors", "student"),
    ("/complaints", "student"), ("/transport", "student"), ("/lockers", "student"),
    ("/lost-found", "student"),
    # /maintenance is open to every signed-in account: students and staff both report problems (CR-42).
    ("/facilities", "facilities"), ("/head", "facilities_head"), ("/finance", "finance"),
    ("/technician", "technician"),
)

HEADER = "<header><strong>Facilities Department</strong></header>"

# One simple built-in style sheet for every page (CR-49). It styles the existing elements only, so
# the page markup stays the same, and it loads nothing from outside the app.
STYLE = """
body { margin: 0; min-height: 100vh; padding: 0 32px 32px; box-sizing: border-box; background: #f5f6f8;
       color: #1f2933; font: 15px/1.5 "Segoe UI", Arial, sans-serif; }
header { margin: 0 -32px 12px; padding: 14px 32px; background: #1f4e79; color: #fff; font-size: 20px; }
nav { margin: 8px 0; padding: 8px 12px; background: #fff; border: 1px solid #d5dae1; border-radius: 6px; }
hr { border: 0; border-top: 1px solid #d5dae1; margin: 12px 0; }
h1 { font-size: 24px; margin: 16px 0 8px; color: #1f4e79; }
h2 { font-size: 18px; margin: 20px 0 8px; padding-bottom: 4px; border-bottom: 1px solid #d5dae1; }
a { color: #1f4e79; }
a:hover { color: #0b2e4f; }
ul { padding: 0; list-style: none; }
li, dl { background: #fff; border: 1px solid #d5dae1; border-radius: 6px; padding: 10px 12px; margin: 0 0 8px; }
dt { font-weight: 600; }
dd { margin: 0 0 6px; }
form { margin: 8px 0; }
label { display: inline-block; margin: 2px 0; }
input, select, textarea { font: inherit; padding: 5px 8px; border: 1px solid #b8c0cc; border-radius: 4px;
                          background: #fff; }
button { font: inherit; padding: 6px 14px; border: 0; border-radius: 4px; background: #1f4e79; color: #fff;
         cursor: pointer; }
button:hover { background: #0b2e4f; }
[role="alert"] { padding: 8px 12px; border: 1px solid #e0b4b4; border-radius: 4px; background: #fdecec;
                 color: #8a1f1f; }
"""
SECURITY_NOTE = (
    "<p>Approval in this app does not mean Security has been told or that the visitor has arrived."
    " Facilities tells Security separately.</p>"
)
REAPPROVAL_NOTICE = (
    "<p>This request is approved. If you change the date, hours, or location, it needs a new "
    "approval and you must not rely on the earlier approval.</p>"
)

REQUEST_FIELDS = (
    ("stay_date", "Date", "date"),
    ("start_time", "Start time", "time"),
    ("expected_departure_time", "Expected departure", "time"),
    ("building", "Building", "text"),
    ("room", "Room", "text"),
    ("reason", "Reason", "text"),
)
VISIT_FIELDS = (
    ("visitor_name", "Visitor name", "text"),
    ("visit_date", "Visit date", "date"),
    ("expected_arrival_time", "Expected arrival", "time"),
    ("expected_departure_time", "Expected departure", "time"),
    ("reason", "Reason for visit", "text"),
)


# ---------------------------------------------------------------------------
# Shared page helpers
# ---------------------------------------------------------------------------

def escape(value):
    return html.escape(str(value))


def link_row(links):
    return "<p>" + " | ".join(f'<a href="{href}">{text}</a>' for href, text in links) + "</p>"


def layout(heading, links, *parts):
    """Heading, the module's own links, then the page content."""
    return f"<h1>{heading}</h1>{link_row(links)}" + "".join(parts)


def item_list(items, empty):
    return f"<ul>{''.join(f'<li>{item}</li>' for item in items)}</ul>" if items else f"<p>{empty}</p>"


def details(record, fields):
    return "<dl>" + "".join(
        f"<dt>{label}</dt><dd>{escape(record[name])}</dd>" for name, label, _ in fields
    ) + "</dl>"


def form(fields, values, button, action=""):
    inputs = "".join(
        f'<p><label>{label} <input type="{kind}" name="{name}" '
        f'value="{escape(values.get(name, ""))}" required></label></p>'
        for name, label, kind in fields
    )
    target = f' action="{action}"' if action else ""
    return f'<form method="post"{target}>{inputs}<button>{button}</button></form>'


def alert(message):
    return f'<p role="alert">{escape(message)}</p>' if message else ""


def respond(start_response, status, body="", headers=()):
    start_response(status, [("Content-Type", "text/html; charset=utf-8"), *headers])
    return [body.encode("utf-8")]


def message_page(start_response, status, heading, message, back, headers=()):
    """A short page for errors and refused actions, with a link back."""
    href, text = back
    body = f'<h1>{heading}</h1><p>{escape(message)}</p><p><a href="{href}">{text}</a></p>'
    return respond(start_response, status, body, headers)


def time_range(start, end):
    return f"{start:%H:%M}–{end:%H:%M}"


def read_post(environ):
    size = int(environ.get("CONTENT_LENGTH", 0) or 0)
    return urllib.parse.parse_qs(environ["wsgi.input"].read(size).decode(), keep_blank_values=True)


def form_values(environ, fields):
    data = read_post(environ)
    return {name: data.get(name, [""])[0] for name, _, _ in fields}


# Form controls and the Request object used by the five modules added in D3 (CR-26)

def input_field(name, label, kind="text", value="", required=True):
    need = " required" if required else ""
    return (f'<p><label>{label} <input type="{kind}" name="{name}" value="{escape(value)}"{need}>'
            f"</label></p>")


def select(name, label, options, selected="", required=True):
    """A drop-down list. `options` are (value, text) pairs."""
    need = " required" if required else ""
    choices = "".join(
        f'<option value="{escape(value)}"{" selected" if str(value) == str(selected) else ""}>{escape(text)}</option>'
        for value, text in options)
    return f'<p><label>{label} <select name="{name}"{need}>{choices}</select></label></p>'


def button_form(action, button, *controls):
    """A POST form with its own controls and a submit button."""
    return f'<form method="post" action="{escape(action)}">{"".join(controls)}<button>{button}</button></form>'


def post_form(button, *controls):
    return f'<form method="post">{"".join(controls)}<button>{button}</button></form>'


def stamp(value):
    return f"{value:%Y-%m-%d %H:%M}" if value else ""


def error_text(error):
    return f"Check {str(error).replace('_', ' ')} and try again."


class Request:
    """One browser request: who is signed in, what they asked for, and how to answer."""

    def __init__(self, store, path, method, environ, user_id, role, start_response):
        self.store, self.path, self.method, self.environ = store, path, method, environ
        self.user_id, self.role, self.start_response = user_id, role, start_response
        self.parts = path.split("/")
        self._post = None

    def post(self):
        if self._post is None:
            self._post = read_post(self.environ)
        return self._post

    def value(self, name):
        return self.post().get(name, [""])[0]

    def values(self, names):
        return {name: self.value(name) for name in names}

    def page(self, heading, links, *parts, status="200 OK"):
        return respond(self.start_response, status, layout(heading, links, *parts))

    def redirect(self, location):
        return respond(self.start_response, "303 See Other", headers=[("Location", location)])

    def message(self, status, heading, message, back, headers=()):
        return message_page(self.start_response, status, heading, message, back, headers)

    def not_found(self, back, what="record"):
        return self.message("404 Not Found", "Not found", f"This {what} does not exist or is not yours.", back)

    def conflict(self, heading, message, back):
        return self.message("409 Conflict", heading, message, back)

    def post_only(self, back):
        """Return a 405 page unless this is a POST, else None."""
        if self.method != "POST":
            return self.message("405 Method Not Allowed", "Not allowed", "Use the form on the page.", back,
                                [("Allow", "POST")])
        return None


def campus_now():
    return datetime.now(CAMPUS_TIME)


def menu(user_id, role):
    """Link to the role's modules side by side. Each page shows its module's own links."""
    modules = " | ".join(f'<a href="{links[0][0]}">{module}</a>' for module, links in MENUS[role])
    return (f'<p>Signed in as {ACCOUNT_NAMES[user_id]} · <a href="/login">Switch account</a></p>'
            f"<nav>{modules}</nav><hr>")


# ---------------------------------------------------------------------------
# Form handling
# ---------------------------------------------------------------------------

def save_form(values, fields, time_fields, save):
    """Convert the time fields, then save. Return the result and an error message, if any."""
    converted = dict(values)
    field = time_fields[0]
    try:
        for field in time_fields:
            converted[field] = time.fromisoformat(values[field])
        return save(**converted), None
    except ValueError as error:
        if str(error) == "started":
            raise
        known = {name for name, _, _ in fields}
        invalid = str(error) if str(error) in known else field
        return None, f"Check {invalid.replace('_', ' ')} and try again."


# ---------------------------------------------------------------------------
# After-Hours Access pages
# ---------------------------------------------------------------------------

def stay_form_page(error=None, values=None, *, heading=f"{AFTER_HOURS} · New request", notice="",
                   button="Submit"):
    return layout(heading, AFTER_HOURS_STUDENT, notice, alert(error),
                  form(REQUEST_FIELDS, values or {}, button))


def stay_summary(request):
    return (f'{request["stay_date"]} {time_range(request["start_time"], request["expected_departure_time"])}'
            f' · {escape(request["building"])} / {escape(request["room"])}')


def stay_history(events):
    """Show staff the request's decisions and edits."""
    labels = {name: label for name, label, _ in REQUEST_FIELDS}
    items = []
    for event in events:
        changes = [
            f'{labels[field]}: {escape(change["old"])} → {escape(change["new"])}'
            for field, change in (event["changes"] or {}).items()
        ]
        if not changes and event["new_room"]:
            changes = [f'Room: {escape(event["old_room"] or "")} → {escape(event["new_room"])}']
        items.append(
            f'{event["decided_at"]:%Y-%m-%d %H:%M} · {escape(event["actor_id"])} · '
            f'{escape(event["from_status"])} → {escape(event["to_status"])}'
            + (item_list(changes, "") if changes else "")
        )
    return "<h2>History</h2>" + item_list(items, "") if items else ""


def after_hours_student(store_path, path, method, environ, user_id, start_response):
    """Serve the student's After-Hours pages, or return None for other paths."""
    if not (path in {"/requests", "/notifications"} or path.startswith("/requests/")):
        return None
    back = ("/requests", "My requests")
    if path == "/requests/new":
        if method == "GET":
            return respond(start_response, "200 OK", stay_form_page())
        values = form_values(environ, REQUEST_FIELDS)
        receipt, error = save_form(
            values, REQUEST_FIELDS, ("start_time", "expected_departure_time"),
            lambda **fields: after_hours.submit_request(
                store_path, student_id=user_id, submitted_at=datetime.now(after_hours.CAMPUS_TIME), **fields))
        if error:
            return respond(start_response, "400 Bad Request", stay_form_page(error, values))
        return respond(start_response, "303 See Other", headers=[("Location", f"/requests/{receipt['reference']}")])

    if path == "/requests":
        requests = after_hours.list_student_requests(store_path, student_id=user_id)
        items = [
            f'<a href="/requests/{escape(r["reference"])}">Request {escape(r["reference"])}</a> · '
            f'{stay_summary(r)} · Status: {escape(r["status"])}'
            for r in requests
        ]
        return respond(start_response, "200 OK",
                       layout(f"{AFTER_HOURS} · My requests", AFTER_HOURS_STUDENT, item_list(items, "No requests.")))

    if path == "/notifications":
        items = [
            f'Status: {escape(item["status"])} · '
            + (f'{item["created_at"]:%Y-%m-%d %H:%M}' if item["created_at"] else "Time not recorded")
            + f' · {escape(item["event"] or "Update")} · '
            f'<a href="/requests/{escape(item["reference"])}">View request</a>'
            for item in reversed(after_hours.list_student_notifications(store_path, student_id=user_id))
        ]
        return respond(start_response, "200 OK",
                       layout(f"{AFTER_HOURS} · Notifications", AFTER_HOURS_STUDENT,
                              item_list(items, "No notifications.")))

    parts = path.split("/")
    if len(parts) == 4 and parts[3] in {"edit", "cancel"}:
        return change_stay(store_path, parts[2], parts[3], method, environ, user_id, start_response)

    if len(parts) == 3 and parts[2]:
        request = after_hours.get_student_request(store_path, parts[2], student_id=user_id)
        if not request:
            return message_page(start_response, "404 Not Found", "Not found",
                                "This request does not exist or is not yours.", back)
        controls = ""
        if after_hours.can_change_request(request, datetime.now(after_hours.CAMPUS_TIME)):
            link = f"/requests/{escape(parts[2])}"
            controls = (f'<p><a href="{link}/edit">Edit request</a></p>'
                        f'<form method="post" action="{link}/cancel"><button>Cancel request</button></form>')
        return respond(start_response, "200 OK", layout(
            f"{AFTER_HOURS} · Request {escape(parts[2])}", AFTER_HOURS_STUDENT,
            f'<p>Status: {escape(request["status"])}</p>', details(request, REQUEST_FIELDS), controls))
    return None


def change_stay(store_path, ref, action, method, environ, user_id, start_response):
    """Edit or cancel an upcoming After-Hours request."""
    request = after_hours.get_student_request(store_path, ref, student_id=user_id)
    if not request:
        return message_page(start_response, "404 Not Found", "Not found",
                            "This request does not exist or is not yours.", ("/requests", "My requests"))
    detail_path = f"/requests/{ref}"
    allowed = {"GET", "POST"} if action == "edit" else {"POST"}
    if method not in allowed:
        return message_page(start_response, "405 Method Not Allowed", "Not allowed",
                            "Use the buttons on the request page.", (escape(detail_path), "Back to request"),
                            [("Allow", ", ".join(sorted(allowed)))])

    now = datetime.now(after_hours.CAMPUS_TIME)
    changed = False
    if after_hours.can_change_request(request, now):
        page_options = {
            "heading": f"{AFTER_HOURS} · Edit request",
            "notice": REAPPROVAL_NOTICE if request["status"] == "Approved" else "",
            "button": "Save changes",
        }
        if method == "GET":
            values = {name: str(request[name]) for name, _, _ in REQUEST_FIELDS}
            return respond(start_response, "200 OK", stay_form_page(values=values, **page_options))
        try:
            if action == "edit":
                values = form_values(environ, REQUEST_FIELDS)
                status, error = save_form(
                    values, REQUEST_FIELDS, ("start_time", "expected_departure_time"),
                    lambda **fields: after_hours.edit_request(
                        store_path, ref, student_id=user_id, edited_at=now, **fields))
                if error:
                    return respond(start_response, "400 Bad Request",
                                   stay_form_page(error, values, **page_options))
                changed = status is not None
            else:
                changed = after_hours.cancel_request(store_path, ref, student_id=user_id, cancelled_at=now)
        except ValueError:
            # The stay started after the page checked whether it could be changed.
            changed = False
    if not changed:
        return message_page(start_response, "409 Conflict", f"{AFTER_HOURS} · Request not changed",
                            "This request can no longer be changed.", (escape(detail_path), "Back to request"))
    return respond(start_response, "303 See Other", headers=[("Location", detail_path)])


def after_hours_staff(store_path, path, method, environ, user_id, role, start_response):
    """Serve the Facilities After-Hours pages, or return None for other paths."""
    if path.startswith("/facilities/visitors"):
        return None
    back = ("/facilities", "Back to pending requests")
    if path == "/facilities":
        cards = "".join(
            f'<details><summary>Request {escape(r["reference"])} · {stay_summary(r)}</summary>'
            f'<p>Student {escape(r["student_id"])}</p>{details(r, REQUEST_FIELDS)}'
            + stay_history(after_hours.get_request_history(store_path, r["reference"], actor_role=role))
            + f'<form method="post" action="/facilities/{escape(r["reference"])}/approve">'
            f'<input type="hidden" name="version" value="{r["version"]}">'
            '<button>Approve</button></form>'
            f'<form method="post" action="/facilities/{escape(r["reference"])}/reject">'
            f'<input type="hidden" name="version" value="{r["version"]}">'
            '<label>Rejection reason <input name="reason" required></label> '
            '<button>Reject</button></form></details>'
            for r in after_hours.list_pending_requests(store_path, actor_role=role)
        )
        return respond(start_response, "200 OK", layout(
            f"{AFTER_HOURS} · Pending requests", AFTER_HOURS_STAFF, cards or "<p>No pending requests.</p>"))

    parts = path.split("/")
    if len(parts) == 4 and parts[3] in {"approve", "reject"}:
        ref, action = parts[2], parts[3]
        if method != "POST":
            return message_page(start_response, "405 Method Not Allowed", "Not allowed",
                                "Use the decision form.", back, [("Allow", "POST")])
        data = read_post(environ)
        version = data.get("version", [None])[0]
        decided_at = datetime.now(after_hours.CAMPUS_TIME)
        if action == "reject":
            reason = data.get("reason", [""])[0].strip()
            if not reason:
                return message_page(start_response, "400 Bad Request", f"{AFTER_HOURS} · Decision not saved",
                                    "Enter a rejection reason.", back)
            decided = after_hours.reject_request(
                store_path, ref, actor_role=role, actor_id=user_id, decided_at=decided_at,
                reason=reason, expected_version=version)
        else:
            decided = after_hours.approve_request(
                store_path, ref, actor_role=role, actor_id=user_id, decided_at=decided_at,
                expected_version=version)
        if not decided:
            current = after_hours.get_request(store_path, ref)
            if version is not None and current and current["status"] == "Pending Approval":
                message = ("This request changed after you opened it. No decision was saved. "
                           "Review the latest details and try again.")
            else:
                message = "This request is no longer pending."
            return message_page(start_response, "409 Conflict", f"{AFTER_HOURS} · Decision not saved",
                                message, back)
        return respond(start_response, "303 See Other", headers=[("Location", "/facilities")])
    return None


# ---------------------------------------------------------------------------
# Visitor Requests pages
# ---------------------------------------------------------------------------

def visit_form_page(error=None, values=None):
    return layout(f"{VISITORS} · New request", VISITORS_STUDENT, alert(error),
                  form(VISIT_FIELDS, values or {}, "Submit"))


def visit_summary(request):
    return (f'{request["visit_date"]} {time_range(request["expected_arrival_time"], request["expected_departure_time"])}'
            f' · {escape(request["visitor_name"])}')


def visitors_student(store_path, path, method, environ, user_id, start_response):
    """Serve the student's Visitor pages, or return None for other paths."""
    if not (path == "/visitors" or path.startswith("/visitors/")):
        return None
    if path == "/visitors/new":
        if method == "GET":
            return respond(start_response, "200 OK", visit_form_page())
        values = form_values(environ, VISIT_FIELDS)
        receipt, error = save_form(
            values, VISIT_FIELDS, ("expected_arrival_time", "expected_departure_time"),
            lambda **fields: visitor_requests.submit_visitor_request(
                store_path, student_id=user_id, submitted_at=datetime.now(after_hours.CAMPUS_TIME), **fields))
        if error:
            return respond(start_response, "400 Bad Request", visit_form_page(error, values))
        return respond(start_response, "303 See Other", headers=[("Location", f"/visitors/{receipt['reference']}")])

    if path == "/visitors":
        items = [
            f'<a href="/visitors/{escape(r["reference"])}">Request {escape(r["reference"])}</a> · '
            f'{visit_summary(r)} · Status: {escape(r["status"])}'
            for r in visitor_requests.list_student_visitor_requests(store_path, student_id=user_id)
        ]
        return respond(start_response, "200 OK",
                       layout(f"{VISITORS} · My requests", VISITORS_STUDENT, item_list(items, "No requests.")))

    if path == "/visitors/notifications":
        items = [
            f'Status: {escape(item["status"])} · {item["created_at"]:%Y-%m-%d %H:%M} · '
            f'Visit on {item["visit_date"]} · '
            f'<a href="/visitors/{escape(item["reference"])}">View request</a>'
            for item in reversed(visitor_requests.list_student_visitor_notifications(store_path, student_id=user_id))
        ]
        return respond(start_response, "200 OK",
                       layout(f"{VISITORS} · Notifications", VISITORS_STUDENT, item_list(items, "No notifications.")))

    parts = path.split("/")
    if len(parts) == 3 and parts[2]:
        request = visitor_requests.get_student_visitor_request(store_path, parts[2], student_id=user_id)
        if not request:
            return message_page(start_response, "404 Not Found", "Not found",
                                "This request does not exist or is not yours.", ("/visitors", "My requests"))
        note = SECURITY_NOTE if request["status"] == "Approved" else ""
        return respond(start_response, "200 OK", layout(
            f"{VISITORS} · Request {escape(request['reference'])}", VISITORS_STUDENT,
            f'<p>Status: {escape(request["status"])}</p>', details(request, VISIT_FIELDS), note))
    return None


def visitors_staff(store_path, path, method, environ, user_id, role, start_response):
    """Serve the Facilities Visitor pages, or return None for other paths."""
    if not (path == "/facilities/visitors" or path.startswith("/facilities/visitors/")):
        return None
    back = ("/facilities/visitors", "Back to pending requests")
    if path == "/facilities/visitors":
        cards = "".join(
            f'<details><summary>Request {escape(r["reference"])} · {visit_summary(r)}</summary>'
            f'<p>Student {escape(r["student_id"])}</p>{details(r, VISIT_FIELDS)}'
            f'<form method="post" action="/facilities/visitors/{escape(r["reference"])}/approve">'
            '<button>Approve</button></form>'
            f'<form method="post" action="/facilities/visitors/{escape(r["reference"])}/reject">'
            '<label>Rejection reason (optional, staff only) <input name="reason"></label> '
            '<button>Reject</button></form></details>'
            for r in visitor_requests.list_pending_visitor_requests(store_path, actor_role=role)
        )
        return respond(start_response, "200 OK", layout(
            f"{VISITORS} · Pending requests", VISITORS_STAFF, SECURITY_NOTE,
            cards or "<p>No pending requests.</p>"))

    parts = path.split("/")
    if len(parts) == 5 and parts[4] in {"approve", "reject"}:
        if method != "POST":
            return message_page(start_response, "405 Method Not Allowed", "Not allowed",
                                "Use the decision form.", back, [("Allow", "POST")])
        actor = {"actor_role": role, "actor_id": user_id, "decided_at": datetime.now(after_hours.CAMPUS_TIME)}
        if parts[4] == "approve":
            decided = visitor_requests.approve_visitor_request(store_path, parts[3], **actor)
        else:
            reason = read_post(environ).get("reason", [""])[0].strip() or None
            decided = visitor_requests.reject_visitor_request(store_path, parts[3], reason=reason, **actor)
        if not decided:
            return message_page(start_response, "409 Conflict", f"{VISITORS} · Decision not saved",
                                "This visitor request is no longer pending.", back)
        return respond(start_response, "303 See Other", headers=[("Location", "/facilities/visitors")])
    return None


# ---------------------------------------------------------------------------
# Complaints pages (CM-BROWSER)
# ---------------------------------------------------------------------------

COMPLAINTS = "Complaints"
COMPLAINTS_STUDENT = (("/complaints", "My complaints"), ("/complaints/new", "New complaint"),
                 ("/complaints/notifications", "Notifications"))
COMPLAINTS_HEAD = (("/head/complaints", "Complaint queue"), ("/head/complaints/resolved", "Resolved complaints"))

COMPLAINTS_TYPE_OPTIONS = [("", "Choose a category and type")] + [
    (f"{category}|{sub}", f"{category} — {sub}")
    for category, subs in complaints.CATEGORIES.items() for sub in subs]
COMPLAINTS_FORM_FIELDS = ("complaint_type", "other_detail", "location", "incident_date", "incident_time", "description",
               "staff_involved")
COMPLAINTS_SHOWN = (("category", "Category"), ("subcategory", "Type"), ("other_detail", "Other details"),
         ("location", "Location"), ("incident_date", "Incident date"), ("incident_time", "Approximate time"),
         ("description", "Description"), ("staff_involved", "Staff member involved"))


def complaints_summary(complaint):
    return (f'{escape(complaint["category"])} — {escape(complaint["subcategory"])} · '
            f'submitted {stamp(complaint["submitted_at"])}')


def complaints_fields(complaint):
    rows = []
    for name, label in COMPLAINTS_SHOWN:
        value = complaint.get(name)
        if value in (None, ""):
            continue
        shown = f"{value:%H:%M}" if name == "incident_time" else value
        rows.append(f"<dt>{label}</dt><dd>{escape(shown)}</dd>")
    return "<dl>" + "".join(rows) + "</dl>"


def complaints_thread(complaint):
    items = []
    for request in complaint["information_requests"]:
        reply = (f'<br>Your reply ({stamp(request["replied_at"])}): {escape(request["reply"])}'
                 if request["reply"] else "<br>Waiting for a reply.")
        items.append(f'Question ({stamp(request["asked_at"])}): {escape(request["question"])}{reply}')
    return "<h2>Information requests</h2>" + item_list(items, "") if items else ""


def complaints_form_page(req, error=None, values=None):
    values = values or {}
    controls = (
        select("complaint_type", "Category and type", COMPLAINTS_TYPE_OPTIONS, values.get("complaint_type", "")),
        input_field("other_detail", "If you chose Other, describe it", value=values.get("other_detail", ""),
              required=False),
        input_field("location", f"Location, cafeteria, building or area (or {complaints.NOT_APPLICABLE})",
              value=values.get("location", "")),
        input_field("incident_date", "Incident date", "date", values.get("incident_date", "")),
        input_field("incident_time", "Approximate time", "time", values.get("incident_time", "")),
        input_field("description", "Description", value=values.get("description", "")),
        input_field("staff_involved", "Staff member involved (optional)", value=values.get("staff_involved", ""),
              required=False),
    )
    note = "<p>You cannot edit a complaint after you submit it. The Facilities Head may ask you for more details.</p>"
    return req.page(f"{COMPLAINTS} · New complaint", COMPLAINTS_STUDENT, note, alert(error), post_form("Submit", *controls),
                    status="400 Bad Request" if error else "200 OK")


def complaints_student(req):
    if not (req.path == "/complaints" or req.path.startswith("/complaints/")):
        return None
    back = ("/complaints", "My complaints")
    if req.path == "/complaints/new":
        if req.method == "GET":
            return complaints_form_page(req)
        values = req.values(COMPLAINTS_FORM_FIELDS)
        category, _, subcategory = values["complaint_type"].partition("|")
        try:
            receipt = complaints.submit_complaint(
                req.store, student_id=req.user_id, submitted_at=campus_now(), category=category, subcategory=subcategory,
                location=values["location"], incident_date=values["incident_date"],
                incident_time=values["incident_time"], description=values["description"],
                staff_involved=values["staff_involved"], other_detail=values["other_detail"])
        except ValueError as error:
            return complaints_form_page(req, error_text(error), values)
        return req.redirect(f"/complaints/{receipt['reference']}")

    if req.path == "/complaints":
        items = [f'<a href="/complaints/{escape(c["reference"])}">Complaint {escape(c["reference"])}</a> · '
                 f'{complaints_summary(c)} · Status: {escape(c["status"])}'
                 for c in complaints.list_student_complaints(req.store, student_id=req.user_id)]
        return req.page(f"{COMPLAINTS} · My complaints", COMPLAINTS_STUDENT, item_list(items, "No complaints."))

    if req.path == "/complaints/notifications":
        items = [f'Status: {escape(n["status"])} · {stamp(n["created_at"])} · {escape(n["event"])} · '
                 f'<a href="/complaints/{escape(n["reference"])}">View complaint</a>'
                 for n in reversed(complaints.list_student_complaint_notifications(req.store, student_id=req.user_id))]
        return req.page(f"{COMPLAINTS} · Notifications", COMPLAINTS_STUDENT, item_list(items, "No notifications."))

    parts = req.parts
    if len(parts) not in (3, 4) or not parts[2] or (len(parts) == 4 and parts[3] != "reply"):
        return None
    reference = parts[2]
    complaint = complaints.get_student_complaint(req.store, reference, student_id=req.user_id)
    if not complaint:
        return req.not_found(back, "complaint")
    detail = f"/complaints/{reference}"
    if len(parts) == 4:
        refused = req.post_only((escape(detail), "Back to complaint"))
        if refused:
            return refused
        try:
            replied = complaints.reply_to_information_request(req.store, reference, student_id=req.user_id,
                                                              reply=req.value("reply"), at=campus_now())
        except ValueError as error:
            return req.message("400 Bad Request", f"{COMPLAINTS} · Reply not saved", error_text(error),
                               (escape(detail), "Back to complaint"))
        if not replied:
            return req.conflict(f"{COMPLAINTS} · Reply not saved", "This complaint is not waiting for your reply.",
                                (escape(detail), "Back to complaint"))
        return req.redirect(detail)

    reply_form = ""
    if complaint["status"] == complaints.AWAITING:
        reply_form = button_form(f"{detail}/reply", "Send reply", input_field("reply", "Your reply"))
    resolution = ""
    if complaint["resolution_response"]:
        resolution = (f'<h2>Resolution</h2><p>{escape(complaint["resolution_response"])}</p>'
                      f'<p>Resolved {stamp(complaint["resolved_at"])}. If you still have concerns, submit a new '
                      f'complaint and mention this reference.</p>')
    return req.page(f"{COMPLAINTS} · Complaint {escape(reference)}", COMPLAINTS_STUDENT,
                    f'<p>Status: {escape(complaint["status"])}</p>', complaints_fields(complaint), complaints_thread(complaint),
                    reply_form, resolution)


COMPLAINTS_HEAD_ACTIONS = {
    "start": ("Start investigation", lambda req, ref, actor: complaints.start_investigation(req.store, ref, **actor)),
    "request-info": ("Request information", lambda req, ref, actor: complaints.request_information(
        req.store, ref, question=req.value("question"), **actor)),
    "note": ("Add private note", lambda req, ref, actor: complaints.add_investigation_note(
        req.store, ref, note=req.value("note"), **actor)),
    "resolve": ("Resolve", lambda req, ref, actor: complaints.resolve_complaint(
        req.store, ref, response=req.value("response"), **actor)),
}


def complaints_head_card(req, complaint):
    ref = escape(complaint["reference"])
    full = complaints.get_complaint(req.store, complaint["reference"], actor_role=req.role)
    base = f"/head/complaints/{ref}"
    status = complaint["status"]
    forms = []
    if status == complaints.PENDING:
        forms.append(button_form(f"{base}/start", "Start investigation"))
    if status in (complaints.PENDING, complaints.INVESTIGATING):
        forms.append(button_form(f"{base}/request-info", "Request information",
                                 input_field("question", "Question for the student")))
    if status != complaints.RESOLVED:
        forms.append(button_form(f"{base}/note", "Add private note", input_field("note", "Private note")))
    if status == complaints.INVESTIGATING:
        forms.append(button_form(f"{base}/resolve", "Resolve",
                                 input_field("response", "General response for the student")))
    notes = item_list([f'{stamp(n["created_at"])} · {escape(n["actor_id"])}: {escape(n["note"])}'
                       for n in full["notes"]], "No private notes.")
    thread = item_list([f'Q: {escape(r["question"])} · A: {escape(r["reply"] or "No reply yet")}'
                        for r in full["information_requests"]], "No information requests.")
    history = item_list([f'{stamp(h["at"])} · {escape(h["actor_id"])} · {escape(h["action"])} · '
                         f'{escape(h["from_status"] or "New")} → {escape(h["to_status"])}'
                         for h in full["history"]], "")
    resolution = ""
    if complaint["resolution_response"]:
        resolution = (f'<h3>Resolution ({stamp(complaint["resolved_at"])})</h3>'
                      f'<p>{escape(complaint["resolution_response"])}</p>')
    return (f'<details><summary>Complaint {ref} · {complaints_summary(complaint)} · Status: {escape(status)}</summary>'
            f'<p>Student {escape(complaint["student_id"])}</p>{complaints_fields(complaint)}'
            f"<h3>Information requests</h3>{thread}<h3>Private notes</h3>{notes}<h3>History</h3>{history}"
            + resolution + "".join(forms) + "</details>")


def complaints_head(req):
    if not (req.path == "/head/complaints" or req.path.startswith("/head/complaints/")):
        return None
    back = ("/head/complaints", "Back to the complaint queue")
    if req.path == "/head/complaints":
        alerts = [f'{stamp(n["created_at"])} · {escape(n["event"])} · Complaint {escape(n["reference"])}'
                  for n in reversed(complaints.list_head_complaint_notifications(req.store, actor_role=req.role))]
        cards = "".join(complaints_head_card(req, c) for c in complaints.list_complaint_queue(req.store, actor_role=req.role))
        return req.page(f"{COMPLAINTS} · Complaint queue", COMPLAINTS_HEAD, "<h2>Alerts</h2>", item_list(alerts[:10],
                        "No alerts."), "<h2>Open complaints</h2>", cards or "<p>No open complaints.</p>")
    if req.path == "/head/complaints/resolved":
        cards = "".join(complaints_head_card(req, c)
                        for c in complaints.list_resolved_complaints(req.store, actor_role=req.role))
        return req.page(f"{COMPLAINTS} · Resolved complaints", COMPLAINTS_HEAD,
                        cards or "<p>No resolved complaints.</p>")

    parts = req.parts
    if len(parts) != 5 or parts[4] not in COMPLAINTS_HEAD_ACTIONS:
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    label, action = COMPLAINTS_HEAD_ACTIONS[parts[4]]
    actor = {"actor_role": req.role, "actor_id": req.user_id, "at": campus_now()}
    try:
        done = action(req, parts[3], actor)
    except ValueError as error:
        return req.message("400 Bad Request", f"{COMPLAINTS} · Not saved", error_text(error), back)
    if not done:
        return req.conflict(f"{COMPLAINTS} · Not saved", f"{label} is not possible for this complaint now.", back)
    return req.redirect("/head/complaints")


# ---------------------------------------------------------------------------
# Golf Cart Transport pages (GC-BROWSER)
# ---------------------------------------------------------------------------

GOLF_CART = "Golf Cart Transport"
GOLF_CART_STUDENT = (("/transport", "My requests"), ("/transport/new", "New request"),
                 ("/transport/notifications", "Notifications"))
GOLF_CART_STAFF = (("/facilities/transport", "Requests"),)

GOLF_CART_TYPE_OPTIONS = (("single", "Single trip"), ("multiple", "Multiple trips in one day"),
                ("recurring", "Recurring on selected weekdays"))
GOLF_CART_POINT_OPTIONS = [("", "Choose a campus point")] + [(p, p) for p in golf_cart.CAMPUS_POINTS]
GOLF_CART_LEG_COUNT = 3
GOLF_CART_FORM_FIELDS = ("request_type", "reason", "trip_date", "start_date", "end_date", "lecture_schedule", "notes") + tuple(
    f"leg{n}_{part}" for n in range(1, GOLF_CART_LEG_COUNT + 1) for part in ("pickup", "destination", "time"))
GOLF_CART_NOT_GUARANTEED = "<p>A requested pickup time is not guaranteed until Facilities confirms it.</p>"


def golf_cart_clock(value):
    return f"{value:%H:%M}" if value else "—"


def golf_cart_trip_line(trip):
    line = (f'{trip["trip_date"]} · {escape(trip["pickup"])} → {escape(trip["destination"])} · '
            f'requested {golf_cart_clock(trip["requested_time"])} · confirmed {golf_cart_clock(trip["confirmed_time"])} · '
            f'Status: {escape(trip["status"])}')
    if trip.get("outcome_reason"):
        line += f' · {escape(trip["outcome_reason"])}'
    return line


def golf_cart_form_page(req, error=None, values=None, weekdays=()):
    values = values or {}
    legs = []
    for n in range(1, GOLF_CART_LEG_COUNT + 1):
        legs.append(f"<fieldset><legend>Trip {n}{' (required)' if n == 1 else ' (optional)'}</legend>"
                    + select(f"leg{n}_pickup", "Pickup", GOLF_CART_POINT_OPTIONS, values.get(f"leg{n}_pickup", ""), n == 1)
                    + select(f"leg{n}_destination", "Destination", GOLF_CART_POINT_OPTIONS,
                             values.get(f"leg{n}_destination", ""), n == 1)
                    + input_field(f"leg{n}_time", "Preferred pickup time", "time", values.get(f"leg{n}_time", ""), n == 1)
                    + "</fieldset>")
    days = "".join(
        f'<label><input type="checkbox" name="weekdays" value="{n}"{" checked" if str(n) in weekdays else ""}>'
        f"{name}</label> " for n, name in enumerate(golf_cart.WEEKDAY_NAMES))
    controls = (
        select("request_type", "Request type", GOLF_CART_TYPE_OPTIONS, values.get("request_type", "single")),
        input_field("reason", "Reason for transportation", value=values.get("reason", "")),
        input_field("trip_date", "Date (single or multiple trips)", "date", values.get("trip_date", ""), False),
        input_field("start_date", "First date (recurring)", "date", values.get("start_date", ""), False),
        input_field("end_date", f"Last date (recurring, at most {golf_cart.MAX_RECURRING_DAYS} days later)", "date",
              values.get("end_date", ""), False),
        f"<p>Weekdays (recurring): {days}</p>",
        *legs,
        input_field("lecture_schedule", "Lecture schedule (optional)", value=values.get("lecture_schedule", ""),
              required=False),
        input_field("notes", "Additional notes (optional)", value=values.get("notes", ""), required=False),
    )
    return req.page(f"{GOLF_CART} · New request", GOLF_CART_STUDENT, GOLF_CART_NOT_GUARANTEED, alert(error),
                    post_form("Submit", *controls), status="400 Bad Request" if error else "200 OK")


def golf_cart_find_trip(req, trip_id):
    """Return (request, trip) for one of the student's own trips, or (None, None)."""
    for request in golf_cart.list_student_transport_requests(req.store, student_id=req.user_id):
        for trip in request["trips"]:
            if str(trip["trip_id"]) == trip_id:
                return request, trip
    return None, None


def golf_cart_detail(req, request):
    ref = escape(request["reference"])
    now = campus_now()
    trips = []
    for trip in request["trips"]:
        line = golf_cart_trip_line(trip)
        pickup = datetime.combine(trip["trip_date"], trip["confirmed_time"] or trip["requested_time"], CAMPUS_TIME)
        if trip["status"] in golf_cart.ACTIVE_TRIP and pickup > now:
            base = f'/transport/trips/{trip["trip_id"]}'
            line += button_form(f"{base}/cancel", "Cancel this trip") + button_form(
                f"{base}/change", "Request change",
                select("pickup", "Pickup", GOLF_CART_POINT_OPTIONS, trip["pickup"]),
                select("destination", "Destination", GOLF_CART_POINT_OPTIONS, trip["destination"]),
                input_field("pickup_time", "Pickup time", "time", f'{trip["requested_time"]:%H:%M}'))
        trips.append(line)
    cancel_all = ""
    if request["status"] in (golf_cart.PENDING, golf_cart.APPROVED):
        cancel_all = button_form(f"/transport/{ref}/cancel", "Cancel all upcoming trips")
    info = (f'<p>Status: {escape(request["status"])}</p><dl><dt>Type</dt><dd>{escape(request["request_type"])}</dd>'
            f'<dt>Reason</dt><dd>{escape(request["reason"])}</dd><dt>Submitted</dt>'
            f'<dd>{stamp(request["submitted_at"])}</dd></dl>')
    return req.page(f"{GOLF_CART} · Request {ref}", GOLF_CART_STUDENT, info, GOLF_CART_NOT_GUARANTEED, "<h2>Trips</h2>",
                    item_list(trips, "No trips."), cancel_all)


def golf_cart_student(req):
    if not (req.path == "/transport" or req.path.startswith("/transport/")):
        return None
    back = ("/transport", "My requests")
    if req.path == "/transport/new":
        if req.method == "GET":
            return golf_cart_form_page(req)
        values = req.values(GOLF_CART_FORM_FIELDS)
        weekdays = req.post().get("weekdays", [])
        legs = [{"pickup": values[f"leg{n}_pickup"], "destination": values[f"leg{n}_destination"],
                 "pickup_time": values[f"leg{n}_time"]}
                for n in range(1, GOLF_CART_LEG_COUNT + 1)
                if any(values[f"leg{n}_{part}"] for part in ("pickup", "destination", "time"))]
        try:
            receipt = golf_cart.submit_transport_request(
                req.store, student_id=req.user_id, submitted_at=campus_now(), request_type=values["request_type"],
                reason=values["reason"], legs=legs, trip_date=values["trip_date"] or None,
                start_date=values["start_date"] or None, end_date=values["end_date"] or None, weekdays=weekdays,
                lecture_schedule=values["lecture_schedule"], notes=values["notes"])
        except ValueError as error:
            return golf_cart_form_page(req, error_text(error), values, weekdays)
        return req.redirect(f"/transport/{receipt['reference']}")

    if req.path == "/transport":
        items = [f'<a href="/transport/{escape(r["reference"])}">Request {escape(r["reference"])}</a> · '
                 f'{escape(r["request_type"])} · {len(r["trips"])} trip(s) · Status: {escape(r["status"])}'
                 for r in golf_cart.list_student_transport_requests(req.store, student_id=req.user_id)]
        return req.page(f"{GOLF_CART} · My requests", GOLF_CART_STUDENT, item_list(items, "No requests."))

    if req.path == "/transport/notifications":
        items = [f'{stamp(n["created_at"])} · {escape(n["message"])} · '
                 f'<a href="/transport/{escape(n["reference"])}">View request</a>'
                 for n in reversed(golf_cart.list_student_transport_notifications(req.store, student_id=req.user_id))]
        return req.page(f"{GOLF_CART} · Notifications", GOLF_CART_STUDENT, item_list(items, "No notifications."))

    parts = req.parts
    if len(parts) == 5 and parts[2] == "trips" and parts[4] in ("cancel", "change"):
        request, trip = golf_cart_find_trip(req, parts[3])
        if not trip:
            return req.not_found(back, "trip")
        detail = f'/transport/{request["reference"]}'
        detail_link = (escape(detail), "Back to request")
        refused = req.post_only(detail_link)
        if refused:
            return refused
        try:
            if parts[4] == "cancel":
                done = golf_cart.cancel_transport_trip(req.store, trip["trip_id"], student_id=req.user_id,
                                                       cancelled_at=campus_now())
            else:
                done = golf_cart.change_transport_trip(
                    req.store, trip["trip_id"], student_id=req.user_id, changed_at=campus_now(),
                    pickup=req.value("pickup"), destination=req.value("destination"),
                    pickup_time=req.value("pickup_time"))
        except ValueError as error:
            return req.message("400 Bad Request", f"{GOLF_CART} · Trip not changed", error_text(error), detail_link)
        if not done:
            return req.conflict(f"{GOLF_CART} · Trip not changed", "This trip can no longer be changed.", detail_link)
        return req.redirect(detail)

    if len(parts) in (3, 4) and parts[2] and (len(parts) == 3 or parts[3] == "cancel"):
        request = golf_cart.get_student_transport_request(req.store, parts[2], student_id=req.user_id)
        if not request:
            return req.not_found(back, "request")
        if len(parts) == 3:
            return golf_cart_detail(req, request)
        detail = f"/transport/{parts[2]}"
        refused = req.post_only((escape(detail), "Back to request"))
        if refused:
            return refused
        if not golf_cart.cancel_transport_request(req.store, parts[2], student_id=req.user_id, cancelled_at=campus_now()):
            return req.conflict(f"{GOLF_CART} · Request not changed", "No upcoming trips can be cancelled.",
                                (escape(detail), "Back to request"))
        return req.redirect(detail)
    return None


def golf_cart_pending_card(request):
    ref = escape(request["reference"])
    adjust = "".join(
        f'<p>{golf_cart_trip_line(t)} <label>Adjust pickup time <input type="time" name="adjust_{t["trip_id"]}" '
        f'value=""></label></p>' for t in request["trips"] if t["status"] == golf_cart.PENDING)
    extras = "".join(f"<dt>{label}</dt><dd>{escape(request[key])}</dd>"
                     for key, label in (("lecture_schedule", "Lecture schedule"), ("notes", "Notes")) if request[key])
    return (f'<details><summary>Request {ref} · {escape(request["request_type"])} · '
            f'{len(request["trips"])} trip(s) · student {escape(request["student_id"])}</summary>'
            f'<dl><dt>Reason</dt><dd>{escape(request["reason"])}</dd>{extras}</dl>'
            + button_form(f"/facilities/transport/{ref}/approve", "Approve and schedule", adjust)
            + button_form(f"/facilities/transport/{ref}/decline", "Decline",
                          input_field("reason", "Reason (optional, staff only)", required=False))
            + "</details>")


def golf_cart_staff(req):
    if not (req.path == "/facilities/transport" or req.path.startswith("/facilities/transport/")):
        return None
    back = ("/facilities/transport", "Back to requests")
    if req.path == "/facilities/transport":
        queue = golf_cart.list_transport_queue(req.store, actor_role=req.role)
        changed = [
            f'Request {escape(t["reference"])} · student {escape(t["student_id"])} · {golf_cart_trip_line(t)}'
            + button_form(f'/facilities/transport/trips/{t["trip_id"]}/confirm', "Confirm change",
                          input_field("confirmed_time", "Adjusted time (optional)", "time", required=False))
            for t in queue["changed_trips"]]
        scheduled = [
            f'Request {escape(t["reference"])} · student {escape(t["student_id"])} · {golf_cart_trip_line(t)}'
            + button_form(f'/facilities/transport/trips/{t["trip_id"]}/outcome', "Record outcome",
                          select("outcome", "Outcome", [(o, o) for o in golf_cart.OUTCOMES]),
                          input_field("reason", "Reason (if not fulfilled)", required=False))
            for t in golf_cart.list_scheduled_trips(req.store, actor_role=req.role)]
        alerts = [f'{stamp(n["created_at"])} · {escape(n["message"])} · Request {escape(n["reference"])}'
                  for n in reversed(golf_cart.list_facilities_transport_notifications(req.store, actor_role=req.role))]
        return req.page(
            f"{GOLF_CART} · Requests", GOLF_CART_STAFF, "<h2>Alerts</h2>", item_list(alerts[:10], "No alerts."),
            "<h2>Pending requests</h2>", "".join(golf_cart_pending_card(r) for r in queue["requests"]) or
            "<p>No pending requests.</p>", "<h2>Changed trips awaiting confirmation</h2>",
            item_list(changed, "No changed trips."), "<h2>Scheduled trips</h2>",
            "<p>Record outcomes by hand after the pickup time.</p>", item_list(scheduled, "No scheduled trips."))

    parts = req.parts
    actor = {"actor_role": req.role, "actor_id": req.user_id}
    if len(parts) == 5 and parts[4] in ("approve", "decline"):
        action = None
    elif len(parts) == 6 and parts[3] == "trips" and parts[5] in ("confirm", "outcome") and parts[4].isdigit():
        action = parts[5]
    else:
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    try:
        if action is None and parts[4] == "approve":
            adjusted = {int(key[7:]): value for key, values in req.post().items()
                        if key.startswith("adjust_") and key[7:].isdigit() for value in values[:1] if value}
            done = golf_cart.approve_transport_request(req.store, parts[3], decided_at=campus_now(),
                                                       adjusted_times=adjusted, **actor)
        elif action is None:
            done = golf_cart.decline_transport_request(req.store, parts[3], decided_at=campus_now(),
                                                       reason=req.value("reason"), **actor)
        elif action == "confirm":
            done = golf_cart.confirm_trip_change(req.store, int(parts[4]), decided_at=campus_now(),
                                                 confirmed_time=req.value("confirmed_time") or None, **actor)
        else:
            done = golf_cart.record_trip_outcome(req.store, int(parts[4]), outcome=req.value("outcome"),
                                                 recorded_at=campus_now(), reason=req.value("reason"), **actor)
    except ValueError as error:
        message = ("The pickup time has not passed yet." if str(error) == "recorded_at" else error_text(error))
        return req.message("400 Bad Request", f"{GOLF_CART} · Not saved", message, back)
    if not done:
        return req.conflict(f"{GOLF_CART} · Not saved", "This request or trip is no longer in that state.", back)
    return req.redirect("/facilities/transport")


# ---------------------------------------------------------------------------
# Locker Rental pages (LK-BROWSER)
# ---------------------------------------------------------------------------

LOCKERS = "Locker Rental"
LOCKERS_STUDENT = (("/lockers", "Lockers"), ("/lockers/notifications", "Notifications"))
LOCKERS_STAFF = (("/facilities/lockers", "Lockers"),)
LOCKERS_FINANCE = (("/finance/lockers", "Payment verification"),)


def lockers_where(locker):
    return (f'{escape(locker["building"])} · floor {escape(locker["floor"])} · '
            f'locker {escape(locker["locker_number"])} ({escape(locker["locker_id"])})')


def lockers_reservation_line(r):
    line = (f'<a href="/lockers/reservations/{escape(r["reference"])}">Reservation {escape(r["reference"])}</a> · '
            f'{lockers_where(r)} · Reservation status: {escape(r["status"])}')
    if r["status"] == lockers.ACTIVE:
        line += f' · pay before {stamp(r["expires_at"])}'
    return line


def lockers_student(req):
    if not (req.path == "/lockers" or req.path.startswith("/lockers/")):
        return None
    back = ("/lockers", "Lockers")
    now = campus_now()
    if req.path == "/lockers":
        rows = []
        for locker in lockers.list_lockers(req.store, now=now):
            line = f'{lockers_where(locker)} · {escape(locker["availability_status"])}'
            if locker["availability_status"] == lockers.AVAILABLE:
                line += button_form(f'/lockers/{escape(locker["locker_id"])}/reserve', "Reserve for 24 hours")
            rows.append(line)
        mine = [lockers_reservation_line(r)
                for r in lockers.list_student_locker_reservations(req.store, student_id=req.user_id, now=now)]
        return req.page(f"{LOCKERS} · Lockers", LOCKERS_STUDENT,
                        "<p>A reservation holds the locker for 24 hours. Pay through the university payment "
                        "process; the locker is yours once Finance verifies the payment.</p>",
                        "<h2>Lockers</h2>", item_list(rows, "No lockers are listed yet."),
                        "<h2>My reservations</h2>", item_list(mine, "No reservations."))

    if req.path == "/lockers/notifications":
        items = [f'{stamp(n["created_at"])} · {escape(n["message"])} · '
                 f'<a href="/lockers/reservations/{escape(n["reference"])}">View reservation</a>'
                 for n in reversed(lockers.list_student_locker_notifications(req.store, student_id=req.user_id))]
        return req.page(f"{LOCKERS} · Notifications", LOCKERS_STUDENT, item_list(items, "No notifications."))

    parts = req.parts
    if len(parts) == 4 and parts[3] == "reserve":
        refused = req.post_only(back)
        if refused:
            return refused
        receipt = lockers.reserve_locker(req.store, parts[2], student_id=req.user_id, reserved_at=now)
        if not receipt:
            return req.conflict(f"{LOCKERS} · Not reserved", "This locker is no longer available.", back)
        return req.redirect(f"/lockers/reservations/{receipt['reference']}")

    if len(parts) == 4 and parts[2] == "reservations":
        r = lockers.get_student_locker_reservation(req.store, parts[3], student_id=req.user_id, now=now)
        if not r:
            return req.not_found(back, "reservation")
        guidance = ""
        if r["status"] == lockers.ACTIVE:
            guidance = f"<p>Pay before {stamp(r['expires_at'])}. After that the locker is released.</p>"
        elif r["key_status"] == lockers.NOT_COLLECTED:
            guidance = "<p>Payment verified. Collect your key from the Facilities office.</p>"
        info = (f'<p>Reservation status: {escape(r["status"])}</p><dl><dt>Locker</dt><dd>{lockers_where(r)}</dd>'
                f'<dt>Reserved</dt><dd>{stamp(r["created_at"])}</dd><dt>Deadline</dt><dd>{stamp(r["expires_at"])}</dd>'
                f'<dt>Payment</dt><dd>{escape(r["payment_status"] or "Not yet confirmed by Finance")}</dd>'
                f'<dt>Key</dt><dd>{escape(r["key_status"] or "—")}</dd></dl>')
        return req.page(f"{LOCKERS} · Reservation {escape(r['reference'])}", LOCKERS_STUDENT, info, guidance)
    return None


def lockers_finance(req):
    if not (req.path == "/finance/lockers" or req.path.startswith("/finance/lockers/")):
        return None
    back = ("/finance/lockers", "Back to payment verification")
    if req.path == "/finance/lockers":
        cards = []
        for r in lockers.list_finance_reservations(req.store, actor_role=req.role, now=campus_now()):
            ref = escape(r["reference"])
            cards.append(
                f'Reservation {ref} · student {escape(r["student_id"])} · {lockers_where(r)} · deadline '
                f'{stamp(r["expires_at"])} · latest payment: {escape(r["payment_status"] or "none")}'
                + button_form(f"/finance/lockers/{ref}/verify", "Verify payment",
                              input_field("payment_reference", "Payment reference"))
                + button_form(f"/finance/lockers/{ref}/reject", "Reject / not matched",
                              input_field("payment_reference", "Payment reference"), input_field("note", "Reason")))
        return req.page(f"{LOCKERS} · Payment verification", LOCKERS_FINANCE,
                        "<p>Only a verified payment allocates the locker. Facilities reviews duplicate, late "
                        "and rejected payments.</p>",
                        item_list(cards, "No reservations are waiting for payment."))

    parts = req.parts
    if len(parts) != 5 or parts[4] not in ("verify", "reject"):
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    actor = {"actor_role": req.role, "actor_id": req.user_id}
    try:
        if parts[4] == "verify":
            done = lockers.verify_payment(req.store, parts[3], payment_reference=req.value("payment_reference"),
                                          verified_at=campus_now(), **actor)
        else:
            done = lockers.reject_payment(req.store, parts[3], payment_reference=req.value("payment_reference"),
                                          note=req.value("note"), at=campus_now(), **actor)
    except ValueError as error:
        return req.message("400 Bad Request", f"{LOCKERS} · Not saved", error_text(error), back)
    if not done:
        return req.conflict(f"{LOCKERS} · Not saved", "This reservation does not exist.", back)
    return req.redirect("/finance/lockers")


LOCKERS_ADD_FIELDS = ("building", "floor", "locker_number")


def lockers_admin_line(locker):
    line = f'{lockers_where(locker)} · {escape(locker["availability_status"])}'
    status = locker["availability_status"]
    if locker["reference"]:
        line += f' · reserved by {escape(locker["reserved_by"])}'
        line += f' until {stamp(locker["expires_at"])} ({escape(locker["reference"])})'
    if locker["rental_id"]:
        rental = f'/facilities/lockers/rentals/{locker["rental_id"]}'
        line += f' · rented by {escape(locker["student_id"])} · key {escape(locker["key_status"])}'
        if locker["key_status"] == lockers.NOT_COLLECTED:
            line += button_form(f"{rental}/collect", "Record key handover")
        if locker["key_status"] in (lockers.COLLECTED, lockers.LOST):
            line += button_form(f"{rental}/return", "Record key return",
                                '<p><label><input type="checkbox" name="damaged" value="yes"> Locker damaged'
                                "</label></p>")
        if locker["key_status"] == lockers.COLLECTED:
            line += button_form(f"{rental}/lost", "Record key lost")
    base = f'/facilities/lockers/{escape(locker["locker_id"])}'
    if status == lockers.AVAILABLE:
        line += button_form(f"{base}/maintenance", "Mark Under Maintenance")
    if status == lockers.MAINTENANCE:
        line += button_form(f"{base}/service", "Return to service (after repair is verified)")
    if status in (lockers.AVAILABLE, lockers.MAINTENANCE):
        line += button_form(f"{base}/update", "Save location", *(
            input_field(name, label, value=locker[name]) for name, label in LOCKERS_LOCATION_LABELS))
        line += button_form(f"{base}/deactivate", "Deactivate locker")
    return line


LOCKERS_LOCATION_LABELS = (("building", "Building"), ("floor", "Floor"), ("locker_number", "Locker number"))


def lockers_staff(req):
    if not (req.path == "/facilities/lockers" or req.path.startswith("/facilities/lockers/")):
        return None
    back = ("/facilities/lockers", "Back to lockers")

    def admin_page(error=None, values=None, status="200 OK"):
        values = values or {}
        data = lockers.list_locker_admin(req.store, actor_role=req.role, now=campus_now())
        flagged = [f'Reservation {escape(p["reference"])} · student {escape(p["student_id"])} · payment '
                   f'{escape(p["payment_reference"])} · {escape(p["finance_status"])} · {stamp(p["recorded_at"])} · {escape(p["note"] or "")}'
                   for p in data["flagged_payments"]]
        add = button_form("/facilities/lockers/new", "Add locker", *(
            input_field(name, label, value=values.get(name, "")) for name, label in LOCKERS_LOCATION_LABELS))
        deactivated = [f'{lockers_where(l)} · {escape(l["availability_status"])}' for l in data["deactivated"]]
        return req.page(f"{LOCKERS} · Lockers", LOCKERS_STAFF, "<h2>Add a locker</h2>", alert(error), add,
                        "<h2>Lockers</h2>", item_list([lockers_admin_line(l) for l in data["lockers"]], "No lockers yet."),
                        "<h2>Payments flagged for review</h2>", item_list(flagged, "No flagged payments."),
                        "<h2>Deactivated lockers</h2>", item_list(deactivated, "No deactivated lockers."),
                        status=status)

    if req.path == "/facilities/lockers":
        return admin_page()
    if req.path == "/facilities/lockers/new":
        refused = req.post_only(back)
        if refused:
            return refused
        values = req.values(LOCKERS_ADD_FIELDS)
        try:
            lockers.add_locker(req.store, actor_role=req.role, actor_id=req.user_id, at=campus_now(), **values)
        except ValueError as error:
            message = ("A locker with this building, floor, and number already exists."
                       if str(error) == "locker_number" else error_text(error))
            return admin_page(message, values, "400 Bad Request")
        return req.redirect("/facilities/lockers")

    parts = req.parts
    actor = {"actor_role": req.role, "actor_id": req.user_id, "at": campus_now()}
    if len(parts) == 5 and parts[4] == "update":
        refused = req.post_only(back)
        if refused:
            return refused
        values = req.values(LOCKERS_ADD_FIELDS)
        try:
            changed = lockers.update_locker(req.store, parts[3], **values, **actor)
        except ValueError as error:
            message = ("A locker with this building, floor, and number already exists."
                       if str(error) == "locker_number" else error_text(error))
            return admin_page(message, status="400 Bad Request")
        if not changed:
            return req.conflict(f"{LOCKERS} · Not saved", "Only unrented lockers can be changed.", back)
        return req.redirect("/facilities/lockers")
    inventory = {"maintenance": lockers.set_locker_under_maintenance, "service": lockers.return_locker_to_service,
                 "deactivate": lockers.deactivate_locker}
    if len(parts) == 5 and parts[4] in inventory:
        action = inventory[parts[4]]
        target = parts[3]
    elif len(parts) == 6 and parts[3] == "rentals" and parts[5] in ("collect", "return", "lost") \
            and parts[4].isdigit():
        target = int(parts[4])
        if parts[5] == "return":
            def action(store, rental, **kwargs):
                return lockers.record_key_return(store, rental, damaged=req.value("damaged") == "yes", **kwargs)
        else:
            action = lockers.record_key_handover if parts[5] == "collect" else lockers.record_key_lost
    else:
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    if not action(req.store, target, **actor):
        return req.conflict(f"{LOCKERS} · Not saved", "This locker or key is not in a state that allows that action.",
                            back)
    return req.redirect("/facilities/lockers")


# ---------------------------------------------------------------------------
# Lost and Found pages (LF-BROWSER)
# ---------------------------------------------------------------------------

LOST_FOUND = "Lost and Found"
LOST_FOUND_STUDENT = (("/lost-found", "My reports"), ("/lost-found/lost/new", "Report a lost item"),
                 ("/lost-found/found/new", "Report a found item"), ("/lost-found/notifications", "Notifications"))
LOST_FOUND_STAFF = (("/facilities/lost-found", "Reports"),)

LOST_FOUND_CATEGORY_OPTIONS = [("", "Choose a category")] + [(c, c) for c in lost_found.CATEGORIES]
LOST_FOUND_DISPOSITION_OPTIONS = [("", "Choose what happened to the item")] + list(lost_found.DISPOSITION_LABELS.items())
LOST_FOUND_FORMS = {
    "lost": ("Report a lost item", "date_lost", "Approximate date lost",
             f"Location last seen (or {lost_found.UNKNOWN_LOCATION})"),
    "found": ("Report a found item", "date_found", "Date found", "Where you found it (be precise)"),
}


def lost_found_summary(report):
    return f'{escape(report["kind"])} · {escape(report["category"])} · {escape(report["item_name"])}'


def lost_found_form_page(req, kind, error=None, values=None):
    values = values or {}
    title, date_field, date_label, location_label = LOST_FOUND_FORMS[kind]
    controls = [
        select("category", "Category", LOST_FOUND_CATEGORY_OPTIONS, values.get("category", "")),
        input_field("item_name", "Item name", value=values.get("item_name", "")),
        input_field("description", "Description (distinguishing details)", value=values.get("description", "")),
        input_field(date_field, date_label, "date", values.get(date_field, "")),
        input_field("location", location_label, value=values.get("location", "")),
    ]
    if kind == "found":
        controls.append(select("disposition", "What happened to the item", LOST_FOUND_DISPOSITION_OPTIONS,
                               values.get("disposition", "")))
    note = ("<p>Reports are private. Facilities checks items in person; there is no public list of items.</p>")
    return req.page(f"{LOST_FOUND} · {title}", LOST_FOUND_STUDENT, note, alert(error), post_form("Submit", *controls),
                    status="400 Bad Request" if error else "200 OK")


def lost_found_student(req):
    if not (req.path == "/lost-found" or req.path.startswith("/lost-found/")):
        return None
    back = ("/lost-found", "My reports")
    parts = req.parts
    if len(parts) == 4 and parts[2] in LOST_FOUND_FORMS and parts[3] == "new":
        kind = parts[2]
        if req.method == "GET":
            return lost_found_form_page(req, kind)
        date_field = LOST_FOUND_FORMS[kind][1]
        names = ("category", "item_name", "description", date_field, "location") + (
            ("disposition",) if kind == "found" else ())
        values = req.values(names)
        submit = lost_found.submit_lost_report if kind == "lost" else lost_found.submit_found_report
        try:
            receipt = submit(req.store, student_id=req.user_id, submitted_at=campus_now(), **values)
        except ValueError as error:
            return lost_found_form_page(req, kind, error_text(error), values)
        return req.redirect(f"/lost-found/{receipt['reference']}")

    if req.path == "/lost-found":
        items = [f'<a href="/lost-found/{escape(r["reference"])}">Report {escape(r["reference"])}</a> · '
                 f'{lost_found_summary(r)} · Status: {escape(r["status"])}'
                 for r in lost_found.list_student_reports(req.store, student_id=req.user_id)]
        return req.page(f"{LOST_FOUND} · My reports", LOST_FOUND_STUDENT, item_list(items, "No reports."))

    if req.path == "/lost-found/notifications":
        items = [f'{stamp(n["created_at"])} · Status: {escape(n["status"])} · {escape(n["message"])} · '
                 f'<a href="/lost-found/{escape(n["reference"])}">View report</a>'
                 for n in reversed(lost_found.list_student_lf_notifications(req.store, student_id=req.user_id))]
        return req.page(f"{LOST_FOUND} · Notifications", LOST_FOUND_STUDENT, item_list(items, "No notifications."))

    if len(parts) == 3 and parts[2]:
        report = lost_found.get_student_report(req.store, parts[2], student_id=req.user_id)
        if not report:
            return req.not_found(back, "report")
        day_key = "date_lost" if report["kind"] == "Lost" else "date_found"
        info = (f'<p>Status: {escape(report["status"])}</p><dl><dt>Report</dt><dd>{lost_found_summary(report)}</dd>'
                f'<dt>Description</dt><dd>{escape(report["description"])}</dd>'
                f'<dt>Date</dt><dd>{report[day_key]}</dd><dt>Location</dt><dd>{escape(report["location"])}</dd>'
                f'<dt>Submitted</dt><dd>{stamp(report["submitted_at"])}</dd></dl>')
        extra = ""
        if report["status"] == lost_found.READY:
            extra = f"<p>{escape(lost_found.PICKUP_GUIDANCE.format(reference=report['reference']))}</p>"
        elif report["status"] == lost_found.COLLECTED:
            extra = f"<p>Collected {stamp(report['collected_at'])}.</p>"
        return req.page(f"{LOST_FOUND} · Report {escape(report['reference'])}", LOST_FOUND_STUDENT, info, extra)
    return None


def lost_found_lost_line(report):
    ref = escape(report["reference"])
    line = (f'Lost report {ref} · {lost_found_summary(report)} · owner {escape(report["owner_id"])} · lost '
            f'{report["date_lost"]} at {escape(report["location"])} · {escape(report["description"])} · '
            f'Status: {escape(report["status"])}')
    if report["status"] == lost_found.PENDING:
        line += button_form(f"/facilities/lost-found/{ref}/not-found", "Mark Not Yet Found",
                            input_field("note", "Note (optional)", required=False))
    if report["status"] == lost_found.READY:
        line += button_form(f"/facilities/lost-found/{ref}/collect", "Record collection",
                            input_field("note", "Collection note (identity checked in person)", required=False))
    return line


def lost_found_found_line(report):
    ref = escape(report["reference"])
    line = (f'Found report {ref} · {lost_found_summary(report)} · finder {escape(report["finder_id"])} · found '
            f'{report["date_found"]} at {escape(report["location"])} · '
            f'{escape(lost_found.DISPOSITION_LABELS.get(report["disposition"], ""))} · '
            f'Status: {escape(report["status"])}')
    if report["status"] != lost_found.RECEIVED:
        line += button_form(f"/facilities/lost-found/{ref}/custody", "Confirm item is with Facilities",
                            input_field("note", "Note (optional)", required=False))
    line += button_form(f"/facilities/lost-found/{ref}/close", "Close",
                        input_field("reason", "Reason for closing"))
    return line


LOST_FOUND_ACTIONS = {
    "not-found": lambda req, ref, actor: lost_found.mark_not_yet_found(
        req.store, ref, at=campus_now(), note=req.value("note"), **actor),
    "custody": lambda req, ref, actor: lost_found.confirm_found_custody(
        req.store, ref, at=campus_now(), note=req.value("note"), **actor),
    "collect": lambda req, ref, actor: lost_found.record_collection(
        req.store, ref, collected_at=campus_now(), note=req.value("note"), **actor),
    "close": lambda req, ref, actor: lost_found.close_found_report(
        req.store, ref, at=campus_now(), reason=req.value("reason"), **actor),
}


def lost_found_staff(req):
    if not (req.path == "/facilities/lost-found" or req.path.startswith("/facilities/lost-found/")):
        return None
    back = ("/facilities/lost-found", "Back to reports")
    if req.path == "/facilities/lost-found":
        lost = lost_found.list_lost_queue(req.store, actor_role=req.role)
        found = lost_found.list_found_queue(req.store, actor_role=req.role)
        alerts = [f'{escape(n["message"])} · {escape(n["kind"])} report {escape(n["reference"])} · '
                  f'{escape(n["location"])} · {stamp(n["created_at"])}'
                  for n in lost_found.list_staff_lf_notifications(req.store, actor_role=req.role)]
        lost_options = [("", "Choose a lost report")] + [
            (r["reference"], f'{r["reference"]} · {r["item_name"]}') for r in lost if r["status"] != lost_found.READY]
        found_options = [("", "Choose a found item in custody")] + [
            (r["reference"], f'{r["reference"]} · {r["item_name"]}') for r in found
            if r["status"] == lost_found.RECEIVED]
        match = button_form("/facilities/lost-found/match", "Link and notify owner",
                            select("lost_reference", "Lost report", lost_options),
                            select("found_reference", "Found item", found_options),
                            input_field("note", "Match notes (optional)", required=False))
        return req.page(f"{LOST_FOUND} · Reports", LOST_FOUND_STAFF, "<h2>Alerts</h2>", item_list(alerts[:15], "No alerts."),
                        "<h2>Lost reports</h2>", item_list([lost_found_lost_line(r) for r in lost], "No open lost reports."),
                        "<h2>Found reports</h2>", item_list([lost_found_found_line(r) for r in found], "No open found reports."),
                        "<h2>Link a match</h2><p>Only items Facilities physically holds can be matched. A match is not "
                        "proof of ownership: check identity at collection.</p>", match)

    parts = req.parts
    if req.path == "/facilities/lost-found/match":
        action = None
    elif len(parts) == 5 and parts[4] in LOST_FOUND_ACTIONS:
        action = LOST_FOUND_ACTIONS[parts[4]]
    else:
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    actor = {"actor_role": req.role, "actor_id": req.user_id}
    try:
        if action is None:
            done = lost_found.match_reports(req.store, req.value("lost_reference"), req.value("found_reference"),
                                            at=campus_now(), note=req.value("note"), **actor)
        else:
            done = action(req, parts[3], actor)
    except ValueError as error:
        return req.message("400 Bad Request", f"{LOST_FOUND} · Not saved", error_text(error), back)
    if not done:
        return req.conflict(f"{LOST_FOUND} · Not saved", "These reports are not in a state that allows that action.",
                            back)
    return req.redirect("/facilities/lost-found")


# ---------------------------------------------------------------------------
# Maintenance pages (MT-BROWSER)
# ---------------------------------------------------------------------------

MAINTENANCE = "Maintenance"
MAINTENANCE_STUDENT = (("/maintenance", "My reports"), ("/maintenance/new", "Report a problem"),
                       ("/maintenance/notifications", "Notifications"))
# Staff report problems too (CR-42): their links add the reporter pages after their own first link.
MAINTENANCE_REPORTING = (("/maintenance/new", "Report a problem"), ("/maintenance", "My reports"))
MAINTENANCE_STAFF = (("/facilities/maintenance", "Reports and issues"),) + MAINTENANCE_REPORTING
MAINTENANCE_TECHNICIAN = (("/technician/tasks", "My tasks"),) + MAINTENANCE_REPORTING

MAINTENANCE_CATEGORY_OPTIONS = [("", "Choose a category")] + [(c, c) for c in maintenance.CATEGORIES]
MAINTENANCE_PRIORITY_OPTIONS = [("", "Choose a priority")] + [(p, p) for p in maintenance.PRIORITIES]
MAINTENANCE_TECHNICIAN_OPTIONS = [("", "No technician (use a contractor)")] + [(t, t) for t in maintenance.TECHNICIANS]
MAINTENANCE_EMERGENCY_NOTICE = ("<p><strong>Emergency?</strong> For fire, flooding, gas smells, or anything dangerous, call "
                    "campus security first. This form is for problems that can wait for review.</p>")


def maintenance_place(record):
    return " / ".join(escape(record[part]) for part in ("building", "floor", "room") if record[part])


def maintenance_whole_number(value):
    return int(value) if str(value).isdigit() else None


def maintenance_form_page(req, error=None, values=None):
    values = values or {}
    controls = (
        # The location is typed because the campus locations are not known yet (CR-51).
        input_field("building", "Location", value=values.get("building", "")),
        input_field("floor", "Floor (leave blank if none)", value=values.get("floor", ""), required=False),
        input_field("room", "Room or area", value=values.get("room", "")),
        select("category", "Category", MAINTENANCE_CATEGORY_OPTIONS, values.get("category", "")),
        input_field("description", "What is wrong?", value=values.get("description", "")),
        input_field("asset_id", "Locker ID (only for Lockers, for example LK-0001)", value=values.get("asset_id", ""),
              required=False),
    )
    return req.page(f"{MAINTENANCE} · Report a problem", MAINTENANCE_STUDENT, MAINTENANCE_EMERGENCY_NOTICE, alert(error),
                    post_form("Submit report", *controls), status="400 Bad Request" if error else "200 OK")


def maintenance_reporter(req):
    """Report pages for every signed-in account: students and university staff (CR-42)."""
    if not (req.path == "/maintenance" or req.path.startswith("/maintenance/")):
        return None
    if req.path == "/maintenance/new":
        if req.method == "GET":
            return maintenance_form_page(req)
        values = req.values(("building", "floor", "room", "category", "description", "asset_id"))
        try:
            receipt = maintenance.submit_maintenance_report(
                req.store, reporter_id=req.user_id, submitted_at=campus_now(), **values)
        except ValueError as error:
            message = "Check location and try again." if str(error) == "building" else error_text(error)
            return maintenance_form_page(req, message, values)
        return req.redirect(f"/maintenance/{receipt['reference']}")

    if req.path == "/maintenance":
        items = [f'<a href="/maintenance/{escape(r["reference"])}">Report {escape(r["reference"])}</a> · '
                 f'{maintenance_place(r)} · {escape(r["category"])} · Status: {escape(r["status"])}'
                 for r in maintenance.list_student_maintenance_reports(req.store, reporter_id=req.user_id)]
        return req.page(f"{MAINTENANCE} · My reports", MAINTENANCE_STUDENT, item_list(items, "No reports."))

    if req.path == "/maintenance/notifications":
        items = [f'{stamp(n["created_at"])} · Status: {escape(n["status"])} · {escape(n["message"])} · '
                 f'<a href="/maintenance/{escape(n["reference"])}">View report</a>'
                 for n in reversed(maintenance.list_student_maintenance_notifications(
                     req.store, reporter_id=req.user_id))]
        return req.page(f"{MAINTENANCE} · Notifications", MAINTENANCE_STUDENT, item_list(items, "No notifications."))

    parts = req.parts
    if len(parts) == 3 and parts[2]:
        report = maintenance.get_student_maintenance_report(req.store, parts[2], reporter_id=req.user_id)
        if not report:
            return req.not_found(("/maintenance", "My reports"), "report")
        asset = f'<dt>Locker</dt><dd>{escape(report["asset_id"])}</dd>' if report["asset_id"] else ""
        info = (f'<p>Status: {escape(report["status"])}</p><dl><dt>Location</dt><dd>{maintenance_place(report)}</dd>'
                f'<dt>Category</dt><dd>{escape(report["category"])}</dd>{asset}'
                f'<dt>Description</dt><dd>{escape(report["description"])}</dd>'
                f'<dt>Submitted</dt><dd>{stamp(report["submitted_at"])}</dd></dl>')
        return req.page(f"{MAINTENANCE} · Report {escape(report['reference'])}", MAINTENANCE_STUDENT, info)
    return None


def maintenance_report_line(report, issues):
    ref = escape(report["reference"])
    asset = f' · locker {escape(report["asset_id"])}' if report["asset_id"] else ""
    line = (f'Report {ref} · {maintenance_place(report)} · {escape(report["category"])}{asset} · '
            f'{escape(report["description"])} · {stamp(report["submitted_at"])}')
    line += button_form(f"/facilities/maintenance/reports/{ref}/create-issue", "Create issue",
                        select("priority", "Priority", MAINTENANCE_PRIORITY_OPTIONS))
    if issues:
        options = [("", "Choose an open issue")] + [
            (i["issue_id"], f'Issue {i["issue_id"]} · '
                            f'{" / ".join(i[p] for p in ("building", "floor", "room") if i[p])} · {i["category"]}')
            for i in issues]
        line += button_form(f"/facilities/maintenance/reports/{ref}/link", "Link as duplicate",
                            select("issue_id", "Issue", options))
    line += button_form(f"/facilities/maintenance/reports/{ref}/reject", "Reject",
                        input_field("reason", "Reason (staff only)"))
    return line


def maintenance_issue_line(issue):
    base = f'/facilities/maintenance/issues/{issue["issue_id"]}'
    assignee = (f' · {escape(issue["assignee_type"])}: {escape(issue["assignee"])}' if issue["assignee"]
                else " · Unassigned")
    line = (f'Issue {issue["issue_id"]} · {maintenance_place(issue)} · {escape(issue["category"])} · '
            f'Priority: {escape(issue["priority"])} · Status: {escape(issue["status"])}{assignee} · '
            f'{issue["report_count"]} report(s): {escape("; ".join(issue["descriptions"]))}')
    if issue["status"] != maintenance.AWAITING:
        line += button_form(f"{base}/assign", "Assign",
                            select("technician_id", "Technician", MAINTENANCE_TECHNICIAN_OPTIONS, required=False),
                            input_field("contractor_name", "or contractor name", required=False))
    if issue["assignee_type"] == "contractor" and issue["status"] in (maintenance.ASSIGNED, maintenance.IN_PROGRESS):
        line += button_form(f"{base}/update", "Add contractor update", input_field("note", "Update"))
        line += button_form(f"{base}/complete", "Contractor finished", input_field("note", "Completion note"))
    if issue["status"] == maintenance.AWAITING:
        line += button_form(f"{base}/verify", "Record verification",
                            select("decision", "Decision", [("approve", "Repair verified: resolve"),
                                                            ("rework", "Needs rework")]),
                            input_field("reason", "Reason (required for rework)", required=False))
    return line


def maintenance_issue_action(req, issue_id, action, actor):
    if action == "assign":
        return maintenance.assign_issue(req.store, issue_id, at=campus_now(), technician_id=req.value("technician_id"),
                                        contractor_name=req.value("contractor_name"), **actor)
    if action == "verify":
        decision = req.value("decision")
        if decision not in ("approve", "rework"):
            raise ValueError("decision")
        return maintenance.verify_issue(req.store, issue_id, at=campus_now(), approved=decision == "approve",
                                        reason=req.value("reason"), **actor)
    issue = next((i for i in maintenance.list_open_issues(req.store, actor_role=req.role)
                  if i["issue_id"] == issue_id), None)
    if not issue or not issue["task_id"]:
        return False
    record = maintenance.add_task_update if action == "update" else maintenance.complete_task
    return record(req.store, issue["task_id"], at=campus_now(), note=req.value("note"), **actor)


def maintenance_staff(req):
    if not (req.path == "/facilities/maintenance" or req.path.startswith("/facilities/maintenance/")):
        return None
    back = ("/facilities/maintenance", "Back to reports and issues")
    if req.path == "/facilities/maintenance":
        issues = maintenance.list_open_issues(req.store, actor_role=req.role)
        reports = maintenance.list_maintenance_queue(req.store, actor_role=req.role)
        return req.page(f"{MAINTENANCE} · Reports and issues", MAINTENANCE_STAFF,
                        "<h2>New reports</h2>", item_list([maintenance_report_line(r, issues) for r in reports],
                                                          "No reports need review."),
                        "<h2>Open issues</h2>", item_list([maintenance_issue_line(i) for i in issues], "No open issues."))

    parts = req.parts
    report_action = len(parts) == 6 and parts[3] == "reports" and parts[5] in ("reject", "create-issue", "link")
    issue_action = (len(parts) == 6 and parts[3] == "issues"
                    and parts[5] in ("assign", "update", "complete", "verify"))
    if not (report_action or issue_action):
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    actor = {"actor_role": req.role, "actor_id": req.user_id}
    try:
        if report_action:
            reference, action = parts[4], parts[5]
            if action == "reject":
                done = maintenance.reject_maintenance_report(req.store, reference, at=campus_now(),
                                                             reason=req.value("reason"), **actor)
            elif action == "create-issue":
                done = maintenance.create_issue(req.store, reference, at=campus_now(), priority=req.value("priority"),
                                                **actor) is not None
            else:
                issue_id = maintenance_whole_number(req.value("issue_id"))
                if issue_id is None:
                    raise ValueError("issue_id")
                done = maintenance.link_report_to_issue(req.store, reference, issue_id, at=campus_now(), **actor)
        else:
            issue_id = maintenance_whole_number(parts[4])
            if issue_id is None:
                return req.not_found(back, "issue")
            done = maintenance_issue_action(req, issue_id, parts[5], actor)
    except ValueError as error:
        return req.message("400 Bad Request", f"{MAINTENANCE} · Not saved", error_text(error), back)
    if not done:
        return req.conflict(f"{MAINTENANCE} · Not saved", "This report or issue is not in a state that allows that action.",
                            back)
    return req.redirect("/facilities/maintenance")


def maintenance_task_line(task):
    base = f'/technician/tasks/{task["task_id"]}'
    asset = f' · locker {escape(task["asset_id"])}' if task["asset_id"] else ""
    updates = "".join(f'<br>{stamp(u["at"])} · {escape(u["note"])}' for u in task["updates"])
    line = (f'Task {task["task_id"]} · {maintenance_place(task)} · {escape(task["category"])}{asset} · '
            f'Priority: {escape(task["priority"])} · Status: {escape(task["status"])} · '
            f'{escape("; ".join(task["descriptions"]))}{updates}')
    if task["status"] in (maintenance.ASSIGNED, maintenance.IN_PROGRESS):
        line += button_form(f"{base}/update", "Add update", input_field("note", "Update"))
        line += button_form(f"{base}/complete", "Work finished", input_field("note", "Completion note"))
    return line


def maintenance_technician(req):
    if not (req.path == "/technician/tasks" or req.path.startswith("/technician/tasks/")):
        return None
    back = ("/technician/tasks", "Back to my tasks")
    if req.path == "/technician/tasks":
        tasks = maintenance.list_technician_tasks(req.store, actor_role=req.role, technician_id=req.user_id)
        notes = [f'{stamp(n["created_at"])} · {escape(n["message"])} · Task {n["task_id"]}'
                 for n in reversed(maintenance.list_technician_notifications(
                     req.store, actor_role=req.role, technician_id=req.user_id))]
        return req.page(f"{MAINTENANCE} · My tasks", MAINTENANCE_TECHNICIAN,
                        "<h2>Notifications</h2>", item_list(notes, "No notifications."),
                        "<h2>Open tasks</h2>", item_list([maintenance_task_line(t) for t in tasks], "No open tasks."))
    parts = req.parts
    if not (len(parts) == 5 and parts[4] in ("update", "complete")):
        return None
    refused = req.post_only(back)
    if refused:
        return refused
    task_id = maintenance_whole_number(parts[3])
    if task_id is None:
        return req.not_found(back, "task")
    record = maintenance.add_task_update if parts[4] == "update" else maintenance.complete_task
    try:
        done = record(req.store, task_id, actor_role=req.role, actor_id=req.user_id, at=campus_now(),
                      note=req.value("note"))
    except ValueError as error:
        return req.message("400 Bad Request", f"{MAINTENANCE} · Not saved", error_text(error), back)
    if not done:
        return req.conflict(f"{MAINTENANCE} · Not saved", "This task is not yours or is not open.", back)
    return req.redirect("/technician/tasks")


# ---------------------------------------------------------------------------
# Sign-in, routing, and the shared page frame
# ---------------------------------------------------------------------------

SIGN_IN_PAGE = ("<h1>Facilities Department</h1>"
                "<p>Modules: After-Hours Access, Visitor Requests, Complaints, Golf Cart Transport, Locker "
                "Rental, Lost and Found, and Maintenance. Synthetic accounts only.</p>"
                '<form method="post"><label>Demo account <select name="account">'
                + "".join(f'<option value="{account}">{name}</option>' for account, name in ACCOUNT_NAMES.items())
                + "</select></label><button>Sign in</button></form>")


def path_role(path):
    """The role that may open this path, or None for paths every signed-in user may try."""
    for prefix, role in PATH_ROLES:
        if path == prefix or path.startswith(prefix + "/"):
            return role
    return None


def legacy(handler, with_role):
    """Adapt an After-Hours or Visitor handler to take a Request."""
    def call(req):
        arguments = [req.store, req.path, req.method, req.environ, req.user_id]
        if with_role:
            arguments.append(req.role)
        return handler(*arguments, req.start_response)
    return call


# The modules each role sees, in menu order. Each module's first link is its home page.
MENUS = {
    "student": ((AFTER_HOURS, AFTER_HOURS_STUDENT), (VISITORS, VISITORS_STUDENT),
                (COMPLAINTS, COMPLAINTS_STUDENT), (GOLF_CART, GOLF_CART_STUDENT), (LOCKERS, LOCKERS_STUDENT),
                (LOST_FOUND, LOST_FOUND_STUDENT), (MAINTENANCE, MAINTENANCE_STUDENT)),
    "facilities": ((AFTER_HOURS, AFTER_HOURS_STAFF), (VISITORS, VISITORS_STAFF),
                   (GOLF_CART, GOLF_CART_STAFF), (LOCKERS, LOCKERS_STAFF),
                   (LOST_FOUND, LOST_FOUND_STAFF), (MAINTENANCE, MAINTENANCE_STAFF)),
    "facilities_head": ((COMPLAINTS, COMPLAINTS_HEAD), (MAINTENANCE, MAINTENANCE_STUDENT)),
    "finance": ((LOCKERS, LOCKERS_FINANCE), (MAINTENANCE, MAINTENANCE_STUDENT)),
    "technician": ((MAINTENANCE, MAINTENANCE_TECHNICIAN),),
}
HOME = {role: modules[0][1][0][0] for role, modules in MENUS.items()}
HOME_TEXT = {role: modules[0][1][0][1] for role, modules in MENUS.items()}

HANDLERS = {
    "student": (complaints_student, golf_cart_student, lockers_student,
                lost_found_student, maintenance_reporter,
                legacy(visitors_student, False), legacy(after_hours_student, False)),
    "facilities": (golf_cart_staff, lockers_staff, lost_found_staff, maintenance_staff, maintenance_reporter,
                   legacy(visitors_staff, True), legacy(after_hours_staff, True)),
    "facilities_head": (complaints_head, maintenance_reporter),
    "finance": (lockers_finance, maintenance_reporter),
    "technician": (maintenance_technician, maintenance_reporter),
}


def create_app(store_path):
    sessions = {}

    def signed_in(environ):
        session = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("session")
        user_id = sessions.get(session.value) if session else None
        return user_id, ACCOUNTS.get(user_id), session

    def route(environ, start_response):
        path = environ.get("PATH_INFO", "/")
        method = environ.get("REQUEST_METHOD", "GET")
        user_id, role, session = signed_in(environ)

        if path == "/login":
            if method == "POST":
                account = read_post(environ).get("account", [""])[0]
                if account in ACCOUNTS:
                    if session:
                        sessions.pop(session.value, None)
                    token = token_urlsafe(32)
                    sessions[token] = account
                    return respond(start_response, "303 See Other", headers=[
                        ("Set-Cookie", f"session={token}; Path=/; HttpOnly; SameSite=Lax"),
                        ("Location", HOME[ACCOUNTS[account]]),
                    ])
            return respond(start_response, "200 OK", SIGN_IN_PAGE)

        if not user_id:
            return respond(start_response, "302 Found", headers=[("Location", "/login")])

        home = (HOME[role], HOME_TEXT[role])
        allowed = path_role(path)
        if allowed is not None and allowed != role:
            return message_page(start_response, "403 Forbidden", "Access denied",
                                "This page is not available for your account.", home)

        req = Request(store_path, path, method, environ, user_id, role, start_response)
        for handler in HANDLERS[role]:
            response = handler(req)
            if response is not None:
                return response
        return message_page(start_response, "404 Not Found", "Not found", "This page does not exist.", home)

    def app(environ, start_response):
        """Add the page title, header, and module menu to every HTML page."""
        response = {"written": []}

        def capture(status, headers, exc_info=None):
            if exc_info and "status" in response:
                raise exc_info[1].with_traceback(exc_info[2])
            response.update(status=status, headers=list(headers))
            # WSGI apps may also send body data through this write() function.
            return response["written"].append

        chunks = route(environ, capture)
        body = b"".join(response["written"]) + b"".join(chunks)
        status, headers = response["status"], response["headers"]
        if not status.startswith("3"):
            text = body.decode("utf-8")
            match = re.search(r"<h1>(.*?)</h1>", text, re.S)
            heading = re.sub(r"<[^>]+>", "", match.group(1)).strip() if match else status[4:]
            if environ.get("PATH_INFO") == "/login":
                heading = "Sign in"
            user_id, role, _ = signed_in(environ)
            nav = menu(user_id, role) if user_id else ""
            body = (f'<!doctype html><html><head><meta charset="utf-8">'
                    f"<title>{heading} · Facilities Department</title><style>{STYLE}</style></head>"
                    f"<body>{HEADER}{nav}{text}</body></html>").encode("utf-8")
        start_response(status, headers)
        return [body]

    return app


if __name__ == "__main__":
    from wsgiref.simple_server import make_server
    app = create_app("demo.sqlite3")
    httpd = make_server("127.0.0.1", 8000, app)
    print("Open http://127.0.0.1:8000/login", flush=True)
    httpd.serve_forever()
