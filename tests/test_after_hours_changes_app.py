"""AH-BROWSER-2 checks: edit, cancel, notification, and review pages."""

from datetime import datetime, time, timedelta
from wsgiref.validate import validator

import pytest

import after_hours
from app import create_app
from test_after_hours_app import send, sign_in


@pytest.fixture
def demo(tmp_path):
    store = tmp_path / "demo.sqlite3"
    app = validator(create_app(store))
    accounts = {name: sign_in(app, name) for name in ("student-a", "student-b", "reviewer-a")}
    return store, app, accounts


def form_fields(**changes):
    stay_date = datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)
    return {
        "stay_date": stay_date.isoformat(),
        "start_time": "18:00",
        "expected_departure_time": "20:00",
        "building": "Synthetic Science Building",
        "room": "Room 101",
        "reason": "Group project meeting",
        **changes,
    }


def submit(app, student):
    response = send(app, "/requests/new", cookie=student, form=form_fields())
    assert response["status"] == 303
    return response["headers"]["Location"]


def test_editing_an_approved_request_sends_it_back_for_review(demo):
    _, app, accounts = demo
    student, reviewer = accounts["student-a"], accounts["reviewer-a"]
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    approve = f"/facilities/{reference}/approve"
    assert send(app, approve, form={}, cookie=reviewer)["status"] == 303

    page = send(app, detail, cookie=student)["body"]
    assert f"{detail}/edit" in page and f"{detail}/cancel" in page
    edit_page = send(app, f"{detail}/edit", cookie=student)
    assert edit_page["status"] == 200
    assert 'value="Room 101"' in edit_page["body"]
    assert "must not rely on the earlier approval" in edit_page["body"]

    invalid = send(app, f"{detail}/edit", cookie=student, form=form_fields(
        room="Room <204>", expected_departure_time="17:00"
    ))
    assert invalid["status"] == 400
    assert "Check expected departure time" in invalid["body"]
    assert "Room &lt;204&gt;" in invalid["body"]
    assert "must not rely on the earlier approval" in invalid["body"]
    assert "Approved" in send(app, detail, cookie=student)["body"]

    saved = send(app, f"{detail}/edit", cookie=student, form=form_fields(room="Room <204>"))
    assert saved["status"] == 303
    assert saved["headers"]["Location"] == detail
    page = send(app, detail, cookie=student)["body"]
    assert "Pending Approval" in page and "Room &lt;204&gt;" in page
    assert "Room 101" not in page and "reviewer-a" not in page

    queue = send(app, "/facilities", cookie=reviewer)["body"]
    assert approve in queue
    for text in ("Approved", "Pending Approval", "reviewer-a", "Room 101", "Room &lt;204&gt;"):
        assert text in queue
    assert "Room <204>" not in queue
    assert send(app, approve, form={}, cookie=reviewer)["status"] == 303
    assert "Approved" in send(app, detail, cookie=student)["body"]


def test_owner_can_cancel_and_controls_disappear(demo):
    store, app, accounts = demo
    student = accounts["student-a"]
    detail = submit(app, student)

    not_allowed = send(app, f"{detail}/cancel", cookie=student)
    assert not_allowed["status"] == 405
    assert not_allowed["headers"]["Allow"] == "POST"
    cancelled = send(app, f"{detail}/cancel", form={}, cookie=student)
    assert cancelled["status"] == 303
    assert cancelled["headers"]["Location"] == detail

    page = send(app, detail, cookie=student)["body"]
    assert "Cancelled" in page
    assert f"{detail}/edit" not in page and f"{detail}/cancel" not in page
    assert send(app, f"{detail}/cancel", form={}, cookie=student)["status"] == 409
    assert send(app, f"{detail}/edit", cookie=student)["status"] == 409
    assert send(app, f"{detail}/edit", form=form_fields(), cookie=student)["status"] == 409
    event, = after_hours.get_request_history(
        store, detail.rsplit("/", 1)[1], actor_role="facilities"
    )
    assert (event["actor_id"], event["to_status"]) == ("student-a", "Cancelled")


@pytest.mark.parametrize(("account", "status"), [("student-b", 404), ("reviewer-a", 403)])
def test_only_the_owner_can_edit_or_cancel(demo, account, status):
    _, app, accounts = demo
    detail = submit(app, accounts["student-a"])
    cookie = accounts[account]

    assert send(app, f"{detail}/edit", cookie=cookie)["status"] == status
    attempted = send(app, f"{detail}/edit", form=form_fields(room="Room 999"), cookie=cookie)
    assert attempted["status"] == status
    assert send(app, f"{detail}/cancel", form={}, cookie=cookie)["status"] == status
    page = send(app, detail, cookie=accounts["student-a"])["body"]
    assert "Pending Approval" in page and "Room 101" in page


def test_started_request_has_no_controls_and_cannot_be_changed(demo):
    store, app, accounts = demo
    student = accounts["student-a"]
    now = datetime.now(after_hours.CAMPUS_TIME)
    reference = after_hours.submit_request(
        store,
        student_id="student-a",
        submitted_at=now - timedelta(days=3),
        stay_date=(now - timedelta(days=1)).date(),
        start_time=time(18),
        expected_departure_time=time(20),
        building="Synthetic Science Building",
        room="Room 101",
        reason="Group project meeting",
    )["reference"]
    detail = f"/requests/{reference}"

    page = send(app, detail, cookie=student)["body"]
    assert f"{detail}/edit" not in page and f"{detail}/cancel" not in page
    assert send(app, f"{detail}/edit", cookie=student)["status"] == 409
    assert send(app, f"{detail}/edit", form=form_fields(), cookie=student)["status"] == 409
    assert send(app, f"{detail}/cancel", form={}, cookie=student)["status"] == 409
    assert "Pending Approval" in send(app, detail, cookie=student)["body"]


def test_notifications_are_private_and_newest_first(demo):
    _, app, accounts = demo
    student, reviewer = accounts["student-a"], accounts["reviewer-a"]
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    send(app, f"/facilities/{reference}/approve", form={}, cookie=reviewer)
    send(app, f"{detail}/edit", form=form_fields(room="Room 204"), cookie=student)
    send(
        app, f"/facilities/{reference}/reject",
        form={"reason": "Synthetic internal reason"}, cookie=reviewer,
    )

    assert 'href="/notifications"' in send(app, "/requests", cookie=student)["body"]
    page = send(app, "/notifications", cookie=student)
    assert page["status"] == 200
    body = page["body"]
    assert body.index("Rejected") < body.index("Reapproval required") < body.index("Submitted")
    assert f'href="{detail}"' in body
    assert "Synthetic internal reason" not in body
    other = send(app, "/notifications", cookie=accounts["student-b"])
    assert other["status"] == 200
    assert reference not in other["body"]
    assert send(app, "/notifications", cookie=reviewer)["status"] == 403
