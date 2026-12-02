"""Every page uses the same layout: heading, the module's own links, then the content."""

import re
from datetime import datetime, timedelta
from wsgiref.validate import validator

import pytest

import after_hours
from app import create_app
from test_after_hours_app import send, sign_in


AFTER_HOURS = '<p><a href="/requests">My requests</a> | <a href="/requests/new">New request</a> | <a href="/notifications">Notifications</a></p>'
VISITORS = '<p><a href="/visitors">My requests</a> | <a href="/visitors/new">New request</a> | <a href="/visitors/notifications">Notifications</a></p>'
AFTER_HOURS_STAFF = '<p><a href="/facilities">Pending requests</a></p>'
VISITORS_STAFF = '<p><a href="/facilities/visitors">Pending requests</a></p>'


@pytest.fixture
def demo(tmp_path):
    app = validator(create_app(tmp_path / "demo.sqlite3"))
    return app, sign_in(app, "student-a"), sign_in(app, "reviewer-a")


def content(body):
    """Return the page without the shared header and menu."""
    return body.split("</nav><hr>", 1)[1].removesuffix("</body></html>")


def future():
    return (datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)).isoformat()


def submit_stay(app, student):
    return send(app, "/requests/new", cookie=student, form={
        "stay_date": future(), "start_time": "18:00", "expected_departure_time": "20:00",
        "building": "Science", "room": "101", "reason": "Study",
    })["headers"]["Location"]


def submit_visit(app, student):
    return send(app, "/visitors/new", cookie=student, form={
        "visitor_name": "Synthetic Visitor", "visit_date": future(),
        "expected_arrival_time": "10:00", "expected_departure_time": "12:00", "reason": "Visit",
    })["headers"]["Location"]


def starts_with_heading_and_links(page, links):
    assert re.match(r"<h1>[^<]+</h1>", page), page[:120]
    assert page.split("</h1>", 1)[1].startswith(links), page[:300]


@pytest.mark.parametrize(("path", "links"), [
    ("/requests", AFTER_HOURS), ("/requests/new", AFTER_HOURS), ("/notifications", AFTER_HOURS),
    ("/visitors", VISITORS), ("/visitors/new", VISITORS), ("/visitors/notifications", VISITORS),
])
def test_student_pages_share_one_layout(demo, path, links):
    app, student, _ = demo
    starts_with_heading_and_links(content(send(app, path, cookie=student)["body"]), links)


@pytest.mark.parametrize(("path", "links"), [
    ("/facilities", AFTER_HOURS_STAFF),
    ("/facilities/visitors", VISITORS_STAFF),
])
def test_staff_pages_share_one_layout(demo, path, links):
    app, _, reviewer = demo
    starts_with_heading_and_links(content(send(app, path, cookie=reviewer)["body"]), links)


def test_request_pages_share_one_layout(demo):
    app, student, _ = demo
    stay, visit = submit_stay(app, student), submit_visit(app, student)
    for path, links in ((stay, AFTER_HOURS), (f"{stay}/edit", AFTER_HOURS), (visit, VISITORS)):
        page = content(send(app, path, cookie=student)["body"])
        starts_with_heading_and_links(page, links)
    for path in (stay, visit):
        page = content(send(app, path, cookie=student)["body"])
        assert re.search(r"</p><p>Status: [^<]+</p><dl>", page)


def test_both_modules_list_requests_the_same_way(demo):
    app, student, _ = demo
    assert "<p>No requests.</p>" in content(send(app, "/visitors", cookie=student)["body"])
    assert "<p>No requests.</p>" in content(send(app, "/requests", cookie=student)["body"])
    stay, visit = submit_stay(app, student), submit_visit(app, student)
    stay_ref, visit_ref = stay.rsplit("/", 1)[1], visit.rsplit("/", 1)[1]
    stays = content(send(app, "/requests", cookie=student)["body"])
    visits = content(send(app, "/visitors", cookie=student)["body"])
    assert re.search(rf'<li><a href="/requests/{stay_ref}">Request {stay_ref}</a> · \S+ 18:00–20:00 · Science / 101 · Status: Pending Approval</li>', stays)
    assert re.search(rf'<li><a href="/visitors/{visit_ref}">Request {visit_ref}</a> · \S+ 10:00–12:00 · Synthetic Visitor · Status: Pending Review</li>', visits)


def test_notifications_use_the_same_format(demo):
    app, student, _ = demo
    submit_stay(app, student)
    submit_visit(app, student)
    pattern = r'<li>Status: [^·<]+ · \d{4}-\d\d-\d\d \d\d:\d\d · [^<]+ · <a href="/(requests|visitors)/[^"]+">View request</a></li>'
    for path in ("/notifications", "/visitors/notifications"):
        assert re.search(pattern, content(send(app, path, cookie=student)["body"]))


@pytest.mark.parametrize(("account", "path", "status", "heading", "back"), [
    ("student-a", "/requests/unknown", 404, "Not found", 'href="/requests"'),
    ("student-a", "/visitors/unknown", 404, "Not found", 'href="/visitors"'),
    ("student-a", "/facilities", 403, "Access denied", 'href="/requests"'),
    ("reviewer-a", "/requests", 403, "Access denied", 'href="/facilities"'),
    ("reviewer-a", "/nothing-here", 404, "Not found", 'href="/facilities"'),
])
def test_error_pages_share_one_layout(demo, account, path, status, heading, back):
    app, _, _ = demo
    response = send(app, path, cookie=sign_in(app, account))
    assert response["status"] == status
    page = content(response["body"])
    assert page.startswith(f"<h1>{heading}</h1><p>") and back in page


def test_dashboard_page_was_removed(demo):
    """The team removed the dashboard page (CR-24). The service and AH-T13 remain."""
    app, student, reviewer = demo
    assert send(app, "/facilities/dashboard", cookie=reviewer)["status"] == 404
    for cookie, path in ((reviewer, "/facilities"), (reviewer, "/facilities/visitors"), (student, "/requests")):
        body = send(app, path, cookie=cookie)["body"]
        assert "/facilities/dashboard" not in body and "Dashboard" not in body
