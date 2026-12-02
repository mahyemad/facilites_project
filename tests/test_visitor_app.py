"""VR-BROWSER checks: the Visitor pages for students and Facilities."""

from datetime import datetime, timedelta
from wsgiref.validate import validator

import pytest

import after_hours
import visitor_requests
from app import create_app
from test_after_hours_app import send, sign_in


@pytest.fixture
def demo(tmp_path):
    store = tmp_path / "demo.sqlite3"
    app = validator(create_app(store))
    accounts = {name: sign_in(app, name) for name in ("student-a", "student-b", "reviewer-a")}
    return store, app, accounts


def visit_fields(**changes):
    visit_date = datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)
    return {
        "visitor_name": "Synthetic <Visitor>",
        "visit_date": visit_date.isoformat(),
        "expected_arrival_time": "10:00",
        "expected_departure_time": "12:00",
        "reason": "Project <showcase>",
        **changes,
    }


def submit(app, student, **changes):
    response = send(app, "/visitors/new", cookie=student, form=visit_fields(**changes))
    assert response["status"] == 303
    return response["headers"]["Location"]


def test_student_submits_and_sees_only_their_own_requests(demo):
    store, app, accounts = demo
    student, other = accounts["student-a"], accounts["student-b"]
    assert 'href="/visitors"' in send(app, "/requests", cookie=student)["body"]
    form = send(app, "/visitors/new", cookie=student)
    assert form["status"] == 200
    for field in ("visitor_name", "visit_date", "expected_arrival_time",
                  "expected_departure_time", "reason"):
        assert f'name="{field}"' in form["body"]
    assert "national" not in form["body"].lower()

    detail = submit(app, student)
    assert detail.startswith("/visitors/")
    reference = detail.rsplit("/", 1)[1]
    page = send(app, detail, cookie=student)
    assert page["status"] == 200
    for text in ("Pending Review", "Synthetic &lt;Visitor&gt;", "Project &lt;showcase&gt;", "10:00"):
        assert text in page["body"]
    assert "<Visitor>" not in page["body"]
    assert reference in send(app, "/visitors", cookie=student)["body"]

    assert send(app, detail, cookie=other)["status"] == 404
    assert reference not in send(app, "/visitors", cookie=other)["body"]
    assert send(app, "/visitors/unknown-reference", cookie=student)["status"] == 404
    saved = visitor_requests.get_visitor_request(store, reference)
    assert saved["student_id"] == "student-a"


@pytest.mark.parametrize(("changes", "message"), [
    ({"visitor_name": " "}, "Check visitor name"),
    ({"visit_date": "2020-01-01"}, "Check visit date"),
    ({"expected_departure_time": "09:00"}, "Check expected departure time"),
    ({"expected_arrival_time": "not a time"}, "Check expected arrival time"),
])
def test_invalid_visitor_request_is_shown_again(demo, changes, message):
    store, app, accounts = demo
    response = send(app, "/visitors/new", cookie=accounts["student-a"], form=visit_fields(**changes))
    assert response["status"] == 400
    assert message in response["body"]
    assert "Project &lt;showcase&gt;" in response["body"]
    assert visitor_requests.list_student_visitor_requests(store, student_id="student-a") == []


def test_facilities_reviews_the_queue_and_the_student_is_told(demo):
    store, app, accounts = demo
    student, reviewer = accounts["student-a"], accounts["reviewer-a"]
    later = submit(app, student, expected_arrival_time="11:00", expected_departure_time="13:00")
    earlier = submit(app, student)
    later_ref, earlier_ref = later.rsplit("/", 1)[1], earlier.rsplit("/", 1)[1]

    assert 'href="/facilities/visitors"' in send(app, "/facilities", cookie=reviewer)["body"]
    queue = send(app, "/facilities/visitors", cookie=reviewer)
    assert queue["status"] == 200
    body = queue["body"]
    assert body.index(earlier_ref) < body.index(later_ref)
    for text in ("student-a", "Synthetic &lt;Visitor&gt;", "Project &lt;showcase&gt;"):
        assert text in body
    approve = f"/facilities/visitors/{earlier_ref}/approve"
    reject = f"/facilities/visitors/{later_ref}/reject"
    assert approve in body and reject in body

    assert send(app, approve, cookie=reviewer)["status"] == 405
    assert send(app, approve, form={}, cookie=student)["status"] == 403
    assert send(app, approve, form={}, cookie=reviewer)["status"] == 303
    assert send(app, reject, form={"reason": "Synthetic internal reason"}, cookie=reviewer)["status"] == 303
    assert send(app, approve, form={}, cookie=reviewer)["status"] == 409
    remaining = send(app, "/facilities/visitors", cookie=reviewer)["body"]
    assert earlier_ref not in remaining and later_ref not in remaining

    approved = send(app, earlier, cookie=student)["body"]
    assert "Approved" in approved
    assert "does not mean Security has been told or that the visitor has arrived" in approved
    rejected = send(app, later, cookie=student)["body"]
    assert "Rejected" in rejected and "Synthetic internal reason" not in rejected
    saved = visitor_requests.get_visitor_request(store, later_ref)
    assert saved["rejection_reason"] == "Synthetic internal reason"
    assert saved["decision_maker_id"] == "reviewer-a"

    notifications = send(app, "/visitors/notifications", cookie=student)
    assert notifications["status"] == 200
    text = notifications["body"]
    assert text.index("Rejected") < text.index("Pending Review")
    assert "Synthetic internal reason" not in text
    assert later_ref not in send(app, "/visitors/notifications", cookie=accounts["student-b"])["body"]


def test_blank_rejection_reason_is_allowed(demo):
    store, app, accounts = demo
    reference = submit(app, accounts["student-a"]).rsplit("/", 1)[1]
    response = send(app, f"/facilities/visitors/{reference}/reject", form={"reason": "  "},
                    cookie=accounts["reviewer-a"])
    assert response["status"] == 303
    saved = visitor_requests.get_visitor_request(store, reference)
    assert saved["status"] == "Rejected" and saved["rejection_reason"] is None


@pytest.mark.parametrize("path", ["/visitors", "/visitors/new", "/visitors/notifications"])
def test_staff_cannot_use_student_pages(demo, path):
    _, app, accounts = demo
    assert send(app, path, cookie=accounts["reviewer-a"])["status"] == 403


def test_students_cannot_use_staff_pages(demo):
    _, app, accounts = demo
    reference = submit(app, accounts["student-a"]).rsplit("/", 1)[1]
    student = accounts["student-a"]
    assert send(app, "/facilities/visitors", cookie=student)["status"] == 403
    for action in ("approve", "reject"):
        assert send(app, f"/facilities/visitors/{reference}/{action}", form={}, cookie=student)["status"] == 403
    signed_out = send(app, "/visitors")
    assert signed_out["status"] == 302 and signed_out["headers"]["Location"] == "/login"
