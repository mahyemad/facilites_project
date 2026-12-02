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
    """Return each module link with the page links listed under it."""
    nav = re.search(r"<nav>(.*?)</nav>", body, re.S).group(1)
    return [
        (href, name, re.findall(r'<a href="([^"]+)">([^<]+)</a>', pages))
        for href, name, pages in re.findall(
            r'<li><a href="([^"]+)">([^<]+)</a><ul>(.*?)</ul></li>', nav, re.S)
    ]


def test_menu_lists_each_module_with_its_pages(demo):
    app, student, reviewer = demo
    student_page = send(app, "/requests", cookie=student)["body"]
    assert "Signed in as Student A" in student_page and 'href="/login"' in student_page
    assert module_menu(student_page) == [
        ("/requests", "After-Hours Access", [
            ("/requests", "My requests"), ("/requests/new", "New request"),
            ("/notifications", "Notifications")]),
        ("/visitors", "Visitor Requests", [
            ("/visitors", "My requests"), ("/visitors/new", "New request"),
            ("/visitors/notifications", "Notifications")]),
    ]
    staff_page = send(app, "/facilities", cookie=reviewer)["body"]
    assert "Signed in as Facilities reviewer" in staff_page
    assert module_menu(staff_page) == [
        ("/facilities", "After-Hours Access", [
            ("/facilities", "Pending requests")]),
        ("/facilities/visitors", "Visitor Requests", [
            ("/facilities/visitors", "Pending requests")]),
    ]


def test_sign_in_page_lists_both_modules(demo):
    app, _, _ = demo
    body = send(app, "/login")["body"]
    assert heading(body) == "Facilities Department"
    assert title(body) == "Sign in · Facilities Department"
    assert "<nav>" not in body
    assert "After-Hours Access" in body and "Visitor Requests" in body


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
