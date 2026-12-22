"""GC-BROWSER checks: Golf Cart Transport pages for students and Facilities."""

from datetime import date

import pytest

import golf_cart
from app_helpers import future, heading, location_of, make_demo, send

A, B, C = golf_cart.CAMPUS_POINTS[:3]


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def request_form(**changes):
    values = {"request_type": "multiple", "reason": "Synthetic <injury>", "trip_date": future(),
              "leg1_pickup": A, "leg1_destination": B, "leg1_time": "09:00",
              "leg2_pickup": B, "leg2_destination": C, "leg2_time": "12:00",
              "leg3_pickup": "", "leg3_destination": "", "leg3_time": "",
              "start_date": "", "end_date": "", "lecture_schedule": "", "notes": ""}
    values.update(changes)
    return values


def submit(app, student, **changes):
    return location_of(send(app, "/transport/new", cookie=student, form=request_form(**changes)))


def trip_ids(store, reference):
    return [t["trip_id"] for t in golf_cart.get_transport_request(store, reference)["trips"]]


TEAM_POINTS = ["Main Building", "NTI", "NAID", "Quick", "Bus Stop", "Madinet El Maarefa Main Gate"]


def test_pickup_and_destination_offer_the_team_campus_points(demo):
    # CR-50: the team's list of campus points replaces the synthetic one (Golf Cart request fields).
    store, app, accounts = demo
    assert list(golf_cart.CAMPUS_POINTS) == TEAM_POINTS
    body = send(app, "/transport/new", cookie=accounts["student-a"])["body"]
    pickup = body.split('<select name="leg1_pickup"', 1)[1].split("</select>", 1)[0]
    destination = body.split('<select name="leg1_destination"', 1)[1].split("</select>", 1)[0]
    for options in (pickup, destination):
        assert [o for o in TEAM_POINTS if f'<option value="{o}">{o}</option>' in options] == TEAM_POINTS
        assert options.count("<option") == len(TEAM_POINTS) + 1  # plus "Choose a campus point"


def test_student_submits_multiple_trips_and_sees_only_their_own(demo):
    store, app, accounts = demo
    student = accounts["student-a"]
    form = send(app, "/transport/new", cookie=student)
    assert form["status"] == 200 and heading(form["body"]) == "Golf Cart Transport · New request"
    for name in ("request_type", "reason", "trip_date", "start_date", "end_date", "weekdays", "leg1_pickup",
                 "leg3_time"):
        assert f'name="{name}"' in form["body"]
    assert A in form["body"]

    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    page = send(app, detail, cookie=student)["body"]
    assert "Pending Review" in page and "Synthetic &lt;injury&gt;" in page and "09:00" in page and "12:00" in page
    assert reference in send(app, "/transport", cookie=student)["body"]
    assert send(app, detail, cookie=accounts["student-b"])["status"] == 404
    assert len(trip_ids(store, reference)) == 2


def test_recurring_request_from_the_form(demo):
    store, app, accounts = demo
    form = request_form(request_type="recurring", trip_date="", start_date=future(1), end_date=future(14),
                        leg2_pickup="", leg2_destination="", leg2_time="")
    pairs = list(form.items()) + [("weekdays", str(d)) for d in range(7)]
    reference = location_of(send(app, "/transport/new", cookie=accounts["student-a"], form=pairs)).rsplit("/", 1)[1]
    assert len(trip_ids(store, reference)) == 14


@pytest.mark.parametrize(("changes", "message"), [
    ({"leg1_destination": A}, "Check destination"),
    ({"reason": ""}, "Check reason"),
    ({"trip_date": "2000-01-01"}, "Check trip date"),
    ({"request_type": "single"}, "Check legs"),
])
def test_invalid_requests_are_shown_again(demo, changes, message):
    store, app, accounts = demo
    response = send(app, "/transport/new", cookie=accounts["student-a"], form=request_form(**changes))
    assert response["status"] == 400 and message in response["body"]
    assert golf_cart.list_student_transport_requests(store, student_id="student-a") == []


def test_facilities_approves_with_adjustment_and_records_outcome(demo):
    store, app, accounts = demo
    student, staff = accounts["student-a"], accounts["reviewer-a"]
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    first, second = trip_ids(store, reference)

    queue = send(app, "/facilities/transport", cookie=staff)
    assert queue["status"] == 200 and heading(queue["body"]) == "Golf Cart Transport · Requests"
    assert reference in queue["body"] and f'name="adjust_{second}"' in queue["body"]
    approve = f"/facilities/transport/{reference}/approve"
    assert send(app, approve, cookie=staff)["status"] == 405
    assert send(app, approve, cookie=student, form={})["status"] == 403
    assert location_of(send(app, approve, cookie=staff, form={f"adjust_{second}": "12:30", f"adjust_{first}": ""}))
    assert send(app, approve, cookie=staff, form={})["status"] == 409

    page = send(app, detail, cookie=student)["body"]
    assert "Approved" in page and "Scheduled" in page and "12:30" in page
    notes = send(app, "/transport/notifications", cookie=student)["body"]
    assert "Approved; pickup times adjusted" in notes

    # The pickup is in the future, so recording an outcome now is refused.
    outcome = f"/facilities/transport/trips/{first}/outcome"
    assert send(app, outcome, cookie=staff, form={"outcome": "Completed", "reason": ""})["status"] == 400
    assert golf_cart.get_transport_request(store, reference)["trips"][0]["status"] == "Scheduled"


def test_student_changes_and_cancels_and_facilities_confirms(demo):
    store, app, accounts = demo
    student, staff = accounts["student-a"], accounts["reviewer-a"]
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    first, second = trip_ids(store, reference)
    location_of(send(app, f"/facilities/transport/{reference}/approve", cookie=staff, form={}))

    change = f"/transport/trips/{second}/change"
    assert send(app, change, cookie=accounts["student-b"],
                form={"pickup": B, "destination": A, "pickup_time": "13:00"})["status"] == 404
    assert location_of(send(app, change, cookie=student,
                            form={"pickup": B, "destination": A, "pickup_time": "13:00"})) == detail
    queue = send(app, "/facilities/transport", cookie=staff)["body"]
    assert f"/facilities/transport/trips/{second}/confirm" in queue
    location_of(send(app, f"/facilities/transport/trips/{second}/confirm", cookie=staff,
                     form={"confirmed_time": ""}))
    assert golf_cart.get_transport_request(store, reference)["trips"][1]["status"] == "Scheduled"

    assert location_of(send(app, f"/transport/trips/{first}/cancel", cookie=student, form={})) == detail
    assert send(app, f"/transport/trips/{first}/cancel", cookie=student, form={})["status"] == 409
    assert location_of(send(app, f"{detail}/cancel", cookie=student, form={})) == detail
    assert golf_cart.get_transport_request(store, reference)["status"] == "Cancelled"
    assert send(app, f"{detail}/cancel", cookie=student, form={})["status"] == 409


def test_decline_reason_stays_with_staff(demo):
    store, app, accounts = demo
    detail = submit(app, accounts["student-a"])
    reference = detail.rsplit("/", 1)[1]
    location_of(send(app, f"/facilities/transport/{reference}/decline", cookie=accounts["reviewer-a"],
                     form={"reason": "Synthetic: no carts"}))
    page = send(app, detail, cookie=accounts["student-a"])["body"]
    assert "Declined" in page and "Synthetic: no carts" not in page


def test_role_boundaries(demo):
    _, app, accounts = demo
    assert send(app, "/transport", cookie=accounts["reviewer-a"])["status"] == 403
    assert send(app, "/facilities/transport", cookie=accounts["student-a"])["status"] == 403
    assert send(app, "/facilities/transport", cookie=accounts["finance-a"])["status"] == 403
