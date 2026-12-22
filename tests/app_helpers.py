"""Shared setup for the browser checks of the five modules added in D3 (CR-26)."""

import re
from datetime import datetime, timedelta
from wsgiref.validate import validator

from facilities_common import CAMPUS_TIME
from app import create_app
from test_after_hours_app import send, sign_in

ACCOUNTS = ("student-a", "student-b", "reviewer-a", "head-a", "finance-a", "technician-a", "technician-b")


def make_demo(tmp_path):
    store = tmp_path / "demo.sqlite3"
    app = validator(create_app(store))
    return store, app, {name: sign_in(app, name) for name in ACCOUNTS}


def today():
    return datetime.now(CAMPUS_TIME).date()


def future(days=7):
    return (today() + timedelta(days=days)).isoformat()


def past(days=1):
    return (today() - timedelta(days=days)).isoformat()


def heading(body):
    match = re.search(r"<h1>(.*?)</h1>", body)
    return match.group(1) if match else None


def content(body):
    """The page without the shared header and menu."""
    return body.split("</nav><hr>", 1)[1]


def location_of(response):
    assert response["status"] == 303, response.get("body", "")[:500]
    return response["headers"]["Location"]


__all__ = ["send", "sign_in", "make_demo", "today", "future", "past", "heading", "content", "location_of"]
