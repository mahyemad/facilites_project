"""AH-T12 browser checks: Facilities must decide on the latest details."""

import re
from datetime import datetime, timedelta
from wsgiref.validate import validator

import pytest

import after_hours
from app import create_app
from test_after_hours_app import send, sign_in


@pytest.fixture
def review(tmp_path):
    store = tmp_path / "demo.sqlite3"
    app = validator(create_app(store))
    student, reviewer = sign_in(app, "student-a"), sign_in(app, "reviewer-a")
    stay_date = datetime.now(after_hours.CAMPUS_TIME).date() + timedelta(days=7)
    fields = {
        "stay_date": stay_date.isoformat(),
        "start_time": "18:00",
        "expected_departure_time": "20:00",
        "building": "Synthetic Science Building",
        "room": "Room 101",
        "reason": "Group project meeting",
    }
    submitted = send(app, "/requests/new", cookie=student, form=fields)
    assert submitted["status"] == 303
    return store, app, student, reviewer, submitted["headers"]["Location"], fields


def displayed_version(app, reviewer):
    """Return the version, which must be in both the approve and reject forms."""
    page = send(app, "/facilities", cookie=reviewer)["body"]
    forms = re.findall(r'<form method="post" action="/facilities/[^"]+">.*?</form>', page, re.S)
    versions = [re.findall(r'type="hidden" name="version" value="(\d+)"', form) for form in forms]
    assert len(versions) == 2
    assert versions[0] == versions[1] and len(versions[0]) == 1
    return versions[0][0]


@pytest.mark.parametrize(("action", "status"), [("approve", "Approved"), ("reject", "Rejected")])
def test_edit_while_queue_is_open_blocks_the_decision(review, action, status):
    store, app, student, reviewer, detail, fields = review
    reference = detail.rsplit("/", 1)[1]
    path = f"/facilities/{reference}/{action}"
    form = {"reason": "Synthetic reason", "version": displayed_version(app, reviewer)}
    edited = send(app, f"{detail}/edit", cookie=student, form={**fields, "room": "Room 204"})
    assert edited["status"] == 303

    blocked = send(app, path, cookie=reviewer, form=form)
    assert blocked["status"] == 409
    assert "changed after you opened it" in blocked["body"]
    assert 'href="/facilities"' in blocked["body"]
    assert after_hours.get_request(store, reference)["status"] == "Pending Approval"

    form["version"] = displayed_version(app, reviewer)
    assert send(app, path, cookie=reviewer, form=form)["status"] == 303
    assert after_hours.get_request(store, reference)["status"] == status

    repeated = send(app, path, cookie=reviewer, form=form)
    assert repeated["status"] == 409
    assert "no longer pending" in repeated["body"]


@pytest.mark.parametrize("version", ["", "abc", "1abc", "-1", "9" * 40])
@pytest.mark.parametrize("action", ["approve", "reject"])
def test_invalid_version_saves_no_decision(review, action, version):
    store, app, _, reviewer, detail, _ = review
    reference = detail.rsplit("/", 1)[1]
    response = send(
        app, f"/facilities/{reference}/{action}", cookie=reviewer,
        form={"reason": "Synthetic reason", "version": version},
    )
    assert response["status"] == 409
    assert after_hours.get_request(store, reference)["status"] == "Pending Approval"
    assert after_hours.get_request_history(store, reference, actor_role="facilities") == []
