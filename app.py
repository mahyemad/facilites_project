"""Facilities Department demo: After-Hours Access and Visitor Requests.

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
import visitor_requests


# ---------------------------------------------------------------------------
# Accounts, modules, and menus
# ---------------------------------------------------------------------------

ACCOUNTS = {"student-a": "student", "student-b": "student", "reviewer-a": "facilities"}
ACCOUNT_NAMES = {"student-a": "Student A", "student-b": "Student B", "reviewer-a": "Facilities reviewer"}

AFTER_HOURS = "After-Hours Access"
VISITORS = "Visitor Requests"

# The links for each module and role, in the order they appear in the menu and on the pages.
AFTER_HOURS_STUDENT = (("/requests", "My requests"), ("/requests/new", "New request"),
                       ("/notifications", "Notifications"))
VISITORS_STUDENT = (("/visitors", "My requests"), ("/visitors/new", "New request"),
                    ("/visitors/notifications", "Notifications"))
AFTER_HOURS_STAFF = (("/facilities", "Pending requests"),)
VISITORS_STAFF = (("/facilities/visitors", "Pending requests"),)

MENUS = {
    "student": ((AFTER_HOURS, AFTER_HOURS_STUDENT), (VISITORS, VISITORS_STUDENT)),
    "facilities": ((AFTER_HOURS, AFTER_HOURS_STAFF), (VISITORS, VISITORS_STAFF)),
}
HOME = {"student": "/requests", "facilities": "/facilities"}

HEADER = "<header><strong>Facilities Department</strong></header>"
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
# Shared page layout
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


def menu(user_id, role):
    """List the two modules, each with its own pages underneath."""
    modules = "".join(
        f'<li><a href="{links[0][0]}">{module}</a><ul>'
        + "".join(f'<li><a href="{href}">{text}</a></li>' for href, text in links)
        + "</ul></li>"
        for module, links in MENUS[role]
    )
    return (f'<p>Signed in as {ACCOUNT_NAMES[user_id]} · <a href="/login">Switch account</a></p>'
            f"<nav><ul>{modules}</ul></nav><hr>")


# ---------------------------------------------------------------------------
# Form handling
# ---------------------------------------------------------------------------

def read_post(environ):
    size = int(environ.get("CONTENT_LENGTH", 0) or 0)
    return urllib.parse.parse_qs(environ["wsgi.input"].read(size).decode(), keep_blank_values=True)


def form_values(environ, fields):
    data = read_post(environ)
    return {name: data.get(name, [""])[0] for name, _, _ in fields}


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
# Sign-in, routing, and the shared page frame
# ---------------------------------------------------------------------------

SIGN_IN_PAGE = """<h1>Facilities Department</h1>
<p>Modules: After-Hours Access and Visitor Requests. Synthetic accounts only.</p>
<form method="post"><label>Demo account <select name="account">
<option value="student-a">Student A</option>
<option value="student-b">Student B</option>
<option value="reviewer-a">Facilities reviewer</option>
</select></label><button>Sign in</button></form>"""


def is_student_path(path):
    return (path in {"/requests", "/notifications", "/visitors"}
            or path.startswith(("/requests/", "/visitors/")))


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

        home = (HOME[role], "My requests" if role == "student" else "Pending requests")
        staff_path = path == "/facilities" or path.startswith("/facilities/")
        if (role == "student" and staff_path) or (role == "facilities" and is_student_path(path)):
            return message_page(start_response, "403 Forbidden", "Access denied",
                                "This page is not available for your account.", home)

        if role == "student":
            handlers = (visitors_student, after_hours_student)
            arguments = (store_path, path, method, environ, user_id, start_response)
        else:
            handlers = (visitors_staff, after_hours_staff)
            arguments = (store_path, path, method, environ, user_id, role, start_response)
        for handler in handlers:
            response = handler(*arguments)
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
                    f"<title>{heading} · Facilities Department</title></head>"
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
