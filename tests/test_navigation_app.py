"""Checks that each page names its module, so the two modules are easy to tell apart."""

import re
from datetime import datetime, timedelta
from wsgiref.validate import validator

import pytest

import after_hours
from app import create_app
from test_after_hours_app import send, sign_in


@pytest.fixture
def demo(tmp_path):
    app = validator(create_app(tmp_path / "demo.sqlite3"))
    return app, sign_in(app, "student-a"), sign_in(app, "reviewer-a")


def title(body):
    match = re.search(r"<title>(.*?)</title>", body)
    return match.group(1) if match else None


def heading(body):
    match = re.search(r"<h1>(.*?)</h1>", body)
    return match.group(1) if match else None


@pytest.mark.parametrize(("path", "expected"), [
    ("/requests", "After-Hours Access · My requests"),
    ("/requests/new", "After-Hours Access · New request"),
    ("/notifications", "After-Hours Access · Notifications"),
    ("/visitors", "Visitor Requests · My requests"),
    ("/visitors/new", "Visitor Requests · New request"),
    ("/visitors/notifications", "Visitor Requests · Notifications"),
])
def test_student_pages_name_their_module(demo, path, expected):
    app, student, _ = demo
    body = send(app, path, cookie=student)["body"]
    assert heading(body) == expected
    assert title(body) == f"{expected} · Facilities Department"
    assert "<header><strong>Facilities Department</strong></header>" in body


@pytest.mark.parametrize(("path", "expected"), [
    ("/facilities", "After-Hours Access · Pending requests"),
    ("/facilities/visitors", "Visitor Requests · Pending requests"),
])
def test_staff_pages_name_their_module(demo, path, expected):
    app, _, reviewer = demo
    body = send(app, path, cookie=reviewer)["body"]
    assert heading(body) == expected
    assert title(body) == f"{expected} · Facilities Department"
    assert "<header><strong>Facilities Department</strong></header>" in body


def test_detail_pages_name_their_module(demo):
    app, student, _ = demo
    stay_date = (datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)).isoformat()
    stay = send(app, "/requests/new", cookie=student, form={
        "stay_date": stay_date, "start_time": "18:00", "expected_departure_time": "20:00",
        "building": "Science", "room": "101", "reason": "Study",
    })["headers"]["Location"]
    visit = send(app, "/visitors/new", cookie=student, form={
        "visitor_name": "Synthetic Visitor", "visit_date": stay_date,
        "expected_arrival_time": "10:00", "expected_departure_time": "12:00", "reason": "Visit",
    })["headers"]["Location"]
    assert heading(send(app, stay, cookie=student)["body"]).startswith("After-Hours Access · Request ")
    assert heading(send(app, f"{stay}/edit", cookie=student)["body"]) == "After-Hours Access · Edit request"
    assert heading(send(app, visit, cookie=student)["body"]).startswith("Visitor Requests · Request ")


def module_menu(body):
    """Return the menu's links and the menu text with tags removed."""
    nav = re.search(r"<nav>(.*?)</nav>", body, re.S).group(1)
    return re.findall(r'<a href="([^"]+)">([^<]+)</a>', nav), re.sub(r"<[^>]+>", "", nav).strip()


def test_menu_shows_the_modules_side_by_side(demo):
    # CR-27: the instructor required all seven modules (CR-26), so the expected menu lists every
    # module each role can use. The check still compares the exact links and text.
    app, student, reviewer = demo
    student_page = send(app, "/requests", cookie=student)["body"]
    assert "Signed in as Student A" in student_page and 'href="/login"' in student_page
    links, text = module_menu(student_page)
    assert links == [("/requests", "After-Hours Access"), ("/visitors", "Visitor Requests"),
                     ("/complaints", "Complaints"), ("/transport", "Golf Cart Transport"),
                     ("/lockers", "Locker Rental"), ("/lost-found", "Lost and Found"),
                     ("/maintenance", "Maintenance")]
    assert text == ("After-Hours Access | Visitor Requests | Complaints | Golf Cart Transport | Locker Rental"
                    " | Lost and Found | Maintenance")
    assert "<li>" not in re.search(r"<nav>(.*?)</nav>", student_page, re.S).group(1)
    staff_page = send(app, "/facilities", cookie=reviewer)["body"]
    assert "Signed in as Facilities reviewer" in staff_page
    links, text = module_menu(staff_page)
    assert links == [("/facilities", "After-Hours Access"), ("/facilities/visitors", "Visitor Requests"),
                     ("/facilities/transport", "Golf Cart Transport"), ("/facilities/lockers", "Locker Rental"),
                     ("/facilities/lost-found", "Lost and Found"), ("/facilities/maintenance", "Maintenance")]
    assert text == ("After-Hours Access | Visitor Requests | Golf Cart Transport | Locker Rental"
                    " | Lost and Found | Maintenance")


def test_sign_in_page_lists_both_modules(demo):
    app, _, _ = demo
    body = send(app, "/login")["body"]
    assert heading(body) == "Facilities Department"
    assert title(body) == "Sign in · Facilities Department"
    assert "<nav>" not in body
    assert "After-Hours Access" in body and "Visitor Requests" in body


@pytest.mark.parametrize(("account", "path"), [
    (None, "/login"), ("student-a", "/requests"), ("reviewer-a", "/facilities"), ("student-a", "/no-such-page"),
])
def test_every_page_shares_one_simple_style(demo, account, path):
    # CR-49: one built-in style sheet styles the existing elements. No external files,
    # no inline style attributes, and the page markup checked above is unchanged.
    app, student, reviewer = demo
    cookie = {"student-a": student, "reviewer-a": reviewer}.get(account)
    body = send(app, path, cookie=cookie)["body"]
    head = body.split("</head>", 1)[0]
    assert head.count("<style>") == 1 and body.count("<style>") == 1
    css = re.search(r"<style>(.*?)</style>", head, re.S).group(1)
    for selector in ("body", "header", "nav", "h1", "form", "button", "input"):
        assert re.search(rf"(^|[\s,}}]){selector}[\s,{{]", css), selector
    assert "<link" not in body and 'style="' not in body
    assert "http" not in css and "@import" not in css and "url(" not in css


def page_content(body):
    """Return the page without the shared header and menu."""
    return body.split("</nav><hr>", 1)[1]


@pytest.mark.parametrize("path", ["/requests", "/requests/new", "/notifications"])
def test_after_hours_student_pages_link_back_to_my_requests_only(demo, path):
    app, student, _ = demo
    content = page_content(send(app, path, cookie=student)["body"])
    assert 'href="/requests"' in content and ">My requests<" in content
    assert "Switch account" not in content and 'href="/visitors' not in content


def test_after_hours_request_page_links_to_my_requests(demo):
    app, student, _ = demo
    stay_date = (datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)).isoformat()
    detail = send(app, "/requests/new", cookie=student, form={
        "stay_date": stay_date, "start_time": "18:00", "expected_departure_time": "20:00",
        "building": "Science", "room": "101", "reason": "Study",
    })["headers"]["Location"]
    content = page_content(send(app, detail, cookie=student)["body"])
    assert ">My requests<" in content and "Switch account" not in content


@pytest.mark.parametrize("path", ["/facilities"])
def test_after_hours_staff_pages_have_no_duplicate_links(demo, path):
    app, _, reviewer = demo
    content = page_content(send(app, path, cookie=reviewer)["body"])
    assert "Switch account" not in content and 'href="/facilities/visitors"' not in content


def test_my_requests_says_when_there_are_no_requests(demo):
    app, student, _ = demo
    empty = page_content(send(app, "/requests", cookie=student)["body"])
    assert "<p>No requests.</p>" in empty
    assert re.search(r'<a href="/requests">My requests</a>', empty)
    stay_date = (datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)).isoformat()
    send(app, "/requests/new", cookie=student, form={
        "stay_date": stay_date, "start_time": "18:00", "expected_departure_time": "20:00",
        "building": "Science", "room": "101", "reason": "Study",
    })
    listed = page_content(send(app, "/requests", cookie=student)["body"])
    assert "No requests." not in listed and "Pending Approval" in listed


@pytest.mark.parametrize("path", ["/visitors", "/visitors/new", "/visitors/notifications"])
def test_visitor_pages_link_only_to_their_module(demo, path):
    app, student, _ = demo
    content = page_content(send(app, path, cookie=student)["body"])
    assert 'href="/requests' not in content and "My Requests" not in content
